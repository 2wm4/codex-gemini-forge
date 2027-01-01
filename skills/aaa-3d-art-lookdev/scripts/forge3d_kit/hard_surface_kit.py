"""
hard_surface_kit.py — AAA3DForge v7.0 Phase A Verified Hard-Surface & Parity Utilities.

Closes all empirical v6/v8/Robot-v1/v2 findings:
  1. mirror_mesh_clean()          -> Suffix-safe _L/_R rename + continuous UV island flip (fixes LedSole & broken UV welds)
  2. apply_weighted_bevel_normals -> Track B Mid-Poly hard-surface shading (bans global SubSurf Lv2 ballooning on mechs)
  3. assert_rig_weights_clean()   -> Enforces vgroups <= bones & 0 unweighted verts (fixes Blender 5.x Mesh.copy() duplicate groups)
  4. linear_to_srgb_u8()          -> Exact single-gamma IEC 61966-2-1 encoder (fixes v8 double-gamma grey-blue baked LP)
  5. compute_cage_vs_baked_parity -> Automated foreground MAE / p95 Cage-vs-Baked-LP parity gate (MAE <= 0.02)
  6. compose_4x_roi_audit_sheet() -> Stitches 4x zoomed REF|RENDER ROI crop boards for Stage 4 Blind Art Director audits
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


def suffix_mirror_name(name: str) -> str:
    """Safely flip trailing _L/_R or _l/_r without corrupting substrings like RedSole."""
    if re.search(r"_L$", name):
        return re.sub(r"_L$", "_R", name)
    if re.search(r"_R$", name):
        return re.sub(r"_R$", "_L", name)
    if re.search(r"_l$", name):
        return re.sub(r"_l$", "_r", name)
    if re.search(r"_r$", name):
        return re.sub(r"_r$", "_l", name)
    return f"{name}_Mirror"


def mirror_mesh_clean(obj: Any, new_name: Optional[str] = None, axis: str = "X") -> Any:
    """Duplicate & mirror a Blender mesh cleanly along X=0 while preserving UV welds & normals."""
    import bpy  # lazy import so pure-Python tests run outside Blender
    import bmesh

    target_name = new_name or suffix_mirror_name(obj.name)
    dup_me = obj.data.copy()
    dup_obj = obj.copy()
    dup_obj.name = target_name
    dup_obj.data = dup_me
    dup_obj.vertex_groups.clear()  # prevent Blender 5.x Mesh.copy() stale vgroup accumulation

    for col in obj.users_collection:
        col.objects.link(dup_obj)

    bm = bmesh.new()
    bm.from_mesh(dup_me)
    ax_idx = {"X": 0, "Y": 1, "Z": 2}[axis.upper()]
    for v in bm.verts:
        v.co[ax_idx] = -v.co[ax_idx]
    bmesh.ops.reverse_faces(bm, faces=bm.faces)

    uv_layer = bm.loops.layers.uv.active
    if uv_layer is not None:
        # Whole-island continuous u = 1.0 - u flip preserves shared UV welds (zero SubSurf tear!)
        for f in bm.faces:
            for lp in f.loops:
                lp[uv_layer].uv.x = 1.0 - lp[uv_layer].uv.x

    bm.normal_update()
    bm.to_mesh(dup_me)
    bm.free()
    dup_me.update()
    return dup_obj


def apply_weighted_bevel_normals(
    obj: Any,
    bevel_width: float = 0.0025,
    bevel_segments: int = 1,
    angle_limit_deg: float = 32.0,
) -> None:
    """Apply Track B Mid-Poly hard-surface Bevel + WeightedNormal (never global SubSurf Lv2!)."""
    import math

    if bevel_width > 0.0:
        bev = obj.modifiers.new("HS_Bevel", "BEVEL")
        bev.width = float(bevel_width)
        bev.segments = int(bevel_segments)
        bev.limit_method = "ANGLE"
        bev.angle_limit = math.radians(float(angle_limit_deg))
        bev.harden_normals = False

    wn = obj.modifiers.new("HS_WeightedNormal", "WEIGHTED_NORMAL")
    wn.mode = "FACE_AREA"
    wn.weight = 50
    wn.keep_sharp = True


def assert_rig_weights_clean(mesh_obj: Any, armature_obj: Any, max_unweighted: int = 0) -> Dict[str, Any]:
    """Verify skeletal mesh has no duplicate vertex groups and all vertices carry valid weights."""
    bone_names = {b.name for b in armature_obj.data.bones}
    vg_names = [vg.name for vg in mesh_obj.vertex_groups]
    orphan_groups = [n for n in vg_names if n not in bone_names]

    unweighted = 0
    bad_sum = 0
    for v in mesh_obj.data.vertices:
        wsum = sum(g.weight for g in v.groups)
        if wsum <= 1e-6:
            unweighted += 1
        elif abs(wsum - 1.0) > 0.05:
            bad_sum += 1

    passed = (
        len(vg_names) <= len(bone_names)
        and len(orphan_groups) == 0
        and unweighted <= max_unweighted
    )
    report = {
        "armature_bones": len(bone_names),
        "vgroups": len(vg_names),
        "orphan_groups": orphan_groups,
        "unweighted_verts": unweighted,
        "non_unit_weight_verts": bad_sum,
        "passed": passed,
    }
    if not passed:
        raise AssertionError(f"Rig weight audit failed: {report}")
    return report


def configure_gpu_bake_safe(scene: Any, res: int = 4096) -> Dict[str, Any]:
    """Prevent 8 GB VRAM WDDM stalls during >=4K Cycles baking by disabling Denoiser while baking."""
    prev_denoise = bool(scene.cycles.use_denoising)
    if res >= 4096:
        scene.cycles.use_denoising = False
    return {"prev_use_denoising": prev_denoise, "bake_res": res}


def linear_to_srgb_u8(arr_linear: np.ndarray) -> np.ndarray:
    """Single-pass IEC 61966-2-1 Linear [0,1] -> sRGB uint8 [0,255] (prevents double-gamma!)."""
    x = np.clip(np.asarray(arr_linear, dtype=np.float32), 0.0, 1.0)
    srgb = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-8), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(srgb * 255.0), 0, 255).astype(np.uint8)


def compute_cage_vs_baked_parity(
    cage_rgb_f32: np.ndarray,
    baked_rgb_f32: np.ndarray,
    fg_mask: Optional[np.ndarray] = None,
    max_mae: float = 0.02,
    max_p95: float = 0.08,
) -> Dict[str, Any]:
    """Measure foreground RGB parity between procedural Cage and Baked LP (catches double-gamma)."""
    a = np.asarray(cage_rgb_f32, dtype=np.float32)[..., :3]
    b = np.asarray(baked_rgb_f32, dtype=np.float32)[..., :3]
    if a.max() > 1.5 or b.max() > 1.5:
        a = a / 255.0
        b = b / 255.0
    diff = np.abs(a - b)
    if fg_mask is not None:
        m = np.asarray(fg_mask, dtype=bool)
        vals = diff[m]
    else:
        vals = diff.reshape(-1, 3)
    mae = float(np.mean(vals)) if vals.size else 0.0
    p95 = float(np.percentile(vals, 95)) if vals.size else 0.0
    return {
        "cage_vs_baked_fg_mae": round(mae, 5),
        "cage_vs_baked_fg_p95": round(p95, 5),
        "parity_pass": bool(mae <= max_mae and p95 <= max_p95),
    }


def compose_4x_roi_audit_sheet(
    pairs: Sequence[Tuple[str, str, Tuple[float, float, float, float], str]],
    out_path: str,
    tile: int = 512,
) -> Dict[str, Any]:
    """Stitch 2x2 grid of side-by-side (REF | RENDER) normalized ROI crops for blind Art Director review."""
    from PIL import Image, ImageDraw

    panels: List[Tuple[str, Any]] = []
    for ref_p, ren_p, (bx, by, bw, bh), label in pairs:
        im_ref = Image.open(ref_p).convert("RGB")
        im_ren = Image.open(ren_p).convert("RGB")

        def _crop(im: Any) -> Any:
            W, H = im.size
            x0, y0 = int(round(bx * W)), int(round(by * H))
            x1 = min(W, max(x0 + 2, int(round((bx + bw) * W))))
            y1 = min(H, max(y0 + 2, int(round((by + bh) * H))))
            return im.crop((x0, y0, x1, y1)).resize((tile, tile), Image.Resampling.LANCZOS)

        pair_im = Image.new("RGB", (tile * 2 + 4, tile), (16, 18, 22))
        pair_im.paste(_crop(im_ref), (0, 0))
        pair_im.paste(_crop(im_ren), (tile + 4, 0))
        panels.append((label, pair_im))

    cols = 2 if len(panels) > 1 else 1
    rows = (len(panels) + cols - 1) // cols
    pw, ph = tile * 2 + 4, tile
    pad = 12
    header = 26
    sheet = Image.new("RGB", (cols * pw + (cols + 1) * pad, rows * (ph + header) + (rows + 1) * pad), (225, 228, 232))
    draw = ImageDraw.Draw(sheet)
    for idx, (lbl, pim) in enumerate(panels):
        r, c = divmod(idx, cols)
        x0 = pad + c * (pw + pad)
        y0 = pad + r * (ph + header + pad)
        draw.text((x0 + 4, y0 + 5), f"REF: {lbl}", fill=(25, 30, 38))
        draw.text((x0 + tile + 8, y0 + 5), f"RENDER: {lbl}", fill=(20, 75, 145))
        sheet.paste(pim, (x0, y0 + header))

    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_p, format="PNG", optimize=True)
    return {"output": str(out_p), "size": [sheet.width, sheet.height], "roi_count": len(panels)}


if __name__ == "__main__":
    # Self-test pure Python functions outside Blender
    assert suffix_mirror_name("Kate100_RedSole_R") == "Kate100_RedSole_L"
    assert suffix_mirror_name("Robot_Thigh_L") == "Robot_Thigh_R"
    srgb = linear_to_srgb_u8(np.array([0.0, 0.214, 1.0], dtype=np.float32))
    assert int(srgb[0]) == 0 and 126 <= int(srgb[1]) <= 129 and int(srgb[2]) == 255
    p = compute_cage_vs_baked_parity(np.full((8, 8, 3), 0.5), np.full((8, 8, 3), 0.505))
    assert p["parity_pass"] is True
    print("[hard_surface_kit] SELF_TEST_PASS")
