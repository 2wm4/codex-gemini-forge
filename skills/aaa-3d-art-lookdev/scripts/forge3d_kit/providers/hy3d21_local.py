"""
Portable Headless Local ComfyUI Core Runner for Hunyuan3D 2.1 (8 GB GPU Friendly).
Zero hardcoded paths, zero GUI, zero paid closed-source 3D APIs.

Configure ComfyUI root via `--comfy-root` or env var `COMFYUI_ROOT`.
Proven 8 GB VRAM recipe: native FP16 + ComfyUI LOWVRAM + reserve_vram=1.5 GB
(avoids FP8 `addmm_cuda` crash and WDDM PCIe spill -> ~1.2-1.6 s/it, ~5.6 GB peak VRAM).
"""

from __future__ import annotations

import argparse
from collections import deque
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
from typing import Any


def resolve_comfy_root(cli_root: str) -> Path:
    cand = (cli_root or os.environ.get("COMFYUI_ROOT", "")).strip()
    if not cand:
        raise ValueError("Missing ComfyUI root. Pass --comfy-root <path> or set COMFYUI_ROOT env var.")
    root = Path(cand).resolve()
    if not (root / "comfy").is_dir():
        raise FileNotFoundError(f"Invalid ComfyUI directory (missing comfy/ subdir): {root}")
    return root


