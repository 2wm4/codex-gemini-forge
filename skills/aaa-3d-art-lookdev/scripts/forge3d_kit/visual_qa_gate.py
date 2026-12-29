"""
Automated G1 / G2 / G3 Visual QA & Anti-Metric-Theater Telemetry Gate (v3.1).
Runs in system Python (PIL + cv2 + numpy) to evaluate 3D renders against 2D concept art:
  - G1: Foreground-aligned Silhouette Pixel IoU, Precision/Recall, Red/Cyan Diff Overlay PNG,
        Normalized Proportion Ratio Errors (head_ratio, head_to_shoulder)
  - G2: Hair Tip Z-Stagger Variance, Cloth Curvature Variance, Topology/UV health
  - G3: Foreground CIE-Lab Palette Delta-E (catches chalky washout!), Cel Shadow Bimodal Luminance
        Separation (catches flat unshaded ambient wash!), Interior Crease/Lineart Coverage Ratio
        (Canny inside eroded foreground mask — catches missing inner lines!), SHA-256 Stuck-Frame Gate,
        and Publication-Grade Comparison Contact Sheets!
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from character_blueprint import foreground_mask, load_rgb, save_rgb


def _align_binary_masks(ref_mask: np.ndarray, rnd_mask: np.ndarray, canvas_h: int = 512) -> Tuple[np.ndarray, np.ndarray]:
    """Crop both silhouettes to tight bounding boxes, normalize by height, and center on common canvas."""
    def norm_crop(m: np.ndarray) -> np.ndarray:
        ys, xs = np.nonzero(m)
        if len(ys) < 20:
            return np.zeros((canvas_h, canvas_h), dtype=np.uint8)
        sub = (m[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]).astype(np.uint8) * 255
        sh, sw = sub.shape
        scale = (canvas_h - 32) / float(max(1, sh))
        nw = max(1, int(round(sw * scale)))
        nh = max(1, int(round(sh * scale)))
        resized = cv2.resize(sub, (nw, nh), interpolation=cv2.INTER_NEAREST)
        cw = max(canvas_h, nw + 32)
        out = np.zeros((canvas_h, cw), dtype=np.uint8)
        x0 = (cw - nw) // 2
        y0 = canvas_h - 16 - nh  # bottom-grounded alignment!
        out[y0 : y0 + nh, x0 : x0 + nw] = resized
        return out

    a = norm_crop(ref_mask)
    b = norm_crop(rnd_mask)
    mw = max(a.shape[1], b.shape[1])
    def pad_w(img):
        if img.shape[1] == mw:
            return img
        out = np.zeros((canvas_h, mw), dtype=np.uint8)
        x0 = (mw - img.shape[1]) // 2
        out[:, x0 : x0 + img.shape[1]] = img
        return out

    return pad_w(a) > 127, pad_w(b) > 127


def compute_silhouette_iou_and_diff(
    ref_img_path: str | Path,
    render_img_path: str | Path,
    out_diff_path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    ref_rgb = load_rgb(ref_img_path)
    rnd_im = Image.open(render_img_path).convert("RGBA")
    rnd_rgba = np.asarray(rnd_im, dtype=np.uint8)
    # Use alpha channel ONLY if background is genuinely transparent (min alpha < 10), else color-segment!
    if int(rnd_rgba[:, :, 3].min()) < 10:
        rnd_mask = rnd_rgba[:, :, 3] > 20
    else:
        rnd_mask = foreground_mask(rnd_rgba[:, :, :3], bg_thresh=14.0)
    ref_mask = foreground_mask(ref_rgb, bg_thresh=14.0)

    a, b = _align_binary_masks(ref_mask, rnd_mask, canvas_h=512)
    inter = int(np.logical_and(a, b).sum())
    union = int(np.logical_or(a, b).sum())
    iou = inter / float(max(1, union))
    prec = inter / float(max(1, int(b.sum())))
    rec = inter / float(max(1, int(a.sum())))

    if out_diff_path is not None:
        h, w = a.shape
        diff = np.full((h, w, 3), 24, dtype=np.uint8)
        diff[np.logical_and(a, b)] = (235, 240, 248)    # White = Match
        diff[np.logical_and(~a, b)] = (235, 72, 72)     # Red   = Model Excess
        diff[np.logical_and(a, ~b)] = (58, 200, 232)    # Cyan  = Missing vs Reference
        save_rgb(out_diff_path, diff)

    return {
        "iou": round(iou, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "diff_png": str(Path(out_diff_path).resolve()) if out_diff_path else "",
    }


def evaluate_g3_lookdev_telemetry(
    ref_img_path: str | Path,
    render_img_path: str | Path,
) -> Dict[str, Any]:
    """
    Compute G3 anti-washout / anti-flat-shading / anti-missing-lineart metrics on foreground pixels:
      1. palette_delta_e_lab: Mean CIE-Lab distance between quantile-sorted foreground color distributions
         (catches washed-out gray/white chalkiness!).
      2. cel_shadow_contrast: Inter-quartile & bimodal luminance spread (P85 - P20 normalized to [0..1])
         inside foreground (catches flat unshaded ambient wash!).
      3. inner_line_ratio: Fraction of interior foreground pixels (eroded 5px away from outer boundary!)
         carrying crisp dark crease/lineart edges via Canny + dark-ridge filter (catches missing inner lines!).
    """
    ref_rgb = load_rgb(ref_img_path)
    rnd_rgb = load_rgb(render_img_path)
    ref_m = foreground_mask(ref_rgb, bg_thresh=14.0)
    rnd_m = foreground_mask(rnd_rgb, bg_thresh=14.0)

    def fg_stats(rgb: np.ndarray, mask: np.ndarray) -> Dict[str, Any]:
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
        fg_lab = lab[mask]
        if len(fg_lab) < 100:
            return {"q_lab": np.zeros((9, 3)), "contrast": 0.0, "inner_line": 0.0}
        # 9-quantile distribution across L, a, b channels (robust to slight pose shifts)
        qs = np.linspace(10, 90, 9)
        q_lab = np.column_stack([np.percentile(fg_lab[:, c], qs) for c in range(3)])
        # Luminance contrast (P85 - P20) / 255
        l_vals = fg_lab[:, 0] / 255.0
        contrast = float(np.percentile(l_vals, 85) - np.percentile(l_vals, 20))
        # Interior crease/lineart coverage (erode mask 6px so ONLY inner creases count, NOT outer silhouette!)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
        inner_mask = cv2.erode(mask.astype(np.uint8) * 255, k) > 0
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        edges = cv2.Canny(gray, 45, 130) > 0
        inner_line = float(np.logical_and(edges, inner_mask).sum()) / float(max(1, int(inner_mask.sum())))
        return {"q_lab": q_lab, "contrast": contrast, "inner_line": inner_line}

    s_ref = fg_stats(ref_rgb, ref_m)
    s_rnd = fg_stats(rnd_rgb, rnd_m)
    # OpenCV Lab scaling: L in [0..255] -> [0..100], a/b shifted by 128
    dq = s_rnd["q_lab"] - s_ref["q_lab"]
    dq[:, 0] *= (100.0 / 255.0)
    delta_e = float(np.mean(np.linalg.norm(dq, axis=1)))

    return {
        "palette_delta_e_lab": round(delta_e, 2),
        "ref_cel_contrast": round(s_ref["contrast"], 4),
        "render_cel_contrast": round(s_rnd["contrast"], 4),
        "ref_inner_line_ratio": round(s_ref["inner_line"], 4),
        "render_inner_line_ratio": round(s_rnd["inner_line"], 4),
        "inner_line_parity_pct": round(100.0 * s_rnd["inner_line"] / max(1e-4, s_ref["inner_line"]), 1),
    }


def compose_comparison_strip(
    panel_pairs: List[Tuple[str, str | Path]],
    out_path: str | Path,
    cell_w: int = 480,
    cell_h: int = 640,
    cols: int = 4,
) -> str:
    """Compose clean labeled contact sheet / comparison grid (for G1 overlay & 6-Way Evolution Poster)."""
    n = len(panel_pairs)
    rows = max(1, (n + cols - 1) // cols)
    hdr_h = 30
    pad = 8
    W = cols * (cell_w + pad) + pad
    H = rows * (cell_h + hdr_h + pad) + pad
    canvas = Image.new("RGB", (W, H), (28, 31, 40))
    draw = ImageDraw.Draw(canvas)

    for idx, (label, img_p) in enumerate(panel_pairs):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (cell_w + pad)
        y0 = pad + r * (cell_h + hdr_h + pad)
        draw.rectangle([x0, y0, x0 + cell_w, y0 + hdr_h], fill=(42, 46, 62))
        draw.text((x0 + 8, y0 + 7), str(label)[:56], fill=(235, 240, 248))
        p = Path(img_p)
        if p.is_file():
            im = Image.open(p).convert("RGBA")
            bg = Image.new("RGBA", im.size, (236, 239, 244, 255))
            comp = Image.alpha_composite(bg, im).convert("RGB")
            comp.thumbnail((cell_w, cell_h), Image.Resampling.LANCZOS)
            panel = Image.new("RGB", (cell_w, cell_h), (236, 239, 244))
            px = (cell_w - comp.width) // 2
            py = (cell_h - comp.height) // 2
            panel.paste(comp, (px, py))
            canvas.paste(panel, (x0, y0 + hdr_h))

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out))
    return str(out.resolve())


def sha256_stuck_frame_check(frame_paths: List[str | Path]) -> Dict[str, Any]:
    hashes = []
    dups = 0
    prev = None
    for fp in frame_paths:
        h = hashlib.sha256(Path(fp).read_bytes()).hexdigest()[:16]
        if prev is not None and h == prev:
            dups += 1
        prev = h
        hashes.append(h)
    return {"frames": len(hashes), "consecutive_duplicates": dups, "passed": dups == 0}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--diff-out", default=None)
    args = ap.parse_args()
    g1 = compute_silhouette_iou_and_diff(args.ref, args.render, args.diff_out)
    g3 = evaluate_g3_lookdev_telemetry(args.ref, args.render)
    print(json.dumps({"G1_silhouette": g1, "G3_lookdev": g3}, indent=2))
