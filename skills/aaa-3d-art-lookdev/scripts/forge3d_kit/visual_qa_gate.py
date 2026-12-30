"""
Automated G1 / G2 / G3 Visual QA & v5.0 Anti-Metric-Theater Gate.

v5.0 Architectural Upgrades:
  1. RETIRED `cv2.Canny` inner-line pass gating (v3.1 proved Canny rewarded noisy hair-bristle
     artifacts with 90.7% while penalizing clean Mihoyo cel renders at 41.6%). Canny density is
     now strictly non-gating advisory telemetry (`pass_gate: false`).
  2. ADDED `evaluate_v5_anti_boxy_gate`: Hard Layer-1 geometry/provenance floor checking:
       - Zero `fallback_2d_ortho_loft` / zero trig-wave cloth formulas (`1_provenance_and_no_trig_lofts`)
       - Minimum authored garment/hair face floor (`>= 15,000` faces — rejects 6-288 face boxy placeholders)
       - True 16-bit Face SDF + Real BVH LightMap + Multi-Row Ramp (`3_true_baked_lookdev_textures`)
       - Zero World-Space Position.Z Hair Angel Ring hack (`4_no_world_z_hair_hack`)
       - Multi-azimuth Face SDF SHA-256 frame hash distinctness (`5_face_sdf_dynamic_frame_hashes`)
       - Welded Smooth-Normal `GN_AnimeOutline` (`6_gn_smooth_normal_outlines`)
  3. ADDED Anatomical Band-Width Error Telemetry on top of aligned Silhouette Diff Overlays.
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
        y0 = canvas_h - 16 - nh  # bottom-grounded alignment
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

    # Compute anatomical height-band width errors (head, shoulder, waist, skirt hem, knee)
    ys_a = np.nonzero(a)[0]
    band_errors: Dict[str, float] = {}
    if len(ys_a) > 20:
        y_top, y_bot = int(ys_a.min()), int(ys_a.max())
        h_span = max(1, y_bot - y_top)
        for bname, ratio in [("head_88", 0.88), ("shoulder_74", 0.74), ("waist_57", 0.57), ("skirt_hem_40", 0.40), ("knee_24", 0.24)]:
            yr = max(0, min(a.shape[0] - 1, int(round(y_bot - ratio * h_span))))
            xa = np.nonzero(a[yr])[0]
            xb = np.nonzero(b[yr])[0]
            if len(xa) > 0 and len(xb) > 0:
                wa = float(xa.max() - xa.min())
                wb = float(xb.max() - xb.min())
                band_errors[bname] = round((wb - wa) / max(1.0, wa) * 100.0, 1)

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
        "band_width_error_pct": band_errors,
        "advisory_only_note": "Binary silhouette IoU alone NEVER passes G1/G3 without Clay-First VLM inspection & v5 anti-boxy audit.",
        "diff_png": str(Path(out_diff_path).resolve()) if out_diff_path else "",
    }


def evaluate_g3_lookdev_telemetry(
    ref_img_path: str | Path,
    render_img_path: str | Path,
) -> Dict[str, Any]:
    """
    Compute G3 anti-washout / anti-flat-shading metrics on foreground pixels:
      1. palette_delta_e_lab: Mean CIE-Lab quantile distance (catches chalky washout).
      2. cel_shadow_contrast: Luminance spread (P85 - P20) inside foreground (catches flat wash).
      3. Canny inner-line pass gating is RETIRED in v5.0 (emitted strictly as non-gating advisory).
    """
    ref_rgb = load_rgb(ref_img_path)
    rnd_rgb = load_rgb(render_img_path)
    ref_m = foreground_mask(ref_rgb, bg_thresh=14.0)
    rnd_m = foreground_mask(rnd_rgb, bg_thresh=14.0)

    def fg_stats(rgb: np.ndarray, mask: np.ndarray) -> Dict[str, Any]:
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
        fg_lab = lab[mask]
        if len(fg_lab) < 100:
            return {"q_lab": np.zeros((9, 3)), "contrast": 0.0}
        qs = np.linspace(10, 90, 9)
        q_lab = np.column_stack([np.percentile(fg_lab[:, c], qs) for c in range(3)])
        l_vals = fg_lab[:, 0] / 255.0
        contrast = float(np.percentile(l_vals, 85) - np.percentile(l_vals, 20))
        return {"q_lab": q_lab, "contrast": contrast}

    s_ref = fg_stats(ref_rgb, ref_m)
    s_rnd = fg_stats(rnd_rgb, rnd_m)
    dq = s_rnd["q_lab"] - s_ref["q_lab"]
    dq[:, 0] *= (100.0 / 255.0)
    delta_e = float(np.mean(np.linalg.norm(dq, axis=1)))

    return {
        "palette_delta_e_lab": round(delta_e, 2),
        "ref_cel_contrast": round(s_ref["contrast"], 4),
        "render_cel_contrast": round(s_rnd["contrast"], 4),
        "canny_gate_retired": True,
        "canny_note": "cv2.Canny inner-line pass gate retired in v5.0 (Metric Theater); use Clay-First VLM + 6-invariant audit.",
    }


def evaluate_v5_anti_boxy_gate(
    audit_report_path: str | Path,
    min_authored_faces: int = 15000,
) -> Dict[str, Any]:
    """
    Authoritative v5.0 Layer-1 Anti-Boxy & Anti-Formula-Regression Gate.
    Validates `audit_report.json` emitted by `artist_hands.audit.audit_scene_and_code()`.
    """
    p = Path(audit_report_path)
    if not p.is_file():
        return {"passed": False, "error": f"Missing v5 audit report: {p}"}
    data = json.loads(p.read_text(encoding="utf-8"))
    invs = data.get("invariants", {})
    inv1 = invs.get("1_provenance_and_no_trig_lofts", {})
    faces = int(inv1.get("total_authored_faces", 0))
    forbidden = inv1.get("forbidden_hits", [])
    untagged = inv1.get("untagged_meshes", [])

    checks = {
        "all_6_invariants_passed": bool(data.get("all_passed", False)),
        "face_floor_met": faces >= min_authored_faces,
        "zero_forbidden_trig_lofts": len(forbidden) == 0,
        "zero_untagged_meshes": len(untagged) == 0,
        "no_world_z_hair_hack": bool(invs.get("4_no_world_z_hair_hack", {}).get("passed", False)),
        "dynamic_face_sdf_hashes": bool(invs.get("5_face_sdf_dynamic_frame_hashes", {}).get("passed", False)),
    }
    return {
        "schema_version": "5.0-fusion",
        "passed": all(checks.values()),
        "total_authored_faces": faces,
        "checks": checks,
    }


def evaluate_v6_l3_diffeo_gate(
    metrics_json_path: str | Path,
    min_iou: float = 0.65,
    max_lap_roughness: float = 0.15,
) -> Dict[str, Any]:
    """
    v6.0 Universal Neuro-Symbolic L3 Gate:
    Verifies zero discrete triangle flips, zero NaN/Inf, strictly positive diffeomorphic Jacobian
    (min_det_J > 0), surface fairness, and silhouette alignment across arbitrary 3D topologies.
    """
    data = json.loads(Path(metrics_json_path).read_text(encoding="utf-8"))
    # Support direct solver metrics dict or nested case summary
    m = data.get("face_l3_metrics", data)
    flips = int(m.get("flipped_faces", 999))
    nans = int(m.get("nan_count", 999))
    min_det = float(m.get("min_det_J", -1.0))
    lap_r = float(m.get("lap_roughness_ratio", 10.0))
    iou = float(m.get("final_iou_mean", 0.0))
    checks = {
        "zero_flipped_faces": flips == 0,
        "zero_nan_inf": nans == 0,
        "positive_diffeo_jacobian": min_det > 0.0,
        "surface_fairness_ok": lap_r <= max_lap_roughness,
        "silhouette_iou_met": iou >= min_iou,
    }
    return {
        "schema_version": "6.0-universal-l3",
        "passed": all(checks.values()),
        "metrics": {
            "final_iou_mean": iou,
            "flipped_faces": flips,
            "min_det_J": min_det,
            "lap_roughness_ratio": lap_r,
            "nan_count": nans,
        },
        "checks": checks,
    }


def compose_comparison_strip(
    panel_pairs: List[Tuple[str, str | Path]],
    out_path: str | Path,
    cell_w: int = 480,
    cell_h: int = 640,
    cols: int = 4,
) -> str:
    """Compose clean labeled contact sheet / comparison grid (for G1 overlay & Evolution Posters)."""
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
    ap.add_argument("--ref", default=None)
    ap.add_argument("--render", default=None)
    ap.add_argument("--diff-out", default=None)
    ap.add_argument("--v5-audit", default=None, help="Path to artist_hands audit_report.json")
    ap.add_argument("--v6-l3-audit", default=None, help="Path to universal L3 metrics JSON")
    args = ap.parse_args()
    out: Dict[str, Any] = {}
    if args.ref and args.render:
        out["G1_silhouette"] = compute_silhouette_iou_and_diff(args.ref, args.render, args.diff_out)
        out["G3_lookdev"] = evaluate_g3_lookdev_telemetry(args.ref, args.render)
    if args.v5_audit:
        out["v5_anti_boxy_gate"] = evaluate_v5_anti_boxy_gate(args.v5_audit)
    if args.v6_l3_audit:
        out["v6_universal_l3_gate"] = evaluate_v6_l3_diffeo_gate(args.v6_l3_audit)
    print(json.dumps(out, indent=2))