def prepare_square_white_bg(
    img_path: Path,
    out_preview: Path,
    size: int = 1024,
    margin: float = 0.07,
    bg_thresh: float = 12.0,
) -> Any:
    """Border flood-fill foreground extraction + pure white square framing."""
    from PIL import Image
    import torch
    im = Image.open(img_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    h, w, _ = arr.shape
    corners = np.concatenate([
        arr[:12, :12].reshape(-1, 3),
        arr[:12, -12:].reshape(-1, 3),
        arr[-12:, :12].reshape(-1, 3),
        arr[-12:, -12:].reshape(-1, 3),
    ], axis=0)
    bg = np.median(corners, axis=0)
    dist = np.linalg.norm(arr - bg[None, None, :], axis=2)

    is_bg = dist < bg_thresh
    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if is_bg[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if is_bg[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_bg[y, 0] and not visited[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if is_bg[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    fg = ~visited
    ys, xs = np.nonzero(fg)
    if len(xs) <= 100:
        raise RuntimeError(f"Foreground mask empty for {img_path}")
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1

    clean = arr.copy()
    clean[visited] = 255.0
    crop = Image.fromarray(np.clip(clean[y0:y1, x0:x1], 0, 255).astype(np.uint8))

    inner = int(round(size * (1.0 - 2.0 * margin)))
    cw, ch = crop.size
    sc = min(inner / float(cw), inner / float(ch))
    nw, nh = max(2, int(round(cw * sc))), max(2, int(round(ch * sc)))
    crop_rs = crop.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGB", (size, size), (255, 255, 255))
    canvas.paste(crop_rs, ((size - nw) // 2, (size - nh) // 2))
    out_preview.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_preview, format="PNG")
    return torch.from_numpy(np.asarray(canvas, dtype=np.float32) / 255.0).unsqueeze(0)


def run_hy3d21(args: argparse.Namespace) -> dict:
    import torch
    import trimesh
    t0 = time.time()
    comfy_root = resolve_comfy_root(args.comfy_root)
    if str(comfy_root) not in sys.path:
        sys.path.insert(0, str(comfy_root))
    os.chdir(str(comfy_root))

    import comfy.cli_args as cli_args
    cli_args.args.lowvram = True
    cli_args.args.reserve_vram = float(args.reserve_vram)
    cli_args.args.force_fp16 = True

    if torch.cuda.is_available():
        torch.backends.cuda.enable_flash_sdp(True)
        torch.backends.cuda.enable_mem_efficient_sdp(True)

    import comfy.model_management as mm
    import nodes
    from comfy_extras.nodes_video_model import ImageOnlyCheckpointLoader
    from comfy_extras.nodes_model_advanced import ModelSamplingAuraFlow
    from comfy_extras.nodes_hunyuan3d import (
        EmptyLatentHunyuan3Dv2,
        Hunyuan3Dv2Conditioning,
        Hunyuan3Dv2ConditioningMultiView,
        VAEDecodeHunyuan3D,
        VoxelToMesh,
    )

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.mv_images:
        mv_paths = [Path(s.strip()).resolve() for s in args.mv_images.split(",")]
        if len(mv_paths) != 4:
            raise ValueError("--mv-images expects front,left,back,right (4 paths)")
        mv_tensors = [
            prepare_square_white_bg(p, out_dir / f"{args.out_stem}_mv_{lbl}.png", size=1024)
            for p, lbl in zip(mv_paths, ("front", "left", "back", "right"))
        ]
    elif args.image:
        img_t = prepare_square_white_bg(Path(args.image).resolve(), out_dir / f"{args.out_stem}_input.png", size=1024)
    else:
        raise ValueError("Provide either --image or --mv-images.")

    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()

    loader = ImageOnlyCheckpointLoader()
    if hasattr(loader, "execute"):
        model, clip_vision, vae = loader.execute(ckpt_name=args.ckpt)
    else:
        model, clip_vision, vae = loader.load_checkpoint(ckpt_name=args.ckpt)

    aura_cls = ModelSamplingAuraFlow
    model = aura_cls.execute(model, shift=1.0)[0] if hasattr(aura_cls, "execute") else aura_cls().patch_aura(model, shift=1.0)[0]

    if args.mv_images:
        cv_outs = [nodes.CLIPVisionEncode().encode(clip_vision, t, crop="center")[0] for t in mv_tensors]
        pos, neg = Hunyuan3Dv2ConditioningMultiView.execute(
            front=cv_outs[0], left=cv_outs[1], back=cv_outs[2], right=cv_outs[3]
        )
    else:
        cv_out = nodes.CLIPVisionEncode().encode(clip_vision, img_t, crop="center")[0]
        pos, neg = Hunyuan3Dv2Conditioning.execute(cv_out)

    del clip_vision
    mm.unload_all_models()
    mm.soft_empty_cache()

    latent = EmptyLatentHunyuan3Dv2.execute(resolution=args.latent_res, batch_size=1)[0]
    t_samp = time.time()
    samples = nodes.common_ksampler(
        model, args.seed, args.steps, args.cfg, "euler", "normal", pos, neg, latent, denoise=1.0
    )[0]
    samp_s = time.time() - t_samp

    del model
    mm.unload_all_models()
    mm.soft_empty_cache()

    t_vae = time.time()
    voxel = VAEDecodeHunyuan3D.execute(
        vae=vae, samples=samples, num_chunks=args.num_chunks, octree_resolution=args.octree
    )[0]
    vae_s = time.time() - t_vae

    mesh_out = VoxelToMesh.execute(voxel=voxel, algorithm="surface net", threshold=0.6)[0]
    verts = mesh_out.vertices[0].detach().cpu().numpy().astype(np.float32)
    faces = mesh_out.faces[0].detach().cpu().numpy().astype(np.int64)

    tm = trimesh.Trimesh(vertices=verts, faces=faces, process=True)
    glb_path = out_dir / f"{args.out_stem}.glb"
    obj_path = out_dir / f"{args.out_stem}.obj"
    tm.export(str(glb_path))
    tm.export(str(obj_path))

    peak_vram_mb = round(torch.cuda.max_memory_allocated() / (1024 * 1024), 1) if torch.cuda.is_available() else 0.0
    meta = {
        "ckpt": args.ckpt,
        "seed": args.seed,
        "steps": args.steps,
        "cfg": args.cfg,
        "latent_res": args.latent_res,
        "octree_resolution": args.octree,
        "vertices": int(len(tm.vertices)),
        "faces": int(len(tm.faces)),
        "is_watertight": bool(tm.is_watertight),
        "bounds_min": [round(float(x), 4) for x in tm.bounds[0]],
        "bounds_max": [round(float(x), 4) for x in tm.bounds[1]],
        "peak_vram_mb": peak_vram_mb,
        "sample_s": round(samp_s, 2),
        "vae_s": round(vae_s, 2),
        "total_s": round(time.time() - t0, 2),
        "glb": str(glb_path),
        "obj": str(obj_path),
    }
    (out_dir / f"{args.out_stem}_metrics.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("[HY3D 2.1] DONE:", json.dumps(meta, indent=2), flush=True)
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description="Portable local 8 GB Hunyuan3D 2.1 headless generator")
    ap.add_argument("--comfy-root", default="", help="ComfyUI root path (or set COMFYUI_ROOT)")
    ap.add_argument("--image", default="", help="Single-view reference image path")
    ap.add_argument("--mv-images", default="", help="Comma-separated front,left,back,right paths")
    ap.add_argument("--out-dir", required=True, help="Output directory")
    ap.add_argument("--out-stem", default="hy3d21_raw", help="Output filename stem")
    ap.add_argument("--ckpt", default="hunyuan_3d_v2.1.safetensors")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--steps", type=int, default=35)
    ap.add_argument("--cfg", type=float, default=5.5)
    ap.add_argument("--latent-res", type=int, default=4096)
    ap.add_argument("--octree", type=int, default=384)
    ap.add_argument("--num-chunks", type=int, default=8000)
    ap.add_argument("--reserve-vram", type=float, default=1.5)
    args = ap.parse_args()
    run_hy3d21(args)


if __name__ == "__main__":
    main()
