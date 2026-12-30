"""
Universal Hybrid Neural-Warm-Start + Batched Pure-PyTorch CUDA Diffeomorphic Polish
+ `Uni3D-Critic-Net` Best-of-N Selector (cuda_polish_solver.py)

Supports ALL 3 Ablation Arms & Production Universal 3D Inference:
  - Arm A (`pure_cuda`): Zero-init iterative CUDA B-spline SVF solver (T=35 iso-time or T=120 generous)
  - Arm B (`zero_shot_cerebellum`): Single forward pass of trained Uni3D-Cerebellum-Net (<20 ms)
  - Arm C_mean (`hybrid_mean`): Cerebellum warm-start + 35-step CUDA polish (K=1)
  - Arm C (`hybrid_best_of_n`): Cerebellum warm-start (theta_hat, sigma_hat) -> K=4 uncertainty-guided
    candidates -> concurrent batched 35-step CUDA polish -> Uni3D-Critic-Net + Hard Safety Gate Best-of-4!

Works identically on:
  - Synthetic 3-view (Front/Side/Top) with or without depth
  - Real-world 2D concept turnarounds (Front/Side or Front/Side/Back) with zero depth!
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn.functional as F

from diffeo_field import (
    CANON_HALF_EXTENT,
    DEFAULT_RK2_STEPS,
    DEFAULT_V_MAX,
    GRID_SIZE,
    bound_theta,
    compute_mesh_invariants,
    denormalize_from_canonical,
    enforce_x_symmetry,
    integrate_diffeo_rk2,
    lattice_smoothness_loss,
    normalize_to_canonical,
)
from models_cerebellum_critic import (
    Uni3DCerebellumNet,
    Uni3DCriticNet,
    build_cerebellum_view_tensor,
    build_critic_view_tensor,
)
from ortho_raster_cuda import (
    compute_3view_metrics,
    compute_batch_2d_sdf,
    differentiable_3view_loss,
    eval_barycentric_points,
    extract_contour_points_norm,
    rasterize_3views_hard,
    sample_surface_barycentric,
)


def _assemble_16d_telemetry(
    inv: Dict[str, float],
    theta: torch.Tensor,
    mv: Dict[str, torch.Tensor],
    idx: int = 0,
) -> torch.Tensor:
    device = theta.device
    t_flip = torch.flip(theta[idx], dims=[1]) * torch.tensor([-1.0, 1.0, 1.0], device=device).view(3, 1, 1, 1)
    sym_err = float((theta[idx] - t_flip).abs().mean().item())
    vec = [
        float(np.clip(inv["min_det_J"], -2.0, 2.0)),
        float(np.clip(inv["p05_det_J"], -2.0, 2.0)),
        float(np.clip(inv["mean_abs_log_det_J"], 0.0, 5.0)),
        float(np.clip(inv["max_stretch"], 0.0, 5.0)),
        float(inv["flipped_face_ratio"]),
        float(inv["lap_roughness_ratio"]),
        float(inv["mean_dihedral_delta"]),
        float(inv["p95_dihedral_delta"]),
        sym_err,
        float(inv["centroid_shift"]),
        float(inv["log_vol_ratio"]),
        float(mv["iou_front"][idx].item()),
        float(mv["iou_side"][idx].item()),
        float(mv["iou_top"][idx].item()),
        float(mv["bnd_chamfer_2d"][idx].item()),
        float(mv["ext_sdf_mean"][idx].item()),
    ]
    return torch.tensor(vec, device=device, dtype=torch.float32)


class UniversalHybridSolver:
    """Loads trained Uni3D-Cerebellum-Net & Uni3D-Critic-Net and executes Arms A / B / C_mean / C."""

    def __init__(
        self,
        cerebellum_ckpt: Optional[str | Path] = None,
        critic_ckpt: Optional[str | Path] = None,
        device: Optional[torch.device] = None,
    ) -> None:
        self.device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.cerebellum: Optional[Uni3DCerebellumNet] = None
        self.critic: Optional[Uni3DCriticNet] = None

        if cerebellum_ckpt is not None and Path(cerebellum_ckpt).exists():
            ck = torch.load(cerebellum_ckpt, map_location=self.device, weights_only=False)
            self.cerebellum = Uni3DCerebellumNet().to(self.device)
            self.cerebellum.load_state_dict(ck["model_state"])
            self.cerebellum.eval()

        if critic_ckpt is not None and Path(critic_ckpt).exists():
            ck = torch.load(critic_ckpt, map_location=self.device, weights_only=False)
            self.critic = Uni3DCriticNet().to(self.device)
            self.critic.load_state_dict(ck["model_state"])
            self.critic.eval()

    @torch.no_grad()
    def predict_zero_shot(
        self,
        cur_mask: torch.Tensor,
        cur_sdf: torch.Tensor,
        tgt_mask: torch.Tensor,
        tgt_sdf: torch.Tensor,
        active_views: Optional[torch.Tensor] = None,
        sym_x: bool = False,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """Single forward pass (<20 ms) of Uni3D-Cerebellum-Net."""
        assert self.cerebellum is not None, "Cerebellum checkpoint not loaded"
        vx = build_cerebellum_view_tensor(
            cur_mask, cur_sdf, tgt_mask, tgt_sdf, view_valid=active_views
        )
        with torch.amp.autocast("cuda", enabled=(self.device.type == "cuda"), dtype=torch.bfloat16):
            th, lv = self.cerebellum(vx)
        th = th.float()
        sigma = torch.exp(0.5 * lv.float()).clamp(0.01, 0.25)
        if sym_x:
            th = enforce_x_symmetry(th)
        return th, sigma

    def polish_batched_cuda(
        self,
        pts_opt: torch.Tensor,
        tgt_mask: torch.Tensor,
        tgt_sdf: torch.Tensor,
        init_theta: torch.Tensor,
        n_steps: int = 35,
        lr: float = 0.035,
        lap_weight: float = 0.06,
        sym_x: bool = False,
        active_views: Optional[torch.Tensor] = None,
        use_soft_dice: bool = True,
    ) -> torch.Tensor:
        """
        Concurrent batched pure-PyTorch CUDA diffeomorphic polish for K candidates simultaneously.
        Args:
            pts_opt: [1, M, 3] or [K, M, 3] canonical optimization points (M ~ 2048..3072)
            tgt_mask, tgt_sdf: [1, 3, H, W]
            init_theta: [K, 3, 5, 5, 5]
        Returns:
            theta_polished: [K, 3, 5, 5, 5] bounded in [-V_max, +V_max]
        """
        K = init_theta.shape[0]
        if pts_opt.shape[0] == 1 and K > 1:
            pts_k = pts_opt.expand(K, -1, -1)
        else:
            pts_k = pts_opt
        tm_k = tgt_mask.expand(K, -1, -1, -1)
        ts_k = tgt_sdf.expand(K, -1, -1, -1)
        av_k = active_views.expand(K, -1) if active_views is not None else torch.ones((K, 3), device=self.device)
        tgt_cnt, _ = extract_contour_points_norm(tgt_mask, n_contour=256)
        tgt_cnt_k = tgt_cnt.expand(K, -1, -1, -1)

        # Map init_theta inside tanh domain smoothly
        clipped = (init_theta / DEFAULT_V_MAX).clamp(-0.96, 0.96)
        theta_raw = torch.atanh(clipped).detach().clone().requires_grad_(True)

        opt = torch.optim.Adam([theta_raw], lr=lr)
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, n_steps), eta_min=lr * 0.12)

        for _ in range(n_steps):
            opt.zero_grad(set_to_none=True)
            th = bound_theta(theta_raw, DEFAULT_V_MAX)
            if sym_x:
                th = enforce_x_symmetry(th)
            p_def, _ = integrate_diffeo_rk2(pts_k, th, n_steps=DEFAULT_RK2_STEPS, apply_tanh_bound=False)
            d_loss = differentiable_3view_loss(
                p_def, tm_k, ts_k, tgt_contour_uv=tgt_cnt_k, active_views=av_k, use_soft_dice=use_soft_dice
            )
            reg = lattice_smoothness_loss(th)
            loss = d_loss["total"] + lap_weight * reg
            loss.backward()
            torch.nn.utils.clip_grad_norm_([theta_raw], 3.0)
            opt.step()
            sched.step()

        with torch.no_grad():
            th_out = bound_theta(theta_raw, DEFAULT_V_MAX)
            if sym_x:
                th_out = enforce_x_symmetry(th_out)
        return th_out.detach()

    def solve_mesh(
        self,
        verts_canon: torch.Tensor,
        faces: torch.Tensor,
        tgt_mask: torch.Tensor,
        tgt_sdf: torch.Tensor,
        mode: str = "hybrid_best_of_n",
        sym_x: bool = False,
        active_views: Tuple[bool, bool, bool] = (True, True, True),
        polish_steps: int = 35,
        n_candidates: int = 4,
        lap_weight: float = 0.06,
        use_soft_dice: bool = True,
        seed: int = 42,
    ) -> Dict[str, Any]:
        """
        Universal mesh solver supporting modes:
          - 'pure_cuda'           (Arm A)
          - 'zero_shot_cerebellum'(Arm B)
          - 'hybrid_mean'         (Arm C_mean, K=1)
          - 'hybrid_best_of_n'    (Arm C, K=4 + Uni3D-Critic Best-of-N)
        """
        device = self.device
        v0 = verts_canon.to(device).float()
        f0 = faces.to(device).long()
        tm = tgt_mask.to(device).float()
        ts = tgt_sdf.to(device).float()
        if tm.ndim == 3:
            tm = tm.unsqueeze(0)
        if ts.ndim == 3:
            ts = ts.unsqueeze(0)
        av = torch.tensor([[1.0 if a else 0.0 for a in active_views]], device=device, dtype=torch.float32)

        gen = torch.Generator(device=device)
        gen.manual_seed(seed)
        f_idx_opt, bary_opt = sample_surface_barycentric(v0, f0, 2048, generator=gen)
        pts_opt = eval_barycentric_points(v0, f0, f_idx_opt, bary_opt).unsqueeze(0)

        # Current 3-view observation for neural models
        f_idx_ev, bary_ev = sample_surface_barycentric(v0, f0, 12288, generator=gen)
        pts_ev0 = eval_barycentric_points(v0, f0, f_idx_ev, bary_ev).unsqueeze(0)

        # Synchronized CUDA timer
        use_cuda_evt = device.type == "cuda"
        if use_cuda_evt:
            ev_start = torch.cuda.Event(enable_timing=True)
            ev_end = torch.cuda.Event(enable_timing=True)
            torch.cuda.synchronize()
            ev_start.record()
        t_wall0 = time.perf_counter()

        if mode == "pure_cuda":
            init_th = torch.zeros((1, 3, GRID_SIZE, GRID_SIZE, GRID_SIZE), device=device)
            th_cands = self.polish_batched_cuda(
                pts_opt, tm, ts, init_th, n_steps=polish_steps, lr=0.045,
                lap_weight=lap_weight, sym_x=sym_x, active_views=av, use_soft_dice=use_soft_dice,
            )
            best_idx = 0
            critic_scores = None

        elif mode == "zero_shot_cerebellum":
            r0 = rasterize_3views_hard(pts_ev0)
            cs0 = compute_batch_2d_sdf(r0["mask"])
            th_hat, _ = self.predict_zero_shot(r0["mask"], cs0, tm, ts, active_views=av, sym_x=sym_x)
            th_cands = th_hat
            best_idx = 0
            critic_scores = None

        elif mode == "hybrid_mean":
            r0 = rasterize_3views_hard(pts_ev0)
            cs0 = compute_batch_2d_sdf(r0["mask"])
            th_hat, _ = self.predict_zero_shot(r0["mask"], cs0, tm, ts, active_views=av, sym_x=sym_x)
            th_cands = self.polish_batched_cuda(
                pts_opt, tm, ts, th_hat, n_steps=polish_steps, lr=0.032,
                lap_weight=lap_weight, sym_x=sym_x, active_views=av, use_soft_dice=use_soft_dice,
            )
            best_idx = 0
            critic_scores = None

        elif mode == "hybrid_best_of_n":
            r0 = rasterize_3views_hard(pts_ev0)
            cs0 = compute_batch_2d_sdf(r0["mask"])
            th_hat, sigma_hat = self.predict_zero_shot(r0["mask"], cs0, tm, ts, active_views=av, sym_x=sym_x)

            # Monotone Trust-Region Best-of-N (discovered from 600-mesh FDR ablation!):
            # Candidate 0 = UNMODIFIED Zero-Shot Uni3D-Cerebellum-Net (strict non-degradation anchor!)
            # Candidates 1..K-1 = Trust-region CUDA polished from mean + uncertainty-guided perturbations
            n_pol = max(1, n_candidates - 1)
            betas = [0.0, 0.30, 0.55][:n_pol]
            g_cpu = torch.Generator(device=device)
            g_cpu.manual_seed(seed + 77)
            inits = []
            for b_val in betas:
                if b_val == 0.0:
                    inits.append(th_hat)
                else:
                    eps = torch.randn(th_hat.shape, device=device, generator=g_cpu)
                    cand = bound_theta(th_hat + b_val * sigma_hat * eps, DEFAULT_V_MAX)
                    if sym_x:
                        cand = enforce_x_symmetry(cand)
                    inits.append(cand)
            init_batch = torch.cat(inits, dim=0)

            th_pol = self.polish_batched_cuda(
                pts_opt, tm, ts, init_batch, n_steps=polish_steps, lr=0.024,
                lap_weight=lap_weight, sym_x=sym_x, active_views=av, use_soft_dice=use_soft_dice,
            )
            th_cands = torch.cat([th_hat, th_pol], dim=0)

            # Evaluate all K candidates with Hard Safety Gate + Uni3D-Critic-Net!
            with torch.no_grad():
                K = th_cands.shape[0]
                v_all, dj_all = integrate_diffeo_rk2(
                    v0.unsqueeze(0).expand(K, -1, -1), th_cands, apply_tanh_bound=False, return_min_det_j=True
                )
                p_all = eval_barycentric_points(v_all, f0, f_idx_ev, bary_ev)
                r_all = rasterize_3views_hard(p_all)
                cs_all = compute_batch_2d_sdf(r_all["mask"])
                mv_all = compute_3view_metrics(
                    r_all["mask"], tm.expand(K, -1, -1, -1), cur_pts=p_all, tgt_sdf=ts.expand(K, -1, -1, -1), active_views=av.expand(K, -1)
                )
                geo_list = []
                safe_mask = []
                for k_i in range(K):
                    inv_k = compute_mesh_invariants(v0, v_all[k_i], f0, det_j=dj_all[k_i])
                    geo_list.append(_assemble_16d_telemetry(inv_k, th_cands, mv_all, idx=k_i))
                    safe_mask.append(inv_k["flipped_faces"] == 0 and inv_k["nan_count"] == 0)

                geo_batch = torch.stack(geo_list, dim=0)
                if self.critic is not None:
                    vx_k = build_critic_view_tensor(
                        r_all["mask"], cs_all, tm.expand(K, -1, -1, -1), ts.expand(K, -1, -1, -1),
                        r_all["z_near"], r_all["z_far"], view_valid=av.expand(K, -1),
                    )
                    c_out = self.critic(vx_k, th_cands, geo_batch)
                    # Blend learned Critic score with exact 3-view IoU tie-breaker under Hard Safety Gate
                    raw_scores = (0.70 * c_out["scores"][:, 0] + 0.30 * mv_all["iou_mean"]).cpu().numpy()
                else:
                    raw_scores = mv_all["iou_mean"].cpu().numpy()

                gated_scores = [float(raw_scores[i]) if safe_mask[i] else -1.0 for i in range(K)]
                best_idx = int(np.argmax(gated_scores))
                critic_scores = [round(s, 4) for s in gated_scores]
        else:
            raise ValueError(f"Unknown solver mode: {mode}")

        with torch.no_grad():
            th_best = th_cands[best_idx : best_idx + 1]
            v_best, dj_best = integrate_diffeo_rk2(
                v0.unsqueeze(0), th_best, apply_tanh_bound=False, return_min_det_j=True
            )
            v_best = v_best[0]
            dj_best = dj_best[0]

        if use_cuda_evt:
            ev_end.record()
            torch.cuda.synchronize()
            latency_ms = float(ev_start.elapsed_time(ev_end))
        else:
            latency_ms = (time.perf_counter() - t_wall0) * 1000.0

        return {
            "theta": th_best.detach(),
            "verts_def": v_best.detach(),
            "det_j": dj_best.detach(),
            "latency_ms": latency_ms,
            "best_cand_idx": best_idx,
            "critic_scores": critic_scores,
        }
