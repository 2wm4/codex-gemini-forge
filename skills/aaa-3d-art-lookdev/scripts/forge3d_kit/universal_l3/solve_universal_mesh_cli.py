"""
Universal CLI Bridge for Blender 5.3 -> Trained Uni3D-Cerebellum-Net + Uni3D-Critic-Net
(solve_universal_mesh_cli.py — v3.1.0 with portable checkpoint env, canonical 128x128 mask helper,
and optional 4th-view Back-silhouette regression guard!)

Usage:
  python solve_universal_mesh_cli.py --in-npz mesh_in.npz --out-npz mesh_out.npz \
      --mode hybrid_best_of_n --polish-steps 45 --sym-x 1 --lap-weight 0.08
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import torch

from cuda_polish_solver import UniversalHybridSolver
from diffeo_field import (
    CANON_HALF_EXTENT,
    compute_mesh_invariants,
    denormalize_from_canonical,
    integrate_diffeo_rk2,
    normalize_to_canonical,
)
from ortho_raster_cuda import (
    ORTHO_LIMIT,
    compute_3view_metrics,
    eval_barycentric_points,
    rasterize_3views_hard,
    sample_surface_barycentric,
)


def prepare_128_target_from_masks(
    mask_2d: np.ndarray,
    res: int = 128,
    ortho_limit: float = ORTHO_LIMIT,
    canon_half: float = CANON_HALF_EXTENT,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Resize a cropped foreground binary mask into canonical [res, res] space matching
    ortho_raster_cuda (CANON_HALF_EXTENT / ORTHO_LIMIT -> ~82 px height at 128x128),
    and compute signed distance field in [-ortho_limit, +ortho_limit] grid units.
    """
    from PIL import Image
    from scipy.ndimage import distance_transform_edt

    m = np.asarray(mask_2d) > 0.5
    ys, xs = np.nonzero(m)
    if len(xs) == 0:
        return np.zeros((res, res), dtype=np.float32), np.full((res, res), ortho_limit, dtype=np.float32)
    crop = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = crop.shape
    span_px = int(round(res * (canon_half / float(ortho_limit))))
    if h >= w:
        th = max(2, span_px)
        tw = max(2, int(round(th * w / float(h))))
    else:
        tw = max(2, span_px)
        th = max(2, int(round(tw * h / float(w))))
    rs = np.asarray(Image.fromarray((crop.astype(np.uint8) * 255)).resize((tw, th), Image.Resampling.NEAREST)) > 128
    canvas = np.zeros((res, res), dtype=np.float32)
    y0, x0 = (res - th) // 2, (res - tw) // 2
    canvas[y0:y0 + th, x0:x0 + tw] = rs.astype(np.float32)
    px_unit = (2.0 * float(ortho_limit)) / float(res)
    d_out = distance_transform_edt(canvas < 0.5) * px_unit
    d_in = distance_transform_edt(canvas >= 0.5) * px_unit
    return canvas, (d_out - d_in).astype(np.float32)


def _compute_back_iou(pts_canon: torch.Tensor, back_mask: torch.Tensor) -> float:
    """Evaluate View 3 (Back, looking from +Y -> -Y: horizontal=-X, vertical=+Z) silhouette IoU."""
    p_back = pts_canon.clone()
    p_back[..., 0] = -p_back[..., 0]
    p_back[..., 1] = -p_back[..., 1]
    r_b = rasterize_3views_hard(p_back)
    pred = r_b["mask"][0, 0] > 0.5
    tgt = back_mask > 0.5
    inter = (pred & tgt).sum().item()
    union = (pred | tgt).sum().item()
    return float(inter) / float(max(1, union))


