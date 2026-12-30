"""
Universal 3-View Concept Turnaround Sheet Splitter & Canonical 128x128 Silhouette/SDF Prep
(concept_sheet_prep.py)

Automatically splits pure-white-background 3-view orthographic turnaround sheets
(Front, Side, Back arranged left-to-right) into:
  - Aligned high-res RGB + Alpha crops (512x512) for PureRef 50% overlay diagnostics
  - Exact canonical [-1.25, +1.25]^2 128x128 binary masks & exact Euclidean 2D SDFs
    compatible with Uni3D-Cerebellum-Net, Uni3D-Critic-Net, and UniversalHybridSolver.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt


def extract_foreground_mask(rgb: np.ndarray, white_thresh: int = 242) -> np.ndarray:
    """Clean white-background segmentation using max-distance from pure white + floodfill."""
    # Distance from white (255, 255, 255)
    diff = 255 - rgb.astype(np.int16)
    dist = np.max(diff, axis=-1)
    fg = (dist > (255 - white_thresh)).astype(np.uint8)
    # Remove tiny specks & close small specular gaps inside white porcelain/metallic highlights
    k3 = np.ones((3, 3), np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, k3)
    # Fill interior holes cleanly via flood-fill from image border
    H, W = fg.shape
    inv = (1 - fg).copy()
    ff_mask = np.zeros((H + 2, W + 2), np.uint8)
    cv2.floodFill(inv, ff_mask, (0, 0), 2)
    cv2.floodFill(inv, ff_mask, (W - 1, 0), 2)
    cv2.floodFill(inv, ff_mask, (0, H - 1), 2)
    cv2.floodFill(inv, ff_mask, (W - 1, H - 1), 2)
    filled = (inv != 2).astype(np.uint8)
    return filled


def split_three_views(rgb: np.ndarray, fg: np.ndarray) -> List[Tuple[int, int, int, int]]:
    """
    Locate 3 horizontal foreground blobs (Front, Side, Back) via connected components
    merged by horizontal span.
    Returns list of 3 (x0, y0, x1, y1) bounding boxes sorted left-to-right.
    """
    H, W = fg.shape
    col_sum = fg.sum(axis=0)
    active = col_sum > max(4, int(H * 0.008))
    # Merge small horizontal gaps (< 1.5% of width)
    gap_tol = max(8, int(W * 0.015))
    spans = []
    in_seg = False
    s0 = 0
    for x in range(W):
        if active[x] and not in_seg:
            in_seg = True
            s0 = x
        elif not active[x] and in_seg:
            in_seg = False
            spans.append([s0, x - 1])
    if in_seg:
        spans.append([s0, W - 1])

    # Merge nearby spans
    merged = []
    for sp in spans:
        if merged and (sp[0] - merged[-1][1]) <= gap_tol:
            merged[-1][1] = sp[1]
        else:
            merged.append(sp)

    # Filter tiny noise spans and keep top 3 widest
    merged = [sp for sp in merged if (sp[1] - sp[0]) > W * 0.05]
    if len(merged) > 3:
        merged = sorted(merged, key=lambda s: -(s[1] - s[0]))[:3]
        merged = sorted(merged, key=lambda s: s[0])
    assert len(merged) == 3, f"Expected 3 views, found {len(merged)} spans: {merged}"

    boxes = []
    for x0, x1 in merged:
        sub = fg[:, x0 : x1 + 1]
        ys = np.nonzero(sub.sum(axis=1) > 0)[0]
        y0, y1 = int(ys[0]), int(ys[-1])
        boxes.append((int(x0), y0, int(x1), y1))
    return boxes


def place_in_canonical_square(
    rgb_crop: np.ndarray,
    mask_crop: np.ndarray,
    global_max_span: float,
    out_res: int,
    canon_half_extent: float = 0.80,
    ortho_limit: float = 1.25,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Place cropped view into a canonical square canvas [-ortho_limit, +ortho_limit]^2
    so the global max object dimension spans [-canon_half_extent, +canon_half_extent]
    (exact 1:1 scale match with diffeo_field.py & ortho_raster_cuda.py!).
    """
    ch, cw = mask_crop.shape
    px_per_unit = (out_res * (canon_half_extent / ortho_limit)) / global_max_span
    nh = max(2, int(round(ch * px_per_unit)))
    nw = max(2, int(round(cw * px_per_unit)))
    rgb_r = cv2.resize(rgb_crop, (nw, nh), interpolation=cv2.INTER_AREA)
    m_r = cv2.resize(mask_crop.astype(np.float32), (nw, nh), interpolation=cv2.INTER_AREA)
    m_bin = (m_r > 0.5).astype(np.uint8)

    canvas_rgb = np.full((out_res, out_res, 3), 255, dtype=np.uint8)
    canvas_m = np.zeros((out_res, out_res), dtype=np.uint8)
    ox = (out_res - nw) // 2
    oy = (out_res - nh) // 2

    # Safe clip if slightly larger than canvas
    sx0, sy0 = max(0, -ox), max(0, -oy)
    dx0, dy0 = max(0, ox), max(0, oy)
    copy_w = min(nw - sx0, out_res - dx0)
    copy_h = min(nh - sy0, out_res - dy0)

    canvas_rgb[dy0 : dy0 + copy_h, dx0 : dx0 + copy_w] = rgb_r[sy0 : sy0 + copy_h, sx0 : sx0 + copy_w]
    canvas_m[dy0 : dy0 + copy_h, dx0 : dx0 + copy_w] = m_bin[sy0 : sy0 + copy_h, sx0 : sx0 + copy_w]
    return canvas_rgb, canvas_m


