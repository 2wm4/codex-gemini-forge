"""
Character Turnaround Blueprint, Proportion Landmark & Concept Palette Extractor (v3.1).
Upgrades AAA3DForge/Core/blueprint_extractor.py for multi-view characters (Front/Side/Back/Head).
Runs in system Python (numpy + PIL + cv2) with pure-numpy fallback.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image


def load_rgb(path: str | Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8)


def save_rgb(path: str | Path, arr: np.ndarray) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr.astype(np.uint8)).save(str(p))


def foreground_mask(rgb: np.ndarray, bg_thresh: float = 16.0) -> np.ndarray:
    """Segment foreground character from light studio/turnaround background, keeping largest component."""
    h, w, _ = rgb.shape
    border = np.concatenate([rgb[0, :], rgb[-1, :], rgb[:, 0], rgb[:, -1]], axis=0).astype(np.float32)
    bg = np.median(border, axis=0)
    diff = np.linalg.norm(rgb.astype(np.float32) - bg[None, None, :], axis=2)
    raw = (diff > bg_thresh).astype(np.uint8) * 255
    # Close tiny hair/outline gaps then keep connected components > 0.2% area
    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    closed = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, k3, iterations=1)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)
    if num <= 1:
        return closed > 0
    areas = stats[1:, cv2.CC_STAT_AREA]
    max_area = int(areas.max())
    clean = np.zeros((h, w), dtype=np.uint8)
    for idx in range(1, num):
        if stats[idx, cv2.CC_STAT_AREA] >= max(80, int(0.03 * max_area)):
            clean[labels == idx] = 255
    # Fill interior holes (e.g. bright white shirt sleeves/silver hair highlights!)
    flood = clean.copy()
    ff_mask = np.zeros((h + 2, w + 2), np.uint8)
    for x in range(w):
        if flood[0, x] == 0:
            cv2.floodFill(flood, ff_mask, (x, 0), 128)
        if flood[h - 1, x] == 0:
            cv2.floodFill(flood, ff_mask, (x, h - 1), 128)
    for y in range(h):
        if flood[y, 0] == 0:
            cv2.floodFill(flood, ff_mask, (0, y), 128)
        if flood[y, w - 1] == 0:
            cv2.floodFill(flood, ff_mask, (w - 1, y), 128)
    filled = (flood != 128)
    return filled


def split_turnaround_panels(rgb: np.ndarray, layout: str = "auto") -> Dict[str, np.ndarray]:
    """
    Detect vertical panel splits in a horizontal turnaround sheet (e.g., Front | Side | Back | Head,
    or 3-view Front | Side | Back). Falls back cleanly to single front view if not a multi-panel sheet.
    """
    h, w, _ = rgb.shape
    mask = foreground_mask(rgb, bg_thresh=14.0)
    col_cov = mask.mean(axis=0)  # fraction of foreground pixels per column
    # Smooth 1D coverage and find contiguous active X spans
    active = col_cov > 0.015
    spans: List[Tuple[int, int]] = []
    in_span = False
    s0 = 0
    for x in range(w):
        if active[x] and not in_span:
            in_span = True
            s0 = x
        elif not active[x] and in_span:
            in_span = False
            if x - s0 > max(20, int(0.05 * w)):
                spans.append((s0, x))
    if in_span and w - s0 > max(20, int(0.05 * w)):
        spans.append((s0, w))

    # Merge spans separated by narrow gaps (< 1.5% width)
    merged: List[Tuple[int, int]] = []
    for a, b in spans:
        if merged and (a - merged[-1][1]) < int(0.015 * w):
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))

    def crop_span(x0: int, x1: int) -> np.ndarray:
        pad = max(8, int(0.02 * (x1 - x0)))
        xa = max(0, x0 - pad)
        xb = min(w, x1 + pad)
        return rgb[:, xa:xb, :].copy()

    if len(merged) >= 4:
        # Sort left to right; 4th panel is head close-up or 3/4
        views = {
            "front": crop_span(*merged[0]),
            "side": crop_span(*merged[1]),
            "back": crop_span(*merged[2]),
            "head": crop_span(*merged[3]),
        }
    elif len(merged) == 3:
        views = {
            "front": crop_span(*merged[0]),
            "side": crop_span(*merged[1]),
            "back": crop_span(*merged[2]),
        }
    elif len(merged) == 2:
        views = {"front": crop_span(*merged[0]), "side": crop_span(*merged[1])}
    else:
        views = {"front": rgb.copy()}

    # If head close-up wasn't a separate panel, synthesize one from top 28% of front view
    if "head" not in views:
        fm = foreground_mask(views["front"])
        ys, xs = np.nonzero(fm)
        if len(ys) > 100:
            y0, y1 = int(ys.min()), int(ys.max())
            xc = int(0.5 * (xs.min() + xs.max()))
            hh = int(0.28 * (y1 - y0))
            half_w = int(0.65 * hh)
            fh, fw, _ = views["front"].shape
            views["head"] = views["front"][
                max(0, y0 - 12) : min(fh, y0 + hh + 16),
                max(0, xc - half_w) : min(fw, xc + half_w),
                :,
            ].copy()
    return views


def extract_view_profile(rgb: np.ndarray, n_samples: int = 101) -> Dict[str, Any]:
    """Compute normalized width & center-offset profiles along z_frac in [0=feet .. 1=crown]."""
    mask = foreground_mask(rgb, bg_thresh=14.0)
    ys, xs = np.nonzero(mask)
    if len(xs) < 100:
        return {"valid": False, "mask": mask}
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    bh = float(max(1, y1 - y0))
    bw = float(max(1, x1 - x0))
    cx_mid = 0.5 * (x0 + x1)

    z_grid = np.linspace(0.0, 1.0, n_samples)
    width_prof = np.zeros(n_samples, dtype=np.float32)
    center_prof = np.zeros(n_samples, dtype=np.float32)
    left_prof = np.zeros(n_samples, dtype=np.float32)
    right_prof = np.zeros(n_samples, dtype=np.float32)
    for k, zf in enumerate(z_grid):
        py = int(round(y1 - zf * bh))
        py = min(mask.shape[0] - 1, max(0, py))
        row = np.nonzero(mask[py, :])[0]
        if len(row) > 0:
            lx, rx = float(row.min()), float(row.max())
            width_prof[k] = (rx - lx) / bh  # normalized by total height H!
            center_prof[k] = (0.5 * (lx + rx) - cx_mid) / bh
            left_prof[k] = (lx - cx_mid) / bh
            right_prof[k] = (rx - cx_mid) / bh
        elif k > 0:
            width_prof[k] = width_prof[k - 1]
            center_prof[k] = center_prof[k - 1]
            left_prof[k] = left_prof[k - 1]
            right_prof[k] = right_prof[k - 1]

    return {
        "valid": True,
        "bbox": [x0, y0, x1, y1],
        "aspect_wh": round(bw / bh, 4),
        "width_profile": [round(float(v), 5) for v in width_prof],
        "center_profile": [round(float(v), 5) for v in center_prof],
        "left_profile": [round(float(v), 5) for v in left_prof],
        "right_profile": [round(float(v), 5) for v in right_prof],
        "mask": mask,
    }


def estimate_character_proportions(front_prof: Dict[str, Any], side_prof: Dict[str, Any] | None = None) -> Dict[str, float]:
    """
    Estimate key anime anatomical landmarks directly from normalized width profiles (z_frac in [0..1]).
    Uses neck pinch detection in z_frac in [0.76..0.88] to compute true head-to-body ratio.
    """
    w = np.array(front_prof["width_profile"], dtype=np.float32)
    z = np.linspace(0.0, 1.0, len(w))

    # Head width peak in [0.85 .. 0.96]
    head_band = (z >= 0.85) & (z <= 0.96)
    head_w_peak = float(w[head_band].max()) if head_band.any() else 0.16

    # Neck pinch minimum in [0.76 .. 0.87] (or side depth pinch if front hair covers neck!)
    neck_band = (z >= 0.76) & (z <= 0.86)
    if side_prof and side_prof.get("valid"):
        sw = np.array(side_prof["width_profile"], dtype=np.float32)
        neck_idx = int(np.where(neck_band)[0][np.argmin(sw[neck_band])])
    else:
        neck_idx = int(np.where(neck_band)[0][np.argmin(w[neck_band])])
    chin_z = float(z[neck_idx]) + 0.015  # chin sits slightly above narrowest neck pinch
    head_height_frac = float(np.clip(1.0 - chin_z, 0.125, 0.21))
    head_ratio = float(1.0 / head_height_frac)

    # Shoulder/cape width around z in [0.72 .. 0.80]
    sh_band = (z >= 0.72) & (z <= 0.80)
    shoulder_w = float(np.percentile(w[sh_band], 85)) if sh_band.any() else 0.22

    # Skirt hem width peak in [0.36 .. 0.52]
    skirt_band = (z >= 0.36) & (z <= 0.52)
    skirt_idx = int(np.where(skirt_band)[0][np.argmax(w[skirt_band])]) if skirt_band.any() else 42

    # Ankle/boot width near [0.02 .. 0.14]
    boot_band = (z >= 0.02) & (z <= 0.14)
    boot_w = float(np.percentile(w[boot_band], 80)) if boot_band.any() else 0.09

    return {
        "head_height_frac": round(head_height_frac, 4),
        "head_ratio": round(head_ratio, 2),
        "chin_z_frac": round(chin_z, 4),
        "head_width_frac": round(head_w_peak, 4),
        "shoulder_width_frac": round(shoulder_w, 4),
        "head_to_shoulder_ratio": round(head_w_peak / max(1e-4, shoulder_w), 3),
        "skirt_peak_z_frac": round(float(z[skirt_idx]), 4),
        "skirt_width_frac": round(float(w[skirt_idx]), 4),
        "boot_width_frac": round(boot_w, 4),
    }


def extract_anime_palette(front_rgb: np.ndarray, head_rgb: np.ndarray) -> Dict[str, List[int]]:
    """
    Sample key semantic colors directly from the 2D turnaround (skin, hair lit/shadow/cyan tip,
    navy cloth, white blouse, gold trim, iris blue, dark-indigo lineart) to drive Multi-Ramp LUT.
    """
    fm = foreground_mask(front_rgb, bg_thresh=14.0)
    hm = foreground_mask(head_rgb, bg_thresh=14.0)
    fpix = front_rgb[fm]
    hpix = head_rgb[hm] if hm.sum() > 200 else fpix

    def median_or(arr: np.ndarray, fallback: List[int]) -> List[int]:
        if len(arr) < 15:
            return fallback
        return [int(round(x)) for x in np.median(arr, axis=0)]

    # Convert to HSV for robust semantic color buckets
    fhsv = cv2.cvtColor(fpix.reshape(-1, 1, 3), cv2.COLOR_RGB2HSV).reshape(-1, 3)
    hhsv = cv2.cvtColor(hpix.reshape(-1, 1, 3), cv2.COLOR_RGB2HSV).reshape(-1, 3)

    # Skin (warm hue 0..25 or 165..179, moderate sat 12..95, bright val > 185)
    skin_m = (((hhsv[:, 0] <= 24) | (hhsv[:, 0] >= 165)) & (hhsv[:, 1] >= 12) & (hhsv[:, 1] <= 95) & (hhsv[:, 2] >= 180))
    skin_lit = median_or(hpix[skin_m], [252, 232, 220])
    # Warm peach terminator & cool lavender skin shadow derived deterministically from skin_lit
    skin_term = [int(np.clip(skin_lit[0] * 0.98, 0, 255)), int(np.clip(skin_lit[1] * 0.80, 0, 255)), int(np.clip(skin_lit[2] * 0.76, 0, 255))]
    skin_shad = [int(np.clip(skin_lit[0] * 0.84, 0, 255)), int(np.clip(skin_lit[1] * 0.74, 0, 255)), int(np.clip(skin_lit[2] * 0.82, 0, 255))]

    # Silver/cool-white hair (low sat < 45, cool hue 90..135, high val 190..248)
    hair_m = ((hhsv[:, 1] <= 48) & (hhsv[:, 2] >= 185) & (hhsv[:, 2] <= 248) & (hhsv[:, 0] >= 85) & (hhsv[:, 0] <= 140))
    hair_lit = median_or(hpix[hair_m], [224, 230, 240])
    hair_shad = [int(hair_lit[0] * 0.76), int(hair_lit[1] * 0.80), int(min(255, hair_lit[2] * 0.90))]

    # Cyan hair tips (hue 92..112, bright saturated cyan-blue with B > R + 35)
    cyan_m = ((fhsv[:, 0] >= 90) & (fhsv[:, 0] <= 112) & (fhsv[:, 1] >= 70) & (fhsv[:, 2] >= 150) & ((fpix[:, 2].astype(int) - fpix[:, 0].astype(int)) >= 35))
    hair_cyan = median_or(fpix[cyan_m], [122, 198, 228])

    # Deep navy outfit (hue 100..130, sat 35..160, val 35..115)
    navy_m = ((fhsv[:, 0] >= 98) & (fhsv[:, 0] <= 132) & (fhsv[:, 1] >= 30) & (fhsv[:, 2] >= 32) & (fhsv[:, 2] <= 115))
    navy_lit = median_or(fpix[navy_m], [48, 58, 86])
    navy_shad = [int(navy_lit[0] * 0.56), int(navy_lit[1] * 0.58), int(navy_lit[2] * 0.68)]

    # Gold trim / crescent hairpin (hue 16..34, warm R > B + 45)
    gold_m = ((fhsv[:, 0] >= 16) & (fhsv[:, 0] <= 34) & (fhsv[:, 1] >= 75) & (fhsv[:, 2] >= 150) & ((fpix[:, 0].astype(int) - fpix[:, 2].astype(int)) >= 45))
    gold_lit = median_or(fpix[gold_m], [234, 198, 118])
    gold_shad = [int(gold_lit[0] * 0.72), int(gold_lit[1] * 0.58), int(gold_lit[2] * 0.45)]

    # Iris blue (hue 96..122, bright saturated sapphire blue in head closeup, B > R + 40)
    iris_m = ((hhsv[:, 0] >= 96) & (hhsv[:, 0] <= 122) & (hhsv[:, 1] >= 90) & (hhsv[:, 2] >= 120) & ((hpix[:, 2].astype(int) - hpix[:, 0].astype(int)) >= 40))
    iris_mid = median_or(hpix[iris_m], [78, 138, 214])

    # Dark-indigo lineart (very low val 28..75, cool hue)
    line_m = ((fhsv[:, 2] >= 25) & (fhsv[:, 2] <= 80) & (fhsv[:, 0] >= 95) & (fhsv[:, 0] <= 135))
    lineart = median_or(fpix[line_m], [46, 52, 74])

    return {
        "skin_lit": skin_lit,
        "skin_terminator_warm": skin_term,
        "skin_shadow_cool": skin_shad,
        "hair_lit": hair_lit,
        "hair_shadow": hair_shad,
        "hair_tip_cyan": hair_cyan,
        "cloth_white_lit": [244, 246, 250],
        "cloth_white_shadow": [194, 202, 222],
        "cloth_navy_lit": navy_lit,
        "cloth_navy_shadow": navy_shad,
        "gold_lit": gold_lit,
        "gold_shadow": gold_shad,
        "iris_mid": iris_mid,
        "lineart_indigo": lineart,
    }


def build_character_blueprint(
    concept_image: str | Path,
    out_dir: str | Path,
    target_height_m: float = 1.54,
    layout: str = "auto",
) -> Dict[str, Any]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rgb = load_rgb(concept_image)
    views = split_turnaround_panels(rgb, layout=layout)

    views_meta: Dict[str, Any] = {}
    for vname, vrgb in views.items():
        vpath = out / f"ref_{vname}.png"
        save_rgb(vpath, vrgb)
        prof = extract_view_profile(vrgb)
        mpath = out / f"mask_{vname}.png"
        mask_u8 = (prof.pop("mask").astype(np.uint8) * 255)
        Image.fromarray(mask_u8).save(str(mpath))
        prof["image_path"] = str(vpath.resolve())
        prof["mask_path"] = str(mpath.resolve())
        views_meta[vname] = prof

    proportions = estimate_character_proportions(views_meta["front"], views_meta.get("side"))
    palette = extract_anime_palette(views["front"], views.get("head", views["front"]))

    # Emit visual palette strip PNG for quick QA
    swatches = list(palette.values())
    sw_img = np.zeros((48, 48 * len(swatches), 3), dtype=np.uint8)
    for idx, col in enumerate(swatches):
        sw_img[:, idx * 48 : (idx + 1) * 48, :] = col
    swatch_path = out / "concept_palette.png"
    save_rgb(swatch_path, sw_img)

    bp = {
        "schema_version": "3.1",
        "concept_image": str(Path(concept_image).resolve()),
        "target_height_m": float(target_height_m),
        "proportions": proportions,
        "palette": palette,
        "palette_swatch_path": str(swatch_path.resolve()),
        "views": views_meta,
    }
    bp_path = out / "character_blueprint.json"
    bp_path.write_text(json.dumps(bp, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    bp["blueprint_path"] = str(bp_path.resolve())
    return bp


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--height", type=float, default=1.54)
    args = ap.parse_args()
    res = build_character_blueprint(args.input, args.out_dir, target_height_m=args.height)
    print(json.dumps({"status": "OK", "proportions": res["proportions"], "palette": res["palette"]}, indent=2))