def main() -> None:
    default_ckpt = os.environ.get("FORGE3D_L3_CKPT_DIR", r"e:\BlenderProject\universal_3d_forge_l3\checkpoints")
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-npz", required=True)
    ap.add_argument("--out-npz", required=True)
    ap.add_argument("--mode", default="hybrid_best_of_n")
    ap.add_argument("--polish-steps", type=int, default=45)
    ap.add_argument("--n-candidates", type=int, default=4)
    ap.add_argument("--sym-x", type=int, default=1)
    ap.add_argument("--lap-weight", type=float, default=0.08)
    ap.add_argument("--use-soft-dice", type=int, default=1)
    ap.add_argument("--max-back-drop", type=float, default=0.003)
    ap.add_argument("--ckpt-dir", default=default_ckpt)
    args = ap.parse_args()

    with np.load(args.in_npz) as d:
        verts_orig = torch.from_numpy(d["verts"].astype(np.float32))
        faces = torch.from_numpy(d["faces"].astype(np.int64))
        tgt_mask_raw = torch.from_numpy(d["tgt_mask"].astype(np.float32))
        tgt_sdf_raw = torch.from_numpy(d["tgt_sdf"].astype(np.float32))
        av_np = d["active_views"].astype(np.float32) if "active_views" in d else np.array([1.0, 1.0, 1.0], np.float32)
        pin_gate_np = d["pin_gate"].astype(np.float32) if "pin_gate" in d else None
        back_mask_opt: Optional[torch.Tensor] = None
        if "back_mask" in d:
            back_mask_opt = torch.from_numpy(d["back_mask"].astype(np.float32))
        elif tgt_mask_raw.shape[0] >= 4:
            back_mask_opt = tgt_mask_raw[3]

    tgt_mask = tgt_mask_raw[:3]
    tgt_sdf = tgt_sdf_raw[:3]
    active_views = tuple(bool(x > 0.5) for x in av_np[:3])

    ckpt_dir = Path(args.ckpt_dir)
    solver = UniversalHybridSolver(
        cerebellum_ckpt=ckpt_dir / "uni3d_cerebellum_seed42.pt",
        critic_ckpt=ckpt_dir / "uni3d_critic_seed42.pt",
    )
    device = solver.device

    verts_orig_d = verts_orig.to(device)
    faces_d = faces.to(device)
    v_canon, center, scale = normalize_to_canonical(verts_orig_d, half_extent=CANON_HALF_EXTENT)

    gen = torch.Generator(device=device)
    gen.manual_seed(42)
    f_idx, bary = sample_surface_barycentric(v_canon, faces_d, 16384, generator=gen)
    p0 = eval_barycentric_points(v_canon, faces_d, f_idx, bary).unsqueeze(0)
    r0 = rasterize_3views_hard(p0)
    av_t = torch.tensor([[1.0 if a else 0.0 for a in active_views]], device=device)
    mv0 = compute_3view_metrics(r0["mask"], tgt_mask.to(device).unsqueeze(0), cur_pts=p0, tgt_sdf=tgt_sdf.to(device).unsqueeze(0), active_views=av_t)
    init_back_iou = _compute_back_iou(p0, back_mask_opt.to(device)) if back_mask_opt is not None else None

    sol = solver.solve_mesh(
        v_canon, faces_d, tgt_mask, tgt_sdf,
        mode=args.mode,
        sym_x=bool(args.sym_x),
        active_views=active_views,
        polish_steps=args.polish_steps,
        n_candidates=args.n_candidates,
        lap_weight=args.lap_weight,
        use_soft_dice=bool(args.use_soft_dice),
        seed=42,
    )

    if pin_gate_np is not None:
        pg = torch.from_numpy(pin_gate_np).to(device).view(1, -1, 1)
        v_def_c, dj = integrate_diffeo_rk2(
            v_canon.unsqueeze(0), sol["theta"], apply_tanh_bound=False, pin_gate=pg, return_min_det_j=True
        )
        v_def_c, dj = v_def_c[0], dj[0]
    else:
        v_def_c, dj = sol["verts_def"], sol["det_j"]

    p1 = eval_barycentric_points(v_def_c, faces_d, f_idx, bary).unsqueeze(0)
    final_back_iou = _compute_back_iou(p1, back_mask_opt.to(device)) if back_mask_opt is not None else None
    back_guard_reverted = False
    if init_back_iou is not None and final_back_iou is not None and (init_back_iou - final_back_iou) > args.max_back_drop:
        # Monotone 4-view guard: never allow unconstrained Back regression (Robot v1 R-FINDING-01)
        v_def_c = v_canon
        p1 = p0
        final_back_iou = init_back_iou
        back_guard_reverted = True

    r1 = rasterize_3views_hard(p1)
    mv1 = compute_3view_metrics(r1["mask"], tgt_mask.to(device).unsqueeze(0), cur_pts=p1, tgt_sdf=tgt_sdf.to(device).unsqueeze(0), active_views=av_t)
    inv1 = compute_mesh_invariants(v_canon, v_def_c, faces_d, det_j=dj)

    v_def_world = denormalize_from_canonical(v_def_c, center, scale)
    delta_v = (v_def_world - verts_orig_d).cpu().numpy().astype(np.float32)

    metrics = {
        "mode": args.mode,
        "latency_ms": round(float(sol["latency_ms"]), 2),
        "init_iou_mean": round(float(mv0["iou_mean"][0].item()), 5),
        "final_iou_mean": round(float(mv1["iou_mean"][0].item()), 5),
        "final_iou_front": round(float(mv1["iou_front"][0].item()), 5),
        "final_iou_side": round(float(mv1["iou_side"][0].item()), 5),
        "init_iou_back": round(init_back_iou, 5) if init_back_iou is not None else None,
        "final_iou_back": round(final_back_iou, 5) if final_back_iou is not None else None,
        "back_guard_reverted": back_guard_reverted,
        "final_bnd_chamfer_2d": round(float(mv1["bnd_chamfer_2d"][0].item()), 5),
        "flipped_faces": int(inv1["flipped_faces"]),
        "min_det_J": round(float(inv1["min_det_J"]), 5),
        "lap_roughness_ratio": round(float(inv1["lap_roughness_ratio"]), 5),
        "nan_count": int(inv1["nan_count"]),
        "critic_scores": sol["critic_scores"],
        "best_cand_idx": int(sol["best_cand_idx"]),
    }

    out_p = Path(args.out_npz)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        out_p,
        verts_def=v_def_world.cpu().numpy().astype(np.float32),
        delta_v=delta_v,
        theta=sol["theta"][0].cpu().numpy().astype(np.float32),
        metrics_json=json.dumps(metrics),
    )
    print(f"[solve_universal_mesh_cli] {json.dumps(metrics)}")


if __name__ == "__main__":
    main()