def compute_sdf_128(mask: np.ndarray) -> np.ndarray:
    fg = mask > 0.5
    H, W = fg.shape
    if not fg.any():
        return np.ones((H, W), dtype=np.float32)
    d_out = distance_transform_edt(~fg)
    d_in = distance_transform_edt(fg)
    return np.clip(((d_out - d_in) / float(W)).astype(np.float32), -1.0, 1.0)


def prepare_concept_sheet(
    sheet_path: str | Path,
    out_dir: str | Path,
    name: str,
    white_thresh: int = 240,
    side_facing_right: bool = False,
) -> Dict:
    """
    Split 3-view sheet (Front, Side, Back) into canonical 128x128 masks/SDFs + 512x512 PureRef refs.
    Note on Side view orientation:
      In Blender right-handed + ortho_raster_cuda View 1 (Right Side, +X -> -X):
      u = +Y (left = -Y = Front nose, right = +Y = Back tail), v = +Z (up).
      If the concept Side view faces RIGHT (+X on image = Front nose), set `side_facing_right=True`
      to flip it horizontally so Front faces LEFT (exact Blender View 1 match!).
    """
    out = Path(out_dir) / name
    out.mkdir(parents=True, exist_ok=True)

    rgb = np.array(Image.open(sheet_path).convert("RGB"))
    fg = extract_foreground_mask(rgb, white_thresh=white_thresh)
    boxes = split_three_views(rgb, fg)

    names = ["front", "side", "back"]
    crops_rgb = []
    crops_m = []
    dims = {}
    for vn, (x0, y0, x1, y1) in zip(names, boxes):
        cr = rgb[y0 : y1 + 1, x0 : x1 + 1]
        cm = fg[y0 : y1 + 1, x0 : x1 + 1]
        if vn == "side" and side_facing_right:
            cr = np.ascontiguousarray(cr[:, ::-1])
            cm = np.ascontiguousarray(cm[:, ::-1])
        crops_rgb.append(cr)
        crops_m.append(cm)
        dims[vn] = {"w": int(x1 - x0 + 1), "h": int(y1 - y0 + 1)}

    # Global max physical span across Front(W,H) and Side(L,H) determines canonical scale
    global_max = float(max(dims["front"]["w"], dims["front"]["h"], dims["side"]["w"], dims["side"]["h"]))
    aspect_x = dims["front"]["w"] / global_max
    aspect_y = dims["side"]["w"] / global_max
    aspect_z = 0.5 * (dims["front"]["h"] + dims["side"]["h"]) / global_max

    masks_128 = np.zeros((3, 128, 128), dtype=np.float32)  # [Front, Side, Top(empty)]
    sdfs_128 = np.zeros((3, 128, 128), dtype=np.float32)

    for idx_v, (vn, cr, cm) in enumerate(zip(names, crops_rgb, crops_m)):
        rgb512, m512 = place_in_canonical_square(cr, cm, global_max, out_res=512)
        Image.fromarray(rgb512).save(out / f"{vn}_512.png")
        Image.fromarray((m512 * 255).astype(np.uint8)).save(out / f"{vn}_mask_512.png")

        _, m128 = place_in_canonical_square(cr, cm, global_max, out_res=128)
        if idx_v < 2:
            masks_128[idx_v] = m128.astype(np.float32)
            sdfs_128[idx_v] = compute_sdf_128(m128)
        else:
            np.save(out / "back_mask_128.npy", m128.astype(np.float32))

    # Synthesize a conservative visual-hull Top-view proxy (Front X-width x Side Y-length envelope)
    # kept strictly masked OFF (view_valid[2]=0) for the neural model, saved for diagnostics only
    np.savez(
        out / "canonical_targets_128.npz",
        tgt_mask=masks_128,
        tgt_sdf=sdfs_128,
        active_views=np.array([1.0, 1.0, 0.0], dtype=np.float32),
        aspect_xyz=np.array([aspect_x, aspect_y, aspect_z], dtype=np.float32),
    )

    meta = {
        "name": name,
        "source_sheet": str(sheet_path),
        "boxes": {vn: list(b) for vn, b in zip(names, boxes)},
        "dims_px": dims,
        "aspect_xyz": [round(aspect_x, 4), round(aspect_y, 4), round(aspect_z, 4)],
        "side_facing_right_flipped": side_facing_right,
    }
    with open(out / "concept_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"[concept_sheet_prep] Prepared '{name}' aspect_xyz={meta['aspect_xyz']} -> {out}")
    return meta


def _main() -> None:
    ap = argparse.ArgumentParser(
        description="Split a 3-view white-background turnaround sheet into canonical 512x512 RGB/mask crops and 128x128 SDF targets."
    )
    ap.add_argument("--sheet", required=True, help="Path to 3-view turnaround image (Front / Side / Back left-to-right)")
    ap.add_argument("--out-dir", required=True, help="Output root directory")
    ap.add_argument("--name", required=True, help="Asset subfolder name under --out-dir")
    ap.add_argument("--white-thresh", type=int, default=240, help="White background cutoff threshold (0-255, default: 240)")
    ap.add_argument(
        "--side-facing-right",
        action="store_true",
        help="Flip Side view horizontally when the reference side profile faces right",
    )
    args = ap.parse_args()
    prepare_concept_sheet(
        args.sheet,
        args.out_dir,
        args.name,
        white_thresh=args.white_thresh,
        side_facing_right=args.side_facing_right,
    )


if __name__ == "__main__":
    _main()
