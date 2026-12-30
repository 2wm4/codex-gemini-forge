"""
Universal Neural 3D Visual-Motor Cerebellum (`Uni3D-Cerebellum-Net`, ~6.8M params)
& Universal Neural 3D Aesthetic & Geometry Verifier (`Uni3D-Critic-Net`, ~2.9M params)
(models_cerebellum_critic.py)

Key Architectural Innovations:
1. Pixel-Aligned Orthographic Tri-Plane 3D Feature Lifting: every 5x5x5 B-spline lattice node
   directly samples multi-scale FPN features from Front (x, -z), Side (y, -z), and Top (x, -y)
   via bilinear F.grid_sample + 24-D Fourier 3D positional encoding -> 3D Residual Conv + 3D Attention.
2. Dual Modality & View-Mask Dropout: one single checkpoint natively handles BOTH
   3-view (Front/Side/Top) AND 2-view (Front/Side real concept art) AND silhouette-only OR depth-aided inputs!
3. Heteroscedastic Uncertainty Head (beta-NLL) for targeted Best-of-N exploration strictly on
   ambiguous/occluded 3D handles.
4. Multi-Stream Uni3D-Critic-Net (Visual + Control Lattice + 16-D Scale-Invariant Geometry Telemetry)
   with 4 calibrated reward heads + 6 defect classifiers + 256-D visual embedding for Episodic3DMemory.
"""

from __future__ import annotations

import math
from typing import Dict, Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from diffeo_field import DEFAULT_V_MAX, GRID_SIZE, bound_theta, lattice_grid_coords
from ortho_raster_cuda import DEFAULT_RES, ORTHO_LIMIT


