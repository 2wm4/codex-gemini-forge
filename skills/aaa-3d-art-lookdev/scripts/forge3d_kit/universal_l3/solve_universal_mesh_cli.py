"""
Universal CLI Bridge for Blender 5.3 -> Trained Uni3D-Cerebellum-Net + Uni3D-Critic-Net
(solve_universal_mesh_cli.py)

Usage:
  python solve_universal_mesh_cli.py --in-npz mesh_in.npz --out-npz mesh_out.npz \
      --mode hybrid_best_of_n --polish-steps 45 --sym-x 1 --lap-weight 0.08

Accepts any topology (verts [N,3], faces [F,3], tgt_mask [3,128,128], tgt_sdf [3,128,128],
active_views [3], optional pin_gate [N] in [0,1]) -> runs UniversalHybridSolver on RTX 4060 ->
returns deformed vertices in original object space + exact L2 invariants & Critic scores!
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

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
    compute_3view_metrics,
    eval_barycentric_points,
    rasterize_3views_hard,
    sample_surface_barycentric,
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-npz", required=True)
    ap.add_argument("--out-npz", required=True)
    ap.add_argument("--mode", default="hybrid_best_of_n")
    ap.add_argument("--polish-steps", type=int, default=45)
    ap.add_argument("--n-candidates", type=int, default=4)
    ap.add_argument("--sym-x", type=int, default=1)
    ap.add_argument("--lap-weight", type=float, default=0.08)
    ap.add_argument("--use-soft-dice", type=int, default=1)
    ap.add_argument("--ckpt-dir", default=r"e:\BlenderProject\universal_3d_forge_l3\checkpoints")
    args = ap.parse_args()

    d = np.load(args.in_npz)
    verts_orig = torch.from_numpy(d["verts"].astype(np.float32))
    faces = torch.from_numpy(d["faces"].astype(np.int64))
    tgt_mask = torch.from_numpy(d["tgt_mask"].astype(np.float32))
    tgt_sdf = torch.from_numpy(d["tgt_sdf"].astype(np.float32))
    av_np = d["active_views"].astype(np.float32) if "active_views" in d else np.array([1.0, 1.0, 1.0], np.float32)
    active_views = tuple(bool(x > 0.5) for x in av_np[:3])
    pin_gate_np = d["pin_gate"].astype(np.float32) if "pin_gate" in d else None

    ckpt_dir = Path(args.ckpt_dir)
    solver = UniversalHybridSolver(
        cerebellum_ckpt=ckpt_dir / "uni3d_cerebellum_seed42.pt",
        critic_ckpt=ckpt_dir / "uni3d_critic_seed42.pt",
    )
    device = solver.device

    verts_orig_d = verts_orig.to(device)
    faces_d = faces.to(device)
    v_canon, center, scale = normalize_to_canonical(verts_orig_d, half_extent=CANON_HALF_EXTENT)

    # Initial IoU before deformation
    gen = torch.Generator(device=device)
    gen.manual_seed(42)
    f_idx, bary = sample_surface_barycentric(v_canon, faces_d, 16384, generator=gen)
    p0 = eval_barycentric_points(v_canon, faces_d, f_idx, bary).unsqueeze(0)
    r0 = rasterize_3views_hard(p0)
    av_t = torch.tensor([[1.0 if a else 0.0 for a in active_views]], device=device)
    mv0 = compute_3view_metrics(r0["mask"], tgt_mask.to(device).unsqueeze(0), cur_pts=p0, tgt_sdf=tgt_sdf.to(device).unsqueeze(0), active_views=av_t)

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

    # If pin_gate is provided (partial ROI), re-integrate with exact C^1 pin_gate
    if pin_gate_np is not None:
        pg = torch.from_numpy(pin_gate_np).to(device).view(1, -1, 1)
        v_def_c, dj = integrate_diffeo_rk2(
            v_canon.unsqueeze(0), sol["theta"], apply_tanh_bound=False, pin_gate=pg, return_min_det_j=True
        )
        v_def_c = v_def_c[0]
        dj = dj[0]
    else:
        v_def_c = sol["verts_def"]
        dj = sol["det_j"]

    p1 = eval_barycentric_points(v_def_c, faces_d, f_idx, bary).unsqueeze(0)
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
