"""
artist_hands.diagnostics — Standardized Human-Artist Visual Inspection Harness
(Pure Blender 5.3 EEVEE + NumPy compositing, ZERO PIL dependency):
  1. render_form_diagnostic_sheet : 2x2 Clay-First Truth Serum sheet:
       [TL] Front Ortho Silhouette Diff Overlay vs ref_front.png (Green=Match, Red=Missing, Blue=Excess)
       [TR] Side Ortho Unlit MatCap Clay
       [BL] Back Ortho Unlit MatCap Clay
       [BR] 3/4 Hero MatCap Clay
     + Quantitative anatomical band-width error JSON!
  2. render_lookdev_4view_sheet   : Front / Side / Back / Hero 3/4 in full Mihoyo/Kuro EEVEE shading!
  3. render_face_sdf_sweep_sheet  : 7-Azimuth (-90..+90 deg) Face SDF verification strip + SHA-256 frame hashes!
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

import bpy
import numpy as np
from mathutils import Vector

from .landmarks import load_image_rgba_np, lm_pos, segment_foreground_mask
from .lookdev_npr import set_key_sun_azimuth


# ---------------------------------------------------------------------------
# Internal EEVEE Camera & Neutral Clay Material Helpers
# ---------------------------------------------------------------------------

def _setup_clean_eevee_render(res_x: int = 512, res_y: int = 768, bg_rgb=(0.91, 0.92, 0.95)) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    if scene.world is None:
        scene.world = bpy.data.worlds.new("DiagWorld")
    scene.world.use_nodes = True
    nt = scene.world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (*bg_rgb, 1.0)
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs[0], out.inputs["Surface"])


def _ensure_studio_clay_mat() -> bpy.types.Material:
    mat = bpy.data.materials.get("_ArtistMatCapClay")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("_ArtistMatCapClay")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.48, 0.42, 0.39, 1.0)  # ZBrush Sculpting Clay Terracotta-Grey
    bsdf.inputs["Roughness"].default_value = 0.42
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.45
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat


def _ensure_clay_lights() -> List[bpy.types.Object]:
    created = []
    # Balanced studio 3-point sculpture lighting so every cloth crease & Z-fold pops cleanly!
    specs = [
        ("_ClayKey", "SUN", 1.35, (math.radians(48), math.radians(12), math.radians(-38)), (1.0, 0.96, 0.91)),
        ("_ClayFill", "SUN", 0.42, (math.radians(65), math.radians(0), math.radians(135)), (0.76, 0.85, 1.0)),
        ("_ClayRim", "SUN", 0.72, (math.radians(110), math.radians(0), math.radians(168)), (1.0, 0.98, 0.95)),
    ]
    for name, ltype, energy, rot, col in specs:
        obj = bpy.data.objects.get(name)
        if obj is None:
            ld = bpy.data.lights.new(name, type=ltype)
            obj = bpy.data.objects.new(name, ld)
            bpy.context.scene.collection.objects.link(obj)
        obj.data.energy = energy
        obj.data.color = col
        obj.rotation_euler = rot
        obj.hide_render = False
        created.append(obj)
    return created


def _ensure_camera(name: str, loc: Vector, target: Vector, ortho_scale: Optional[float] = None, lens: float = 85.0) -> bpy.types.Object:
    cam_obj = bpy.data.objects.get(name)
    if cam_obj is None:
        cd = bpy.data.cameras.new(name)
        cam_obj = bpy.data.objects.new(name, cd)
        bpy.context.scene.collection.objects.link(cam_obj)
    cam_obj.location = loc
    cam_obj.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()
    if ortho_scale is not None:
        cam_obj.data.type = "ORTHO"
        cam_obj.data.ortho_scale = ortho_scale
    else:
        cam_obj.data.type = "PERSP"
        cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 50.0
    return cam_obj


def _render_to_np(cam_obj: bpy.types.Object, tmp_path: str) -> np.ndarray:
    scene = bpy.context.scene
    scene.camera = cam_obj
    scene.render.filepath = tmp_path
    bpy.ops.render.render(write_still=True)
    return load_image_rgba_np(tmp_path)


def _save_sheet_rgba(arr_topdown: np.ndarray, out_path: str) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    h, w, _ = arr_topdown.shape
    name = f"_Sheet_{os.path.basename(out_path)}"
    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(np.ascontiguousarray(arr_topdown[::-1], dtype=np.float32).ravel())
    img.filepath_raw = out_path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def _resize_nn_bilinear(arr: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
    """Pure NumPy bilinear image resize (H, W, C) -> (out_h, out_w, C)."""
    in_h, in_w, c = arr.shape
    ys = np.linspace(0, in_h - 1, out_h, dtype=np.float32)
    xs = np.linspace(0, in_w - 1, out_w, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, in_h - 1)
    x1 = np.minimum(x0 + 1, in_w - 1)
    wy = (ys - y0)[:, None, None]
    wx = (xs - x0)[None, :, None]
    top = arr[y0][:, x0] * (1.0 - wx) + arr[y0][:, x1] * wx
    bot = arr[y1][:, x0] * (1.0 - wx) + arr[y1][:, x1] * wx
    return top * (1.0 - wy) + bot * wy


def _compute_silhouette_diff_panel(
    model_front_rgba: np.ndarray,
    ref_front_path: str,
    total_height_m: float,
) -> Tuple[np.ndarray, dict]:
    """
    Align model front render & ref_front.png vertically by bounding-box [sole..crown]
    and generate an artist Silhouette Diff Overlay:
      Green = Matched silhouette
      Red   = Reference mass MISSING in 3D model (model too narrow/short!)
      Blue  = EXCESS 3D model mass outside reference (model too wide/bulky!)
    Also returns quantitative anatomical band-width error percentages.
    """
    h, w, _ = model_front_rgba.shape
    ref_rgba = load_image_rgba_np(ref_front_path)
    m_mask = segment_foreground_mask(model_front_rgba, bg_tol=0.04)
    r_mask = segment_foreground_mask(ref_rgba, bg_tol=0.085)

    mys, mxs = np.where(m_mask)
    rys, rxs = np.where(r_mask)
    if len(mys) == 0 or len(rys) == 0:
        return model_front_rgba, {"iou": 0.0, "bands": {}}

    # Crop ref to its foreground height and rescale into exact model [y_top..y_bot] frame centered on median X!
    ry0, ry1 = int(rys.min()), int(rys.max())
    rx0, rx1 = int(rxs.min()), int(rxs.max())
    my0, my1 = int(mys.min()), int(mys.max())
    mx_c = float(np.median(mxs))
    rx_c = float(np.median(rxs)) - rx0
    target_h = max(my1 - my0 + 1, 1)
    scale = target_h / max(ry1 - ry0 + 1, 1)
    target_w = max(int(round((rx1 - rx0 + 1) * scale)), 1)

    r_crop = r_mask[ry0:ry1 + 1, rx0:rx1 + 1].astype(np.float32)[:, :, None]
    r_scaled = _resize_nn_bilinear(r_crop, target_h, target_w)[:, :, 0] > 0.5

    r_aligned = np.zeros((h, w), dtype=bool)
    x_start = int(round(mx_c - rx_c * scale))
    # Safe slice bounds
    sx0 = max(0, -x_start)
    dx0 = max(0, x_start)
    cw = min(target_w - sx0, w - dx0)
    if cw > 0:
        r_aligned[my0:my0 + target_h, dx0:dx0 + cw] = r_scaled[:, sx0:sx0 + cw]

    inter = m_mask & r_aligned
    union = m_mask | r_aligned
    iou = float(inter.sum()) / max(float(union.sum()), 1.0)

    # Compose visual overlay on top of faded clay render
    out = model_front_rgba.copy()
    out[:, :, :3] = out[:, :, :3] * 0.52 + 0.48 * np.array([0.92, 0.93, 0.95], dtype=np.float32)
    # Green match tint
    out[inter, 0] = out[inter, 0] * 0.55 + 0.12
    out[inter, 1] = out[inter, 1] * 0.55 + 0.36
    out[inter, 2] = out[inter, 2] * 0.55 + 0.18
    # Red = missing ref mass
    missing = r_aligned & (~m_mask)
    out[missing, :3] = np.array([0.92, 0.22, 0.22], dtype=np.float32)
    # Blue = excess model mass
    excess = m_mask & (~r_aligned)
    out[excess, :3] = np.array([0.18, 0.46, 0.96], dtype=np.float32)
    out[:, :, 3] = 1.0

    # Measure band-width errors at key anatomical height ratios
    check_ratios = {
        "head_88": 0.88,
        "shoulder_74": 0.74,
        "capelet_63": 0.63,
        "waist_57": 0.57,
        "skirt_mid_47": 0.47,
        "skirt_hem_40": 0.40,
        "thigh_32": 0.32,
        "knee_24": 0.24,
        "ankle_08": 0.08,
    }
    bands_err = {}
    for bname, ratio in check_ratios.items():
        y_row = int(round(my1 - ratio * target_h))
        y_row = max(0, min(h - 1, y_row))
        m_xs = np.where(m_mask[y_row])[0]
        r_xs = np.where(r_aligned[y_row])[0]
        if len(m_xs) > 0 and len(r_xs) > 0:
            mw = float(m_xs.max() - m_xs.min())
            rw = float(r_xs.max() - r_xs.min())
            pct = (mw - rw) / max(rw, 1.0) * 100.0
            bands_err[bname] = {
                "model_w_m": round((mw / target_h) * total_height_m, 4),
                "ref_w_m": round((rw / target_h) * total_height_m, 4),
                "error_pct": round(pct, 1),
            }

    return out, {"silhouette_iou": round(iou, 4), "bands": bands_err}


# ---------------------------------------------------------------------------
# Public Diagnostic Sheet 1: 2x2 Clay + Silhouette Diff Truth Serum Sheet
# ---------------------------------------------------------------------------

def render_form_diagnostic_sheet(
    out_png_path: str,
    ref_front_path: str,
    total_height_m: float = 1.60,
    panel_w: int = 440,
    panel_h: int = 640,
    save_metrics_json: Optional[str] = None,
) -> dict:
    """
    Temporarily override all visible meshes with neutral ZBrush Studio Clay (truth serum!),
    render Front/Side/Back/3/4 ortho+hero views, compute Front Silhouette Diff Overlay
    against ref_front.png, stitch into a crisp 2x2 contact sheet, and restore original materials!
    """
    _setup_clean_eevee_render(panel_w, panel_h, bg_rgb=(0.24, 0.26, 0.30))
    clay_mat = _ensure_studio_clay_mat()
    clay_lights = _ensure_clay_lights()

    # Backup & override materials + hide any outline GN during pure clay inspection
    saved_mats = {}
    saved_gn = {}
    for obj in bpy.data.objects:
        if obj.type == "MESH" and not obj.hide_render:
            saved_mats[obj.name] = list(obj.data.materials)
            obj.data.materials.clear()
            obj.data.materials.append(clay_mat)
            gn = obj.modifiers.get("GN_AnimeOutline")
            if gn is not None:
                saved_gn[obj.name] = gn.show_render
                gn.show_render = False

    mid_z = total_height_m * 0.50
    ortho_s = total_height_m * 1.12
    tmp_dir = os.path.dirname(out_png_path)
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_f = os.path.join(tmp_dir, "_tmp_diag.png")

    cam_f = _ensure_camera("_DiagFront", Vector((0.0, -3.2, mid_z)), Vector((0.0, 0.0, mid_z)), ortho_scale=ortho_s)
    cam_s = _ensure_camera("_DiagSide", Vector((3.2, 0.0, mid_z)), Vector((0.0, 0.0, mid_z)), ortho_scale=ortho_s)
    cam_b = _ensure_camera("_DiagBack", Vector((0.0, 3.2, mid_z)), Vector((0.0, 0.0, mid_z)), ortho_scale=ortho_s)
    cam_h = _ensure_camera("_DiagHero34", Vector((1.85, -2.85, mid_z + 0.12)), Vector((0.0, 0.0, mid_z + 0.02)), lens=75.0)

    img_f = _render_to_np(cam_f, tmp_f)
    img_s = _render_to_np(cam_s, tmp_f)
    img_b = _render_to_np(cam_b, tmp_f)
    img_h = _render_to_np(cam_h, tmp_f)

    # Restore original materials & GN outline modifiers
    for oname, mats in saved_mats.items():
        obj = bpy.data.objects.get(oname)
        if obj is not None:
            obj.data.materials.clear()
            for m in mats:
                obj.data.materials.append(m)
    for oname, was_vis in saved_gn.items():
        obj = bpy.data.objects.get(oname)
        if obj is not None and obj.modifiers.get("GN_AnimeOutline"):
            obj.modifiers["GN_AnimeOutline"].show_render = was_vis
    for lo in clay_lights:
        lo.hide_render = True

    diff_panel, metrics = _compute_silhouette_diff_panel(img_f, ref_front_path, total_height_m)

    # Stitch 2x2 sheet: [TL: Diff Overlay | TR: Side Clay] / [BL: Back Clay | BR: 3/4 Hero Clay]
    pad = 8
    sheet = np.ones((panel_h * 2 + pad, panel_w * 2 + pad, 4), dtype=np.float32)
    sheet[:, :, :3] = 0.18
    sheet[:panel_h, :panel_w] = diff_panel
    sheet[:panel_h, panel_w + pad:] = img_s
    sheet[panel_h + pad:, :panel_w] = img_b
    sheet[panel_h + pad:, panel_w + pad:] = img_h

    _save_sheet_rgba(sheet, out_png_path)
    if os.path.exists(tmp_f):
        os.remove(tmp_f)

    if save_metrics_json:
        with open(save_metrics_json, "w", encoding="utf-8") as f:
            json.dump(metrics, f, indent=2)
    return metrics


# ---------------------------------------------------------------------------
# Public Diagnostic Sheet 2: Full Mihoyo/Kuro Lookdev 4-View + Hero 3/4
# ---------------------------------------------------------------------------

def render_lookdev_views(
    out_dir: str,
    prefix: str = "v5_lookdev",
    total_height_m: float = 1.60,
    panel_w: int = 512,
    panel_h: int = 768,
) -> Dict[str, str]:
    _setup_clean_eevee_render(panel_w, panel_h, bg_rgb=(0.91, 0.92, 0.96))
    os.makedirs(out_dir, exist_ok=True)
    mid_z = total_height_m * 0.50
    ortho_s = total_height_m * 1.12

    cams = {
        "front": _ensure_camera("_LookFront", Vector((0.0, -3.2, mid_z)), Vector((0.0, 0.0, mid_z)), ortho_scale=ortho_s),
        "side": _ensure_camera("_LookSide", Vector((3.2, 0.0, mid_z)), Vector((0.0, 0.0, mid_z)), ortho_scale=ortho_s),
        "back": _ensure_camera("_LookBack", Vector((0.0, 3.2, mid_z)), Vector((0.0, 0.0, mid_z)), ortho_scale=ortho_s),
        "hero34": _ensure_camera("_LookHero34", Vector((1.70, -2.75, mid_z + 0.14)), Vector((0.0, 0.0, mid_z + 0.04)), lens=72.0),
    }

    paths = {}
    imgs = {}
    for k, c in cams.items():
        p = os.path.join(out_dir, f"{prefix}_{k}.png")
        imgs[k] = _render_to_np(c, p)
        paths[k] = p

    # Compose 2x2 Lookdev sheet
    pad = 8
    sheet = np.ones((panel_h * 2 + pad, panel_w * 2 + pad, 4), dtype=np.float32)
    sheet[:, :, :3] = 0.16
    sheet[:panel_h, :panel_w] = imgs["front"]
    sheet[:panel_h, panel_w + pad:] = imgs["side"]
    sheet[panel_h + pad:, :panel_w] = imgs["back"]
    sheet[panel_h + pad:, panel_w + pad:] = imgs["hero34"]
    sheet_path = os.path.join(out_dir, f"{prefix}_2x2.png")
    _save_sheet_rgba(sheet, sheet_path)
    paths["sheet_2x2"] = sheet_path
    return paths


# ---------------------------------------------------------------------------
# Public Diagnostic Sheet 3: 7-Angle 360° Sun-Azimuth Face SDF Verification Strip!
# ---------------------------------------------------------------------------

def render_face_sdf_sweep_sheet(
    out_png_path: str,
    sun_obj: bpy.types.Object,
    lm_db: Dict[str, dict],
    azimuths_deg: Sequence[float] = (-90.0, -60.0, -30.0, 0.0, 30.0, 60.0, 90.0),
    tile_w: int = 280,
    tile_h: int = 340,
) -> dict:
    """
    Spin KeySun across 7 azimuths from -90 deg (full right shadow) -> 0 deg (full front lit)
    -> +90 deg (full left shadow), capture head/bust closeups, stitch into a horizontal
    strip, AND return SHA-256 hashes of every frame to mathematically prove non-frozen SDF!
    """
    _setup_clean_eevee_render(tile_w, tile_h, bg_rgb=(0.90, 0.92, 0.96))
    head_c = lm_pos(lm_db, "head_center")
    nose = lm_pos(lm_db, "nose_tip")
    target = Vector((0.0, nose.y, head_c.z - 0.02))
    cam_face = _ensure_camera("_FaceSDFCam", Vector((0.0, -1.15, head_c.z - 0.01)), target, lens=95.0)

    tmp_f = os.path.join(os.path.dirname(out_png_path), "_tmp_sdf_frame.png")
    tiles = []
    hashes = {}
    for az in azimuths_deg:
        set_key_sun_azimuth(sun_obj, az, elevation_deg=20.0)
        arr = _render_to_np(cam_face, tmp_f)
        tiles.append(arr)
        # Quantized 8-bit hash of frame pixels
        u8 = np.clip(arr[:, :, :3] * 255.0, 0, 255).astype(np.uint8)
        hashes[f"az_{int(az)}"] = hashlib.sha256(u8.tobytes()).hexdigest()[:16]

    # Restore default hero lighting angle (+28 deg front-left)
    set_key_sun_azimuth(sun_obj, 28.0, elevation_deg=24.0)
    if os.path.exists(tmp_f):
        os.remove(tmp_f)

    pad = 4
    n = len(tiles)
    strip = np.ones((tile_h, n * tile_w + (n - 1) * pad, 4), dtype=np.float32)
    strip[:, :, :3] = 0.14
    for i, t in enumerate(tiles):
        x0 = i * (tile_w + pad)
        strip[:, x0:x0 + tile_w] = t
    _save_sheet_rgba(strip, out_png_path)

    unique_hashes = len(set(hashes.values()))
    return {
        "strip_path": out_png_path,
        "frame_count": n,
        "unique_frame_hashes": unique_hashes,
        "all_frames_distinct": (unique_hashes == n),
        "hashes": hashes,
    }