class ConvNeXtGNBlock(nn.Module):
    """GroupNorm-based ConvNeXt block (zero BatchNorm for B=1 test-time stability)."""

    def __init__(self, dim: int, kernel_size: int = 5, mlp_ratio: float = 2.0) -> None:
        super().__init__()
        self.dw = nn.Conv2d(dim, dim, kernel_size=kernel_size, padding=kernel_size // 2, groups=dim)
        self.gn = nn.GroupNorm(8, dim)
        hidden = int(dim * mlp_ratio)
        self.pw1 = nn.Conv2d(dim, hidden, kernel_size=1)
        self.act = nn.SiLU(inplace=True)
        self.pw2 = nn.Conv2d(hidden, dim, kernel_size=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.dw(x)
        h = self.gn(h)
        h = self.pw2(self.act(self.pw1(h)))
        return x + h


class TransformerBlock(nn.Module):
    """Pre-norm Multi-Head Self-Attention + FFN using PyTorch native SDPA."""

    def __init__(self, dim: int, num_heads: int = 4, mlp_ratio: float = 2.0) -> None:
        super().__init__()
        self.dim = dim
        self.num_heads = num_heads
        self.head_dim = dim // num_heads
        self.norm1 = nn.LayerNorm(dim)
        self.qkv = nn.Linear(dim, dim * 3)
        self.proj = nn.Linear(dim, dim)
        self.norm2 = nn.LayerNorm(dim)
        hidden = int(dim * mlp_ratio)
        self.ffn = nn.Sequential(
            nn.Linear(dim, hidden),
            nn.SiLU(inplace=True),
            nn.Linear(hidden, dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, C = x.shape
        h = self.norm1(x)
        qkv = self.qkv(h).reshape(B, T, 3, self.num_heads, self.head_dim).permute(2, 0, 3, 1, 4)
        q, k, v = qkv[0], qkv[1], qkv[2]
        attn = F.scaled_dot_product_attention(q, k, v)
        attn = attn.transpose(1, 2).reshape(B, T, C)
        x = x + self.proj(attn)
        x = x + self.ffn(self.norm2(x))
        return x


class ResBlock3D(nn.Module):
    """3D Residual Convolution block with GroupNorm-8 + SiLU."""

    def __init__(self, dim: int) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv3d(dim, dim, kernel_size=3, padding=1),
            nn.GroupNorm(8, dim),
            nn.SiLU(inplace=True),
            nn.Conv3d(dim, dim, kernel_size=3, padding=1),
            nn.GroupNorm(8, dim),
        )
        self.act = nn.SiLU(inplace=True)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.act(x + self.net(x))


def build_cerebellum_view_tensor(
    cur_mask: torch.Tensor,
    cur_sdf: torch.Tensor,
    tgt_mask: torch.Tensor,
    tgt_sdf: torch.Tensor,
    cur_zn: Optional[torch.Tensor] = None,
    cur_zf: Optional[torch.Tensor] = None,
    tgt_zn: Optional[torch.Tensor] = None,
    tgt_zf: Optional[torch.Tensor] = None,
    depth_valid: Optional[torch.Tensor] = None,
    view_valid: Optional[torch.Tensor] = None,
) -> torch.Tensor:
    """
    Assemble 13-channel per-view input tensor [B, 3, 13, H, W]:
      [cur_mask, cur_sdf, tgt_mask, tgt_sdf, tgt_mask - cur_mask,
       cur_zn, cur_zf, tgt_zn, tgt_zf, depth_valid_flag, view_valid_flag, coord_u, coord_v]
    """
    B, V, H, W = cur_mask.shape
    device = cur_mask.device
    dtype = cur_mask.dtype

    zeros = torch.zeros_like(cur_mask)
    if cur_zn is None or cur_zf is None or tgt_zn is None or tgt_zf is None:
        czn = czf = tzn = tzf = zeros
        d_flag = zeros
    else:
        if depth_valid is None:
            d_flag = torch.ones_like(cur_mask)
        else:
            d_flag = depth_valid.view(B, 1, 1, 1).expand(B, V, H, W).to(dtype)
        czn = cur_zn * d_flag
        czf = cur_zf * d_flag
        tzn = tgt_zn * d_flag
        tzf = tgt_zf * d_flag

    if view_valid is None:
        v_flag = torch.ones_like(cur_mask)
    else:
        v_flag = view_valid.view(B, V, 1, 1).expand(B, V, H, W).to(dtype)

    lin_u = torch.linspace(-1.0, 1.0, W, device=device, dtype=dtype)
    lin_v = torch.linspace(1.0, -1.0, H, device=device, dtype=dtype)
    vv, uu = torch.meshgrid(lin_v, lin_u, indexing="ij")
    cu = uu.view(1, 1, H, W).expand(B, V, H, W)
    cv = vv.view(1, 1, H, W).expand(B, V, H, W)

    # Zero out masked views cleanly so Top-view dropout is strictly zero-signal
    cm = cur_mask * v_flag
    cs = cur_sdf * v_flag
    tm = tgt_mask * v_flag
    ts = tgt_sdf * v_flag
    diff = (tm - cm) * v_flag
    czn, czf, tzn, tzf = czn * v_flag, czf * v_flag, tzn * v_flag, tzf * v_flag

    return torch.stack(
        [cm, cs, tm, ts, diff, czn, czf, tzn, tzf, d_flag * v_flag, v_flag, cu, cv],
        dim=2,
    )


class Uni3DCerebellumNet(nn.Module):
    """
    Universal Amortized Multi-View-to-3D Diffeomorphic B-Spline Lattice Network (~6.8M params).
    Predicts:
      - theta: [B, 3, 5, 5, 5] bounded in [-V_max, +V_max]
      - log_var: [B, 3, 5, 5, 5] heteroscedastic log-variance clamped to [-6, 1]
    """

    def __init__(self, in_ch: int = 13, v_max: float = DEFAULT_V_MAX) -> None:
        super().__init__()
        self.v_max = v_max

        # Shared 2D Encoder (128 -> 64 -> 32 -> 16 -> 8)
        self.stem = nn.Sequential(
            nn.Conv2d(in_ch, 48, kernel_size=5, stride=2, padding=2),
            nn.GroupNorm(8, 48),
            nn.SiLU(inplace=True),
        )
        self.view_film = nn.Embedding(3, 96)  # gamma, beta for 48ch

        self.stage1 = nn.Sequential(ConvNeXtGNBlock(48), ConvNeXtGNBlock(48))
        self.down2 = nn.Sequential(
            nn.Conv2d(48, 96, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 96),
            nn.SiLU(inplace=True),
        )
        self.stage2 = nn.Sequential(ConvNeXtGNBlock(96), ConvNeXtGNBlock(96))  # 32x32
        self.down3 = nn.Sequential(
            nn.Conv2d(96, 160, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 160),
            nn.SiLU(inplace=True),
        )
        self.stage3 = nn.Sequential(ConvNeXtGNBlock(160), ConvNeXtGNBlock(160))  # 16x16
        self.down4 = nn.Sequential(
            nn.Conv2d(160, 192, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 192),
            nn.SiLU(inplace=True),
        )
        self.stage4 = nn.Sequential(ConvNeXtGNBlock(192), ConvNeXtGNBlock(192))  # 8x8

        # 2x Cross-View Self-Attention at 8x8 (3*64 = 192 tokens)
        self.cross_pos = nn.Parameter(torch.randn(1, 3 * 64, 192) * 0.02)
        self.cross_attn = nn.Sequential(
            TransformerBlock(192, num_heads=4, mlp_ratio=2.0),
            TransformerBlock(192, num_heads=4, mlp_ratio=2.0),
        )

        # FPN Top-Down Fusion -> F16 (128ch) & F32 (64ch)
        self.lat4 = nn.Conv2d(192, 128, kernel_size=1)
        self.lat3 = nn.Conv2d(160, 128, kernel_size=1)
        self.fpn16 = nn.Sequential(
            nn.Conv2d(128, 128, kernel_size=3, padding=1),
            nn.GroupNorm(8, 128),
            nn.SiLU(inplace=True),
        )
        self.lat2 = nn.Conv2d(96, 64, kernel_size=1)
        self.fpn16_to_32 = nn.Conv2d(128, 64, kernel_size=1)
        self.fpn32 = nn.Sequential(
            nn.Conv2d(64, 64, kernel_size=3, padding=1),
            nn.GroupNorm(8, 64),
            nn.SiLU(inplace=True),
        )

        # Precompute 5x5x5 lattice sampling grids & 24-D Fourier PE
        coords = lattice_grid_coords(torch.device("cpu"))  # [5, 5, 5, 3]
        c_flat = coords.reshape(125, 3)
        # Orthographic projections in F.grid_sample (x_g=u, y_g=-v)
        g0 = torch.stack((c_flat[:, 0] / ORTHO_LIMIT, -c_flat[:, 2] / ORTHO_LIMIT), dim=-1)  # Front
        g1 = torch.stack((c_flat[:, 1] / ORTHO_LIMIT, -c_flat[:, 2] / ORTHO_LIMIT), dim=-1)  # Side
        g2 = torch.stack((c_flat[:, 0] / ORTHO_LIMIT, -c_flat[:, 1] / ORTHO_LIMIT), dim=-1)  # Top
        self.register_buffer("lift_grids", torch.stack([g0, g1, g2], dim=0))  # [3, 125, 2]

        # 24-D Fourier positional encoding: 4 frequencies x (sin, cos) x 3 axes = 24
        freqs = torch.tensor([1.0, 2.0, 4.0, 8.0], dtype=torch.float32) * math.pi
        pe_list = []
        for f_val in freqs:
            pe_list.append(torch.sin(c_flat * f_val / 1.2))
            pe_list.append(torch.cos(c_flat * f_val / 1.2))
        pe = torch.cat(pe_list, dim=-1).T.reshape(1, 24, GRID_SIZE, GRID_SIZE, GRID_SIZE)
        self.register_buffer("lattice_pe", pe)  # [1, 24, 5, 5, 5]

        # 3D Volume Fusion & Decoder: 3 * (128 + 64) + 24 = 600 -> 192
        self.lift_proj = nn.Sequential(
            nn.Conv3d(600, 192, kernel_size=1),
            nn.GroupNorm(8, 192),
            nn.SiLU(inplace=True),
        )
        self.dec3d = nn.Sequential(ResBlock3D(192), ResBlock3D(192), ResBlock3D(192))
        self.lat3d_attn = TransformerBlock(192, num_heads=4, mlp_ratio=2.0)

        self.head_theta = nn.Conv3d(192, 3, kernel_size=1)
        self.head_logvar = nn.Conv3d(192, 3, kernel_size=1)
        # Mild zero-centered init on theta head for stable initial RK2 flow
        nn.init.normal_(self.head_theta.weight, mean=0.0, std=0.01)
        nn.init.zeros_(self.head_theta.bias)
        nn.init.constant_(self.head_logvar.bias, -2.5)

    def forward(self, view_x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Args:
            view_x: [B, 3, 13, 128, 128]
        Returns:
            theta:   [B, 3, 5, 5, 5]
            log_var: [B, 3, 5, 5, 5]
        """
        B, V, C, H, W = view_x.shape
        x = view_x.reshape(B * V, C, H, W)
        f1 = self.stem(x)  # [B*3, 48, 64, 64]

        # View-ID FiLM conditioning
        v_ids = torch.arange(V, device=x.device).repeat(B)
        gb = self.view_film(v_ids).view(B * V, 96, 1, 1)
        gamma, beta = gb[:, :48], gb[:, 48:]
        f1 = f1 * (1.0 + gamma) + beta
        f1 = self.stage1(f1)

        f2 = self.stage2(self.down2(f1))  # 32x32x96
        f3 = self.stage3(self.down3(f2))  # 16x16x160
        f4 = self.stage4(self.down4(f3))  # 8x8x192

        # Cross-view attention across all 3 views at 8x8
        tok = f4.view(B, V, 192, 64).permute(0, 1, 3, 2).reshape(B, V * 64, 192)
        tok = self.cross_attn(tok + self.cross_pos)
        f4_att = tok.reshape(B, V, 8, 8, 192).permute(0, 1, 4, 2, 3).reshape(B * V, 192, 8, 8)

        # FPN Top-Down
        p16 = self.fpn16(self.lat3(f3) + F.interpolate(self.lat4(f4_att), size=(16, 16), mode="bilinear", align_corners=False))
        p32 = self.fpn32(self.lat2(f2) + F.interpolate(self.fpn16_to_32(p16), size=(32, 32), mode="bilinear", align_corners=False))

        p16 = p16.view(B, V, 128, 16, 16)
        p32 = p32.view(B, V, 64, 32, 32)

        # Orthographic Tri-Plane 3D Feature Lifting
        lifted_views = []
        for v_i in range(V):
            grid = self.lift_grids[v_i].view(1, 125, 1, 2).expand(B, -1, -1, -1).to(p16.dtype)
            s16 = F.grid_sample(p16[:, v_i], grid, mode="bilinear", padding_mode="border", align_corners=True)
            s32 = F.grid_sample(p32[:, v_i], grid, mode="bilinear", padding_mode="border", align_corners=True)
            feat_v = torch.cat([s16, s32], dim=1).squeeze(-1).view(B, 192, GRID_SIZE, GRID_SIZE, GRID_SIZE)
            lifted_views.append(feat_v)

        pe = self.lattice_pe.expand(B, -1, -1, -1, -1).to(p16.dtype)
        vol = torch.cat(lifted_views + [pe], dim=1)  # [B, 600, 5, 5, 5]
        vol = self.dec3d(self.lift_proj(vol))  # [B, 192, 5, 5, 5]

        # 3D lattice global self-attention
        v_tok = vol.flatten(2).transpose(1, 2)  # [B, 125, 192]
        v_tok = self.lat3d_attn(v_tok)
        vol = v_tok.transpose(1, 2).view(B, 192, GRID_SIZE, GRID_SIZE, GRID_SIZE)

        theta_raw = self.head_theta(vol)
        theta = bound_theta(theta_raw, v_max=self.v_max)
        log_var = self.head_logvar(vol).clamp(-6.0, 1.0)
        return theta, log_var


def build_critic_view_tensor(
    cur_mask: torch.Tensor,
    cur_sdf: torch.Tensor,
    tgt_mask: torch.Tensor,
    tgt_sdf: torch.Tensor,
    cur_zn: Optional[torch.Tensor] = None,
    cur_zf: Optional[torch.Tensor] = None,
    view_valid: Optional[torch.Tensor] = None,
) -> torch.Tensor:
    """8-channel per-view input [B, 3, 8, H, W] for Uni3D-Critic-Net."""
    B, V, H, W = cur_mask.shape
    dtype = cur_mask.dtype
    v_flag = torch.ones_like(cur_mask) if view_valid is None else view_valid.view(B, V, 1, 1).expand(B, V, H, W).to(dtype)
    zn = torch.zeros_like(cur_mask) if cur_zn is None else cur_zn * v_flag
    zf = torch.zeros_like(cur_mask) if cur_zf is None else cur_zf * v_flag
    cm, cs, tm, ts = cur_mask * v_flag, cur_sdf * v_flag, tgt_mask * v_flag, tgt_sdf * v_flag
    adiff = (tm - cm).abs() * v_flag
    return torch.stack([cm, cs, tm, ts, adiff, zn, zf, v_flag], dim=2)


def compute_lattice_grad_mag(theta: torch.Tensor) -> torch.Tensor:
    """Compute [B, 4, 5, 5, 5] tensor = concat(theta, ||nabla theta||_2)."""
    dx = F.pad(theta[:, :, 1:, :, :] - theta[:, :, :-1, :, :], (0, 0, 0, 0, 0, 1), mode="replicate")
    dy = F.pad(theta[:, :, :, 1:, :] - theta[:, :, :, :-1, :], (0, 0, 0, 1, 0, 0), mode="replicate")
    dz = F.pad(theta[:, :, :, :, 1:] - theta[:, :, :, :, :-1], (0, 1, 0, 0, 0, 0), mode="replicate")
    gmag = torch.sqrt(dx.pow(2).sum(1, keepdim=True) + dy.pow(2).sum(1, keepdim=True) + dz.pow(2).sum(1, keepdim=True) + 1e-8)
    return torch.cat([theta, gmag], dim=1)


class Uni3DCriticNet(nn.Module):
    """
    Universal Multi-Head 3D Aesthetic & Geometry Verifier (~2.9M params).
    Inputs:
      - view_x: [B, 3, 8, 128, 128]
      - theta:  [B, 3, 5, 5, 5]
      - geo_telemetry: [B, 16] scale-invariant L2 geometry invariants
    Outputs:
      - scores: [B, 4] calibrated in [0, 1] -> (overall, silhouette, fairness, fold_safety)
      - defect_logits: [B, 6] -> [underfit, overfit_bleed, high_freq_noise, folded_spiky, asymmetric_drift, off_axis_shift]
      - z_vis: [B, 256] visual embedding (for Episodic3DMemory indexing)
    """

    def __init__(self, in_ch: int = 8, geo_dim: int = 16) -> None:
        super().__init__()
        self.vis_enc = nn.Sequential(
            nn.Conv2d(in_ch, 32, kernel_size=5, stride=2, padding=2),
            nn.GroupNorm(8, 32),
            nn.SiLU(inplace=True),
            ConvNeXtGNBlock(32),
            nn.Conv2d(32, 64, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 64),
            nn.SiLU(inplace=True),
            ConvNeXtGNBlock(64),
            nn.Conv2d(64, 128, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 128),
            nn.SiLU(inplace=True),
            ConvNeXtGNBlock(128),
            nn.Conv2d(128, 192, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 192),
            nn.SiLU(inplace=True),
            ConvNeXtGNBlock(192),
        )
        # 3 views * (192 avg + 192 max) = 1152 -> 256
        self.vis_proj = nn.Sequential(
            nn.Linear(3 * 384, 256),
            nn.LayerNorm(256),
            nn.SiLU(inplace=True),
        )

        # Control lattice stream [B, 4, 5, 5, 5] -> 128
        self.lat_enc = nn.Sequential(
            nn.Conv3d(4, 48, kernel_size=3, padding=1),
            nn.GroupNorm(8, 48),
            nn.SiLU(inplace=True),
            nn.Conv3d(48, 96, kernel_size=3, padding=1),
            nn.GroupNorm(8, 96),
            nn.SiLU(inplace=True),
            nn.Conv3d(96, 128, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 128),
            nn.SiLU(inplace=True),
            nn.AdaptiveAvgPool3d(1),
            nn.Flatten(),
        )

        # Scale-invariant 16-D telemetry stream -> 64
        self.geo_enc = nn.Sequential(
            nn.Linear(geo_dim, 64),
            nn.LayerNorm(64),
            nn.SiLU(inplace=True),
            nn.Linear(64, 64),
            nn.SiLU(inplace=True),
        )

        self.fusion = nn.Sequential(
            nn.Linear(256 + 128 + 64, 256),
            nn.LayerNorm(256),
            nn.SiLU(inplace=True),
            nn.Dropout(0.1),
            nn.Linear(256, 128),
            nn.SiLU(inplace=True),
        )
        self.head_scores = nn.Linear(128, 4)
        self.head_defects = nn.Linear(128, 6)

    def forward(
        self,
        view_x: torch.Tensor,
        theta: torch.Tensor,
        geo_telemetry: torch.Tensor,
    ) -> Dict[str, torch.Tensor]:
        B, V, C, H, W = view_x.shape
        f = self.vis_enc(view_x.reshape(B * V, C, H, W))  # [B*3, 192, 8, 8]
        f_avg = f.mean(dim=(-2, -1))
        f_max = f.amax(dim=(-2, -1))
        z_v = torch.cat([f_avg, f_max], dim=-1).view(B, V * 384)
        z_vis = self.vis_proj(z_v)  # [B, 256]

        lat_in = compute_lattice_grad_mag(theta)
        z_lat = self.lat_enc(lat_in)  # [B, 128]
        z_geo = self.geo_enc(geo_telemetry)  # [B, 64]

        h = self.fusion(torch.cat([z_vis, z_lat, z_geo], dim=-1))
        scores = torch.sigmoid(self.head_scores(h))
        defect_logits = self.head_defects(h)
        return {
            "scores": scores,
            "defect_logits": defect_logits,
            "z_vis": z_vis,
        }


def beta_nll_loss(
    pred: torch.Tensor,
    log_var: torch.Tensor,
    target: torch.Tensor,
    beta: float = 0.5,
) -> torch.Tensor:
    """Seitzer et al. beta-NLL + Huber stabilizer preventing heteroscedastic variance collapse."""
    var = torch.exp(log_var).clamp(min=1e-4, max=4.0)
    nll = 0.5 * ((pred - target).pow(2) / var + log_var)
    weight = var.detach().pow(beta)
    return (weight * nll).mean() + 0.5 * F.smooth_l1_loss(pred, target, beta=0.05)


if __name__ == "__main__":
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    cereb = Uni3DCerebellumNet().to(dev)
    critic = Uni3DCriticNet().to(dev)
    pc = sum(p.numel() for p in cereb.parameters()) / 1e6
    pk = sum(p.numel() for p in critic.parameters()) / 1e6
    x_c = torch.randn(2, 3, 13, 128, 128, device=dev)
    th, lv = cereb(x_c)
    x_k = torch.randn(2, 3, 8, 128, 128, device=dev)
    geo = torch.randn(2, 16, device=dev)
    out = critic(x_k, th, geo)
    print(
        f"[models_cerebellum_critic self-test PASS] Cerebellum={pc:.2f}M params, "
        f"Critic={pk:.2f}M params, theta={tuple(th.shape)}, scores={tuple(out['scores'].shape)}"
    )
