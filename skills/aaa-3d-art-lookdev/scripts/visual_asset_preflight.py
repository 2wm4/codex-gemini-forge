#!/usr/bin/env python3
"""
AAA 3D/2D Visual Asset Dual-Tier Offline Preflight Auditor (v2.2).

Progressive Enhancement Architecture (Zero-Dependency Baseline + Optional L1 Pixel Upgrade):
  - L0_STATIC_PREFLIGHT_ONLY (Pure Python 3.8+ stdlib, ALWAYS works):
      1. Textures: PNG (IHDR + sRGB/gAMA/iCCP), JPEG (SOF*), TGA, BMP, DDS (DX10),
         OpenEXR -> POT, max dim, bit depth (16-bit Normal/Disp/SDF/AO),
         Linear-vs-sRGB tag guard, BC7/BC5/BC4 mipmapped VRAM budget estimate.
      2. Manifest Budgets: Auto-parses character_manifest.json (quality_tier,
         body_tris/hair_tris caps, shoe UV zero-area/flip/stretch metrics).
      3. 3D Geometry & OpenUSD:
         - .obj  : verts/faces/tris/quads/ngons, >2 non-manifold edges,
                   zero-area degenerate faces, NaN verts, UV presence, bbox.
         - .glb/.gltf : glTF 2.0 JSON chunk -> tris, TEXCOORD_0/1, COLOR_0,
                   NORMAL, alphaMode=BLEND Nanite hazard, NaN bounds.
         - .usda : metersPerUnit, upAxis, Mesh counts, BasisCurves Groom attrs
                   (groom_width, groom_root_uv, groom_group_id), MaterialX check.
      4. Motion Strips: SHA-256 anti-stuck-frame consecutive hash gate.

  - L1_PIXEL_ENHANCED_PREFLIGHT (Auto-enabled when `PIL` + `numpy` are installed;
    disable via `--no-pixel-upgrade`):
      1. BaseColor Anti-Plastic Dielectric Linear Bounds Audit (detects crushed
         pitch-black < 0.012 linear or clipped white > 0.90 linear).
      2. Tangent Normal Pixel Content Audit (blocks empty flat-purple bakes and
         flags inverted/corrupted Z blue-channel normals).
      3. Foliage/VFX Alpha Cutout Waste Audit (warns if >75% pixels are empty
         transparent alpha causing fill-rate/overdraw waste).
      4. Anime FaceSDF Gradient Smoothness Audit (blocks binary 2-value masks
         masquerading as smooth 16-bit SDF maps).

  - Anti-Misuse Contract:
      Every JSON report hard-locks `"final_signoff_allowed": false` and lists
      explicit `"requires_dcc_engine_verification"` tasks (Blender bmesh UV
      stretch/overlap, binary FBX/Alembic rig weights, ortho IoU, Zebra G2,
      UE5 Lumen/Overdraw, Stage 4/6 high-res visual parity) so preflight PASS
      can NEVER replace full-precision L2 verification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as _np  # type: ignore
    from PIL import Image as _PILImage  # type: ignore
    HAS_PIXEL_LIBS = True
except Exception:
    _np = None
    _PILImage = None
    HAS_PIXEL_LIBS = False


PROFILES: Dict[str, Dict[str, Any]] = {
    "P0_Hero_SubD_Char": {
        "max_tex_dim": 4096,
        "ultra_max_tex_dim": 8192,
        "max_vram_mb": 450.0,
        "ultra_max_vram_mb": 900.0,
        "require_pot": "BLOCK",
        "colorspace_sev": "BLOCK",
        "bit16_normal_sev": "BLOCK",
        "bit16_ao_sev": "BLOCK",
        "bit16_sdf_sev": "BLOCK",
        "min_quad_ratio": 0.90,
        "quad_sev": "BLOCK",
        "ngon_sev": "BLOCK",
        "non_manifold_sev": "BLOCK",
        "uv_required_sev": "BLOCK",
        "npr_attr_sev": "EXEMPT",
        "translucent_nanite_sev": "WARN",
        "stuck_frame_sev": "BLOCK",
        "pixel_flat_normal_sev": "BLOCK",
        "pixel_albedo_bounds_sev": "WARN",
        "pixel_alpha_waste_sev": "EXEMPT",
        "pixel_sdf_smooth_sev": "WARN",
        "l2_required": [
            "Blender bmesh UV stretch p95 <= 1.50, island overlap & flipped UV <= 0.1%",
            "Binary FBX/Alembic/USD rig weights, 52 FACS morphs & 0.00 mm cloth alignment",
            "Ortho multi-view Pixel IoU >= 0.90 & Reflection Zebra G2 continuity",
            "Stage 4 Reference Material Parity & Stage 6 Final Hero/2K Map Sign-off (high-res read_file)",
        ],
    },
    "P1_Nanite_Env_Scan": {
        "max_tex_dim": 4096,
        "ultra_max_tex_dim": 8192,
        "max_vram_mb": 300.0,
        "ultra_max_vram_mb": 600.0,
        "require_pot": "BLOCK",
        "colorspace_sev": "BLOCK",
        "bit16_normal_sev": "BLOCK",
        "bit16_ao_sev": "WARN",
        "bit16_sdf_sev": "WARN",
        "min_quad_ratio": 0.0,
        "quad_sev": "EXEMPT",
        "ngon_sev": "WARN",
        "non_manifold_sev": "WARN",
        "uv_required_sev": "BLOCK",
        "npr_attr_sev": "EXEMPT",
        "translucent_nanite_sev": "BLOCK",
        "stuck_frame_sev": "EXEMPT",
        "pixel_flat_normal_sev": "BLOCK",
        "pixel_albedo_bounds_sev": "WARN",
        "pixel_alpha_waste_sev": "EXEMPT",
        "pixel_sdf_smooth_sev": "EXEMPT",
        "l2_required": [
            "Scan cross-polarized delighting parity (zero baked sunlight/cavity blue cast)",
            "Metric grid / scale-bar verification, RVT/SVT & HLOD0-3 streaming audit in UE5",
            "Stage 4 & Stage 6 high-res visual parity & Nanite cluster/material-bin QA",
        ],
    },
    "P2_Foliage_Translucent_VFX": {
        "max_tex_dim": 2048,
        "ultra_max_tex_dim": 4096,
        "max_vram_mb": 128.0,
        "ultra_max_vram_mb": 256.0,
        "require_pot": "BLOCK",
        "colorspace_sev": "BLOCK",
        "bit16_normal_sev": "WARN",
        "bit16_ao_sev": "EXEMPT",
        "bit16_sdf_sev": "WARN",
        "min_quad_ratio": 0.0,
        "quad_sev": "EXEMPT",
        "ngon_sev": "WARN",
        "non_manifold_sev": "WARN",
        "uv_required_sev": "BLOCK",
        "npr_attr_sev": "EXEMPT",
        "translucent_nanite_sev": "WARN",
        "stuck_frame_sev": "BLOCK",
        "pixel_flat_normal_sev": "WARN",
        "pixel_albedo_bounds_sev": "EXEMPT",
        "pixel_alpha_waste_sev": "WARN",
        "pixel_sdf_smooth_sev": "EXEMPT",
        "l2_required": [
            "UE5 Shader Complexity / Quad Overdraw audit (<= 3-4 stacked translucent layers)",
            "Mip-Alpha Preservation distance test & Nanite Foliage WPO Disable Distance QA",
            "TSR/DLSS temporal ghosting & flipbook motion-vector smooth interpolation QA",
        ],
    },
    "P3_Stylized_Anime_NPR": {
        "max_tex_dim": 4096,
        "ultra_max_tex_dim": 4096,
        "max_vram_mb": 256.0,
        "ultra_max_vram_mb": 512.0,
        "require_pot": "BLOCK",
        "colorspace_sev": "BLOCK",
        "bit16_normal_sev": "WARN",
        "bit16_ao_sev": "EXEMPT",
        "bit16_sdf_sev": "BLOCK",
        "min_quad_ratio": 0.80,
        "quad_sev": "WARN",
        "ngon_sev": "WARN",
        "non_manifold_sev": "BLOCK",
        "uv_required_sev": "BLOCK",
        "npr_attr_sev": "WARN",
        "translucent_nanite_sev": "WARN",
        "stuck_frame_sev": "BLOCK",
        "pixel_flat_normal_sev": "WARN",
        "pixel_albedo_bounds_sev": "EXEMPT",
        "pixel_alpha_waste_sev": "EXEMPT",
        "pixel_sdf_smooth_sev": "BLOCK",
        "l2_required": [
            "360-deg light-yaw SDF face shadow transition & zero nose-triangle artifact check",
            "Backface inverted-hull outline continuity across hard seams (UV2/tangent smooth normals)",
            "Eyes-over-hair stencil readability, depth-offset rim & Kajiya-Kay angel-ring visual QA",
        ],
    },
    "P4_Greybox_Draft": {
        "max_tex_dim": 8192,
        "ultra_max_tex_dim": 8192,
        "max_vram_mb": 2048.0,
        "ultra_max_vram_mb": 2048.0,
        "require_pot": "WARN",
        "colorspace_sev": "WARN",
        "bit16_normal_sev": "EXEMPT",
        "bit16_ao_sev": "EXEMPT",
        "bit16_sdf_sev": "EXEMPT",
        "min_quad_ratio": 0.0,
        "quad_sev": "EXEMPT",
        "ngon_sev": "EXEMPT",
        "non_manifold_sev": "WARN",
        "uv_required_sev": "EXEMPT",
        "npr_attr_sev": "EXEMPT",
        "translucent_nanite_sev": "WARN",
        "stuck_frame_sev": "EXEMPT",
        "pixel_flat_normal_sev": "EXEMPT",
        "pixel_albedo_bounds_sev": "EXEMPT",
        "pixel_alpha_waste_sev": "EXEMPT",
        "pixel_sdf_smooth_sev": "EXEMPT",
        "l2_required": [
            "Real-world metric scale, grounding & silhouette readability smoke check (low/medium read_file)",
        ],
    },
}

SRGB_TOKENS = ("basecolor", "albedo", "diffuse", "_bc", "_d", "color", "emissive", "ramp", "lut", "skin")
BIT16_NORMAL_TOKENS = ("normal", "_n", "_nrm", "height", "disp", "displacement", "flow")
BIT16_SDF_TOKENS = ("facesdf", "_sdf")
BIT16_AO_TOKENS = ("_ao", "occlusion", "cavity")
LUT_TOKENS = ("ramp", "lut")
PNG_COLOR_TYPES = {0: "GRAY", 2: "RGB", 3: "INDEXED", 4: "GRAY_ALPHA", 6: "RGBA"}
PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def is_power_of_two(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


def classify_texture_role(stem: str) -> Tuple[str, str]:
    low = stem.lower()
    for tok in BIT16_SDF_TOKENS:
        if tok in low:
            return ("linear", "sdf")
    for tok in BIT16_NORMAL_TOKENS:
        if re.search(rf"(^|[_\-.]){re.escape(tok.lstrip('_'))}($|[_\-.0-9])", low):
            return ("linear", "normal_disp")
    for tok in BIT16_AO_TOKENS:
        if re.search(rf"(^|[_\-.]){re.escape(tok.lstrip('_'))}($|[_\-.0-9])", low):
            return ("linear", "ao")
    for tok in ("_ilm", "lightmap", "_orm", "_arm", "roughness", "metallic", "mask", "motionvector", "opacity", "thickness"):
        if tok.lstrip("_") in low:
            return ("linear", "mask_data")
    for tok in LUT_TOKENS:
        if re.search(rf"(^|[_\-.]){re.escape(tok)}($|[_\-.0-9])", low):
            return ("srgb", "lut")
    for tok in SRGB_TOKENS:
        if re.search(rf"(^|[_\-.]){re.escape(tok.lstrip('_'))}($|[_\-.0-9])", low):
            return ("srgb", "albedo")
    return ("unknown", "generic")


def estimate_vram_mb(width: int, height: int, role: str, bit_depth: int, channels: int) -> float:
    pixels = width * height
    if role == "lut":
        return (pixels * 4.0) / (1024.0 * 1024.0)
    if bit_depth >= 32:
        bytes_per_px = 4.0 * max(1, channels)
    elif role in ("ao", "sdf") and channels == 1:
        bytes_per_px = 0.5  # BC4
    else:
        bytes_per_px = 1.0  # BC5 / BC7
    return (pixels * bytes_per_px * (4.0 / 3.0)) / (1024.0 * 1024.0)


def parse_png(path: Path) -> Dict[str, Any]:
    data = path.read_bytes()
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid PNG signature")
    pos = 8
    width = height = bit_depth = color_type_id = 0
    has_srgb_chunk = False
    gamma_val: Optional[float] = None
    icc_name: Optional[str] = None
    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        cdata = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR" and len(cdata) >= 13:
            width, height, bit_depth, color_type_id = struct.unpack(">IIBB", cdata[:10])
        elif ctype == b"sRGB":
            has_srgb_chunk = True
        elif ctype == b"gAMA" and len(cdata) >= 4:
            gamma_val = struct.unpack(">I", cdata[:4])[0] / 100000.0
        elif ctype == b"iCCP" and b"\x00" in cdata:
            icc_name = cdata.split(b"\x00", 1)[0].decode("latin1", errors="replace")
        elif ctype in (b"IDAT", b"IEND"):
            break
    return {
        "format": "PNG",
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "channels": PNG_CHANNELS.get(color_type_id, 4),
        "color_type": PNG_COLOR_TYPES.get(color_type_id, f"TYPE_{color_type_id}"),
        "has_srgb_tag": has_srgb_chunk or (icc_name is not None and "srgb" in icc_name.lower()),
        "gamma": round(gamma_val, 5) if gamma_val is not None else None,
        "icc_profile": icc_name,
    }


def parse_tga(path: Path) -> Dict[str, Any]:
    data = path.read_bytes()
    if len(data) < 18:
        raise ValueError("Truncated TGA header")
    width, height, bpp = struct.unpack("<HHB", data[12:17])
    channels = max(1, bpp // 8)
    return {
        "format": "TGA",
        "width": width,
        "height": height,
        "bit_depth": 8,
        "channels": channels,
        "color_type": {1: "GRAY", 3: "RGB", 4: "RGBA"}.get(channels, f"BPP_{bpp}"),
        "has_srgb_tag": False,
        "gamma": None,
        "icc_profile": None,
    }


def parse_jpeg(path: Path) -> Dict[str, Any]:
    data = path.read_bytes()
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ValueError("Invalid JPEG signature")
    pos = 2
    n = len(data)
    while pos < n:
        if data[pos] != 0xFF:
            pos += 1
            continue
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = data[pos]
        pos += 1
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if pos + 2 > n:
            break
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if pos + 8 <= n:
                precision, height, width, comps = struct.unpack(">BHHB", data[pos + 2 : pos + 8])
                return {
                    "format": "JPEG",
                    "width": width,
                    "height": height,
                    "bit_depth": precision,
                    "channels": comps,
                    "color_type": {1: "GRAY", 3: "RGB", 4: "CMYK"}.get(comps, f"CH_{comps}"),
                    "has_srgb_tag": False,
                    "gamma": None,
                    "icc_profile": None,
                }
        pos += max(2, seg_len)
    raise ValueError("JPEG SOF marker not found")


def parse_bmp(path: Path) -> Dict[str, Any]:
    data = path.read_bytes()
    if len(data) < 30 or data[:2] != b"BM":
        raise ValueError("Invalid BMP header")
    width, height, _planes, bpp = struct.unpack("<iiHH", data[18:30])
    channels = 4 if bpp == 32 else (3 if bpp == 24 else 1)
    return {
        "format": "BMP",
        "width": abs(width),
        "height": abs(height),
        "bit_depth": max(8, bpp // max(channels, 1)),
        "channels": channels,
        "color_type": {1: "GRAY", 3: "RGB", 4: "RGBA"}.get(channels, f"BPP_{bpp}"),
        "has_srgb_tag": False,
        "gamma": None,
        "icc_profile": None,
    }


def parse_dds(path: Path) -> Dict[str, Any]:
    data = path.read_bytes()
    if len(data) < 128 or data[:4] != b"DDS ":
        raise ValueError("Invalid DDS signature")
    hdr = data[4:128]
    height, width = struct.unpack("<II", hdr[8:16])
    mip_count = struct.unpack("<I", hdr[24:28])[0]
    fourcc = hdr[80:84].decode("ascii", errors="replace").strip("\x00")
    rgb_bits = struct.unpack("<I", hdr[84:88])[0]
    dxgi_fmt: Optional[int] = None
    if fourcc == "DX10" and len(data) >= 148:
        dxgi_fmt = struct.unpack("<I", data[128:132])[0]
    channels = 4 if fourcc in ("DXT3", "DXT5", "DX10") else (2 if fourcc in ("ATI2", "BC5U", "BC5S") else 3)
    bit_depth = 8 if fourcc else max(8, rgb_bits // max(channels, 1))
    return {
        "format": f"DDS({fourcc or 'RAW'})",
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "channels": channels,
        "mip_count": mip_count,
        "dxgi_format": dxgi_fmt,
        "color_type": fourcc or "RAW",
        "has_srgb_tag": False,
        "gamma": None,
        "icc_profile": None,
    }


def load_manifest_summary(root: Path) -> Optional[Dict[str, Any]]:
    if not root.is_dir():
        return None
    candidates = [root / "character_manifest.json"] + sorted(root.glob("*manifest*.json"))
    seen: set[Path] = set()
    for p in candidates:
        if p in seen or not p.is_file():
            continue
        seen.add(p)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and any(
                k in data for k in ("mesh_budget", "quality_tier", "material_slots", "shoes")
            ):
                return {"file": str(p.relative_to(root)), "data": data}
        except Exception:
            continue
    return None


def parse_exr(path: Path) -> Dict[str, Any]:
    data = path.read_bytes()
    if len(data) < 8 or data[:4] != b"\x76\x2f\x31\x01":
        raise ValueError("Invalid OpenEXR magic")
    width = height = 0
    idx = data.find(b"dataWindow\x00box2i\x00")
    if idx != -1:
        off = idx + len(b"dataWindow\x00box2i\x00")
        if off + 20 <= len(data):
            attr_len = struct.unpack("<I", data[off : off + 4])[0]
            if attr_len == 16:
                x0, y0, x1, y1 = struct.unpack("<iiii", data[off + 4 : off + 20])
                width, height = (x1 - x0 + 1), (y1 - y0 + 1)
    return {
        "format": "EXR",
        "width": width,
        "height": height,
        "bit_depth": 16,
        "channels": 4,
        "color_type": "FLOAT_LINEAR",
        "has_srgb_tag": False,
        "gamma": 1.0,
        "icc_profile": None,
    }


def _srgb_to_linear(arr: Any) -> Any:
    return _np.where(arr <= 0.04045, arr / 12.92, _np.power((arr + 0.055) / 1.055, 2.4))


def analyze_texture_pixels_l1(
    path: Path,
    role: str,
    cfg: Dict[str, Any],
    add_issue: Any,
    rel: str,
) -> Optional[Dict[str, Any]]:
    """Optional L1 real pixel-content audit using PIL + NumPy (downsampled max 512px for speed)."""
    if not HAS_PIXEL_LIBS or path.suffix.lower() not in (".png", ".tga"):
        return None
    try:
        with _PILImage.open(path) as im:
            raw_mode = im.mode
            if max(im.size) > 512:
                im = im.resize((min(512, im.width), min(512, im.height)), _PILImage.NEAREST)
            arr = _np.asarray(im)
    except Exception:
        return None

    stats: Dict[str, Any] = {"mode": raw_mode}
    max_val = 65535.0 if arr.dtype in (_np.uint16, _np.int32) and arr.max() > 255 else 255.0
    norm = arr.astype(_np.float32) / max_val

    # 1. BaseColor Anti-Plastic Dielectric Linear Bounds
    if role == "albedo" and norm.ndim == 3 and norm.shape[2] >= 3:
        rgb = norm[:, :, :3]
        lin = _srgb_to_linear(rgb)
        lum = 0.2126 * lin[:, :, 0] + 0.7152 * lin[:, :, 1] + 0.0722 * lin[:, :, 2]
        mask = norm[:, :, 3] > 0.1 if norm.shape[2] >= 4 else _np.ones_like(lum, dtype=bool)
        if mask.any():
            valid = lum[mask]
            crushed_ratio = float((valid < 0.012).mean())
            clipped_ratio = float((valid > 0.90).mean())
            stats.update({
                "linear_lum_p05": round(float(_np.percentile(valid, 5)), 4),
                "linear_lum_p95": round(float(_np.percentile(valid, 95)), 4),
                "crushed_black_ratio": round(crushed_ratio, 4),
                "clipped_white_ratio": round(clipped_ratio, 4),
            })
            if crushed_ratio > 0.25:
                add_issue(
                    cfg["pixel_albedo_bounds_sev"],
                    "PIXEL_ALBEDO_CRUSHED_BLACK",
                    rel,
                    f"{crushed_ratio*100:.1f}% pixels below linear 0.012 (anti-plastic bound violated; kills GI bounce)",
                )
            if clipped_ratio > 0.15:
                add_issue(
                    cfg["pixel_albedo_bounds_sev"],
                    "PIXEL_ALBEDO_CLIPPED_WHITE",
                    rel,
                    f"{clipped_ratio*100:.1f}% pixels above linear 0.90 (dielectric highlight blow-out risk)",
                )

    # 2. Tangent Normal Content Check (Empty Flat Purple / Inverted Z)
    if role == "normal_disp" and "normal" in path.stem.lower() and norm.ndim == 3 and norm.shape[2] >= 3:
        rg_std = float(max(norm[:, :, 0].std(), norm[:, :, 1].std()))
        b_mean = float(norm[:, :, 2].mean())
        stats.update({"rg_std": round(rg_std, 5), "b_mean": round(b_mean, 4)})
        if rg_std < 0.0015:
            add_issue(
                cfg["pixel_flat_normal_sev"],
                "PIXEL_NORMAL_FLAT_EMPTY",
                rel,
                f"Tangent normal map has near-zero R/G variance (std={rg_std:.5f}); likely failed/empty bake",
            )
        if b_mean < 0.55:
            add_issue(
                cfg["pixel_flat_normal_sev"],
                "PIXEL_NORMAL_BAD_Z",
                rel,
                f"Tangent normal blue (Z) mean={b_mean:.3f} < 0.55; suspect inverted Z or world-space normal",
            )

    # 3. Foliage / VFX Alpha Cutout Waste
    if norm.ndim == 3 and norm.shape[2] >= 4:
        empty_alpha = float((norm[:, :, 3] < 0.02).mean())
        stats["empty_alpha_ratio"] = round(empty_alpha, 4)
        if empty_alpha > 0.75:
            add_issue(
                cfg["pixel_alpha_waste_sev"],
                "PIXEL_HIGH_EMPTY_ALPHA",
                rel,
                f"{empty_alpha*100:.1f}% empty transparent pixels (>75%); tighten cutout mesh/card UV bounds",
            )

    # 4. Anime FaceSDF Smooth Gradient Check
    if role == "sdf":
        ch0 = arr[:, :, 0] if arr.ndim == 3 else arr
        uniq = int(_np.unique(ch0).size)
        stats["sdf_unique_levels"] = uniq
        if uniq < 32:
            add_issue(
                cfg["pixel_sdf_smooth_sev"],
                "PIXEL_SDF_NOT_SMOOTH",
                rel,
                f"FaceSDF map has only {uniq} unique intensity levels (<32); will cause harsh cel stair-stepping",
            )

    return stats


def parse_obj(path: Path) -> Dict[str, Any]:
    verts: List[Tuple[float, float, float]] = []
    uv_count = norm_count = tris = quads = ngons = zero_area_faces = nan_verts = 0
    edge_counts: Dict[Tuple[int, int], int] = {}
    faces_with_uv = total_faces = 0

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            tag = parts[0]
            if tag == "v" and len(parts) >= 4:
                try:
                    x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
                except ValueError:
                    nan_verts += 1
                    continue
                if any(math.isnan(c) or math.isinf(c) for c in (x, y, z)):
                    nan_verts += 1
                verts.append((x, y, z))
            elif tag == "vt":
                uv_count += 1
            elif tag == "vn":
                norm_count += 1
            elif tag == "f" and len(parts) >= 4:
                total_faces += 1
                f_verts: List[int] = []
                has_face_uv = True
                for tok in parts[1:]:
                    comps = tok.split("/")
                    vi = int(comps[0])
                    vi = vi - 1 if vi > 0 else len(verts) + vi
                    f_verts.append(vi)
                    if len(comps) < 2 or comps[1] == "":
                        has_face_uv = False
                if has_face_uv:
                    faces_with_uv += 1
                nv = len(f_verts)
                if nv == 3:
                    tris += 1
                elif nv == 4:
                    quads += 1
                else:
                    ngons += 1
                for i in range(nv):
                    a, b = f_verts[i], f_verts[(i + 1) % nv]
                    key = (a, b) if a < b else (b, a)
                    edge_counts[key] = edge_counts.get(key, 0) + 1
                if all(0 <= idx < len(verts) for idx in f_verts[:3]):
                    p0, p1, p2 = verts[f_verts[0]], verts[f_verts[1]], verts[f_verts[2]]
                    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
                    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
                    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                    if 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz) < 1e-12:
                        zero_area_faces += 1

    non_manifold_gt2 = sum(1 for c in edge_counts.values() if c > 2)
    bbox = [0.0, 0.0, 0.0]
    valid_verts = [v for v in verts if not any(math.isnan(c) or math.isinf(c) for c in v)]
    if valid_verts:
        xs, ys, zs = [v[0] for v in valid_verts], [v[1] for v in valid_verts], [v[2] for v in valid_verts]
        bbox = [round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4), round(max(zs) - min(zs), 4)]

    return {
        "format": "OBJ",
        "verts": len(verts),
        "faces": total_faces,
        "tris": tris,
        "quads": quads,
        "ngons": ngons,
        "quad_ratio": round(quads / total_faces, 4) if total_faces > 0 else 0.0,
        "non_manifold_gt2": non_manifold_gt2,
        "zero_area_faces": zero_area_faces,
        "nan_verts": nan_verts,
        "has_uv": uv_count > 0 and (faces_with_uv == total_faces if total_faces else False),
        "has_normals": norm_count > 0,
        "bbox_units": bbox,
        "translucent_materials": 0,
    }


def parse_gltf_or_glb(path: Path) -> Dict[str, Any]:
    if path.suffix.lower() == ".glb":
        raw = path.read_bytes()
        if len(raw) < 20 or raw[:4] != b"glTF":
            raise ValueError("Invalid GLB magic header")
        version, _ = struct.unpack("<II", raw[4:12])
        if version != 2:
            raise ValueError(f"Unsupported glTF version: {version}")
        chunk_len, chunk_type = struct.unpack("<II", raw[12:20])
        if chunk_type != 0x4E4F534A:
            raise ValueError("First GLB chunk is not JSON")
        doc = json.loads(raw[20 : 20 + chunk_len].decode("utf-8"))
    else:
        doc = json.loads(path.read_text(encoding="utf-8"))

    accessors = doc.get("accessors", [])
    meshes = doc.get("meshes", [])
    materials = doc.get("materials", [])
    total_verts = total_tris = nan_bounds = prim_count = 0
    has_uv0 = has_normals = True
    has_uv1 = has_color0 = False
    min_pt, max_pt = [float("inf")] * 3, [float("-inf")] * 3

    for mesh in meshes:
        for prim in mesh.get("primitives", []):
            prim_count += 1
            attrs = prim.get("attributes", {})
            if "TEXCOORD_0" not in attrs:
                has_uv0 = False
            if "TEXCOORD_1" in attrs:
                has_uv1 = True
            if "COLOR_0" in attrs:
                has_color0 = True
            if "NORMAL" not in attrs:
                has_normals = False
            pos_idx = attrs.get("POSITION")
            if pos_idx is not None and pos_idx < len(accessors):
                acc = accessors[pos_idx]
                total_verts += int(acc.get("count", 0))
                amin, amax = acc.get("min"), acc.get("max")
                if amin and amax and len(amin) == 3 and len(amax) == 3:
                    for i in range(3):
                        if any(math.isnan(v) or math.isinf(v) for v in (amin[i], amax[i])):
                            nan_bounds += 1
                        else:
                            min_pt[i] = min(min_pt[i], float(amin[i]))
                            max_pt[i] = max(max_pt[i], float(amax[i]))
            idx_acc = prim.get("indices")
            if idx_acc is not None and idx_acc < len(accessors):
                total_tris += int(accessors[idx_acc].get("count", 0)) // 3
            elif pos_idx is not None and pos_idx < len(accessors):
                total_tris += int(accessors[pos_idx].get("count", 0)) // 3

    translucent_mats = sum(1 for m in materials if m.get("alphaMode") == "BLEND")
    bbox = [round(max_pt[i] - min_pt[i], 4) for i in range(3)] if all(math.isfinite(x) for x in min_pt + max_pt) else [0.0, 0.0, 0.0]

    return {
        "format": path.suffix.upper().lstrip("."),
        "verts": total_verts,
        "faces": total_tris,
        "tris": total_tris,
        "quads": 0,
        "ngons": 0,
        "quad_ratio": None,
        "non_manifold_gt2": 0,
        "zero_area_faces": 0,
        "nan_verts": nan_bounds,
        "has_uv": has_uv0 if prim_count > 0 else False,
        "has_uv1": has_uv1,
        "has_color0": has_color0,
        "has_normals": has_normals if prim_count > 0 else False,
        "bbox_units": bbox,
        "translucent_materials": translucent_mats,
    }


def parse_usda(path: Path) -> Dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    mpu_match = re.search(r"metersPerUnit\s*=\s*([0-9.eE+-]+)", text)
    up_match = re.search(r'upAxis\s*=\s*"([XYZ])"', text)
    tris = quads = ngons = 0
    for m in re.finditer(r"int\[\]\s+faceVertexCounts\s*=\s*\[([^\]]*)\]", text, re.S):
        for tok in re.findall(r"\d+", m.group(1)):
            c = int(tok)
            if c == 3:
                tris += 1
            elif c == 4:
                quads += 1
            elif c > 4:
                ngons += 1

    total_faces = tris + quads + ngons
    has_mesh = bool(re.search(r"\bdef\s+Mesh\b", text))
    has_curves = bool(re.search(r"\bdef\s+BasisCurves\b", text))
    has_uv = bool(re.search(r"primvars:(st|UVMap)", text))
    has_mtlx = ("MaterialX" in text) or ("open_pbr_surface" in text) or ("ND_open_pbr" in text)
    groom_attrs = [ga for ga in ("groom_width", "groom_root_uv", "groom_group_id", "groom_guides") if ga in text]

    return {
        "format": "USDA",
        "meters_per_unit": float(mpu_match.group(1)) if mpu_match else None,
        "up_axis": up_match.group(1) if up_match else None,
        "has_mesh": has_mesh,
        "has_basis_curves": has_curves,
        "groom_attrs_present": groom_attrs,
        "has_materialx_openpbr": has_mtlx,
        "faces": total_faces,
        "tris": tris,
        "quads": quads,
        "ngons": ngons,
        "quad_ratio": round(quads / total_faces, 4) if total_faces > 0 else None,
        "non_manifold_gt2": 0,
        "zero_area_faces": 0,
        "nan_verts": len(re.findall(r"\b(nan|inf|-inf)\b", text, re.I)),
        "has_uv": has_uv or (has_curves and "groom_root_uv" in groom_attrs),
        "translucent_materials": 0,
    }


def check_motion_sequence(frames_dir: Path) -> Dict[str, Any]:
    exts = {".png", ".jpg", ".jpeg", ".tga", ".bmp", ".exr"}
    files = sorted([p for p in frames_dir.iterdir() if p.is_file() and p.suffix.lower() in exts])
    hashes = [(f.name, hashlib.sha256(f.read_bytes()).hexdigest()) for f in files]
    stuck_pairs = [[hashes[i - 1][0], hashes[i][0]] for i in range(1, len(hashes)) if hashes[i][1] == hashes[i - 1][1]]
    return {"frames": len(hashes), "unique_hashes": len({h for _, h in hashes}), "stuck_pairs": stuck_pairs}


def audit_target(
    target: Path,
    profile_name: str,
    ultra: bool = False,
    frames_dir: Optional[Path] = None,
    enable_pixel_upgrade: bool = True,
) -> Dict[str, Any]:
    cfg = PROFILES[profile_name]
    use_l1 = bool(enable_pixel_upgrade and HAS_PIXEL_LIBS)
    issues: List[Dict[str, str]] = []
    textures: List[Dict[str, Any]] = []
    meshes: List[Dict[str, Any]] = []
    unparsed_binary_dcc: List[str] = []
    total_vram = 0.0

    def add_issue(sev: str, code: str, fname: str, msg: str) -> None:
        if sev == "EXEMPT":
            return
        issues.append({"severity": sev, "code": code, "file": fname, "message": msg})

    files: List[Path] = [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.is_file())
    max_dim = cfg["ultra_max_tex_dim"] if ultra else cfg["max_tex_dim"]
    max_vram = cfg["ultra_max_vram_mb"] if ultra else cfg["max_vram_mb"]

    for p in files:
        ext = p.suffix.lower()
        rel = str(p.relative_to(target)) if target.is_dir() else p.name

        if ext in (".fbx", ".blend", ".abc", ".usdc", ".uasset"):
            unparsed_binary_dcc.append(rel)
            continue

        if ext in (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".dds", ".exr"):
            try:
                if ext == ".png":
                    info = parse_png(p)
                elif ext in (".jpg", ".jpeg"):
                    info = parse_jpeg(p)
                elif ext == ".tga":
                    info = parse_tga(p)
                elif ext == ".bmp":
                    info = parse_bmp(p)
                elif ext == ".dds":
                    info = parse_dds(p)
                else:
                    info = parse_exr(p)
            except Exception as exc:
                add_issue("BLOCK", "TEX_PARSE_ERROR", rel, f"Failed to parse texture header: {exc}")
                continue
            exp_space, role = classify_texture_role(p.stem)
            w, h, bpp = info["width"], info["height"], info["bit_depth"]
            pot = is_power_of_two(w) and is_power_of_two(h)
            vram = round(estimate_vram_mb(w, h, role, bpp, info["channels"]), 3)
            total_vram += vram
            entry: Dict[str, Any] = {**info, "file": rel, "role": role, "expected_space": exp_space, "is_pot": pot, "est_vram_mb": vram}

            if not pot and role != "lut":
                add_issue(cfg["require_pot"], "TEX_NON_POT", rel, f"Non-power-of-two texture {w}x{h}")
            if max(w, h) > max_dim:
                add_issue("BLOCK" if profile_name != "P4_Greybox_Draft" else "WARN", "TEX_DIM_EXCEEDED", rel, f"{w}x{h} exceeds {profile_name} cap ({max_dim}px)")
            if exp_space == "linear" and info.get("has_srgb_tag"):
                add_issue(cfg["colorspace_sev"], "TEX_LINEAR_HAS_SRGB_TAG", rel, f"Linear data map ({role}) carries sRGB ICC/sRGB chunk")
            if role == "normal_disp" and bpp < 16 and ext not in (".exr", ".dds"):
                add_issue(cfg["bit16_normal_sev"], "TEX_NORMAL_8BIT", rel, f"{role} map is {bpp}-bit; require 16-bit PNG or EXR")
            if role == "sdf" and bpp < 16 and ext not in (".exr", ".dds"):
                add_issue(cfg["bit16_sdf_sev"], "TEX_SDF_8BIT", rel, f"Face SDF map is {bpp}-bit; require 16-bit linear")
            if role == "ao" and bpp < 16 and ext not in (".exr", ".dds"):
                add_issue(cfg["bit16_ao_sev"], "TEX_AO_8BIT", rel, f"Hero AO map is {bpp}-bit; recommend 16-bit linear")

            if use_l1:
                px_stats = analyze_texture_pixels_l1(p, role, cfg, add_issue, rel)
                if px_stats is not None:
                    entry["l1_pixel_stats"] = px_stats
            textures.append(entry)

        elif ext in (".obj", ".glb", ".gltf", ".usda"):
            try:
                minfo = parse_obj(p) if ext == ".obj" else (parse_usda(p) if ext == ".usda" else parse_gltf_or_glb(p))
            except Exception as exc:
                add_issue("BLOCK", "MESH_PARSE_ERROR", rel, f"Failed to parse 3D file: {exc}")
                continue
            minfo["file"] = rel
            meshes.append(minfo)

            if minfo.get("nan_verts", 0) > 0:
                add_issue("BLOCK", "MESH_NAN_INF", rel, f"Detected {minfo['nan_verts']} NaN/Inf vertex/bound values")
            if minfo.get("zero_area_faces", 0) > 0:
                add_issue("BLOCK" if profile_name != "P4_Greybox_Draft" else "WARN", "MESH_ZERO_AREA", rel, f"Detected {minfo['zero_area_faces']} zero-area faces")
            if minfo.get("non_manifold_gt2", 0) > 0:
                add_issue(cfg["non_manifold_sev"], "MESH_NON_MANIFOLD", rel, f"Detected {minfo['non_manifold_gt2']} >2-face non-manifold edges")
            if minfo.get("ngons", 0) > 0:
                add_issue(cfg["ngon_sev"], "MESH_NGONS", rel, f"Detected {minfo['ngons']} N-gons (>4 verts)")
            qr = minfo.get("quad_ratio")
            if qr is not None and minfo.get("faces", 0) > 0 and qr < cfg["min_quad_ratio"]:
                add_issue(cfg["quad_sev"], "MESH_LOW_QUAD_RATIO", rel, f"Quad ratio {qr:.3f} < {profile_name} threshold {cfg['min_quad_ratio']:.2f}")
            if not minfo.get("has_uv", False) and (minfo.get("faces", 0) > 0 or minfo.get("has_mesh", False)):
                add_issue(cfg["uv_required_sev"], "MESH_MISSING_UV", rel, "Missing UV0 coordinates on geometry")
            if minfo.get("translucent_materials", 0) > 0:
                add_issue(cfg["translucent_nanite_sev"], "MAT_TRANSLUCENT_NANITE_GUARD", rel, f"{minfo['translucent_materials']} BLEND translucent slot(s) -> MUST disable Nanite in UE5")
            if profile_name == "P3_Stylized_Anime_NPR" and ext in (".glb", ".gltf"):
                if not minfo.get("has_color0"):
                    add_issue(cfg["npr_attr_sev"], "NPR_MISSING_VERTEX_COLOR", rel, "Anime NPR mesh lacks COLOR_0 (outline width/Z-offset/AO)")
                if not minfo.get("has_uv1"):
                    add_issue(cfg["npr_attr_sev"], "NPR_MISSING_SMOOTH_UV1", rel, "Anime NPR mesh lacks TEXCOORD_1 (smooth averaged normal outline)")
            if ext == ".usda":
                mpu = minfo.get("meters_per_unit")
                if mpu is None:
                    add_issue("WARN", "USD_NO_METERS_PER_UNIT", rel, "USDA stage omits explicit metersPerUnit metadata")
                elif abs(mpu - 1.0) > 1e-4 and abs(mpu - 0.01) > 1e-4:
                    add_issue("BLOCK", "USD_BAD_UNIT_SCALE", rel, f"Unexpected metersPerUnit={mpu} (expected 1.0 m or 0.01 cm)")
                if minfo.get("has_basis_curves"):
                    missing_g = [a for a in ("groom_width", "groom_root_uv", "groom_group_id") if a not in minfo.get("groom_attrs_present", [])]
                    if missing_g:
                        add_issue("BLOCK", "GROOM_MISSING_ATTRS", rel, f"USD BasisCurves Groom missing required attributes: {missing_g}")

    # Optional character_manifest.json tri-budget & UV-metric audit (fused from W1)
    manifest_info = load_manifest_summary(target) if target.is_dir() else None
    manifest_mesh_budget: Optional[Dict[str, Any]] = None
    manifest_uv_summary: List[Dict[str, Any]] = []
    if manifest_info:
        mdata = manifest_info["data"]
        mfile = manifest_info["file"]
        mb = mdata.get("mesh_budget")
        if isinstance(mb, dict):
            manifest_mesh_budget = mb
            max_body_tris = 500000 if ultra else 75000
            max_hair_tris = 250000 if ultra else 50000
            b_tris = mb.get("body_tris")
            h_tris = mb.get("hair_tris")
            if isinstance(b_tris, (int, float)) and b_tris > max_body_tris and profile_name == "P0_Hero_SubD_Char":
                add_issue("BLOCK", "MANIFEST_BODY_TRIS_EXCEEDED", mfile, f"Manifest body_tris ({b_tris}) > cap ({max_body_tris})")
            if isinstance(h_tris, (int, float)) and h_tris > max_hair_tris and profile_name == "P0_Hero_SubD_Char":
                add_issue("BLOCK", "MANIFEST_HAIR_TRIS_EXCEEDED", mfile, f"Manifest hair_tris ({h_tris}) > cap ({max_hair_tris})")
        for shoe in mdata.get("shoes", []) or []:
            uvm = shoe.get("uv_metrics") if isinstance(shoe, dict) else None
            if isinstance(uvm, dict):
                sid = str(shoe.get("id", "shoe"))
                manifest_uv_summary.append({"asset": sid, **uvm})
                if float(uvm.get("zero_area_uv_pct", 0.0)) > 0.0:
                    add_issue("BLOCK", "MANIFEST_UV_ZERO_AREA", mfile, f"{sid} zero_area_uv_pct={uvm['zero_area_uv_pct']} > 0.0%")
                if float(uvm.get("flipped_uv_pct", 0.0)) > 0.1:
                    add_issue("BLOCK", "MANIFEST_UV_FLIPPED", mfile, f"{sid} flipped_uv_pct={uvm['flipped_uv_pct']} > 0.1%")
                if float(uvm.get("stretch_p95", 1.0)) > 1.50:
                    add_issue("WARN", "MANIFEST_UV_STRETCH", mfile, f"{sid} stretch_p95={uvm['stretch_p95']} > 1.50")

    total_vram = round(total_vram, 3)
    if total_vram > max_vram:
        add_issue("BLOCK" if profile_name != "P4_Greybox_Draft" else "WARN", "VRAM_BUDGET_EXCEEDED", str(target.name), f"Estimated VRAM {total_vram:.2f} MB > {profile_name} cap {max_vram:.1f} MB")

    motion_report = None
    if frames_dir is not None:
        motion_report = check_motion_sequence(frames_dir)
        if motion_report["frames"] < 2:
            add_issue("WARN", "MOTION_TOO_FEW_FRAMES", str(frames_dir.name), f"Only {motion_report['frames']} frame(s) found")
        elif motion_report["stuck_pairs"]:
            add_issue(cfg["stuck_frame_sev"], "MOTION_STUCK_FRAME", str(frames_dir.name), f"Identical SHA-256 consecutive frames: {motion_report['stuck_pairs']}")

    l2_items = list(cfg["l2_required"])
    if not use_l1:
        l2_items.insert(0, "L1 pixel content audit skipped (stdlib L0 mode): verify BaseColor bounds, non-empty Normal pixels & SDF smoothness in DCC/PIL")
    if unparsed_binary_dcc:
        l2_items.insert(0, f"Unparsed binary DCC files require native Blender/UE5 audit: {unparsed_binary_dcc[:5]}")

    block_cnt = sum(1 for i in issues if i["severity"] == "BLOCK")
    warn_cnt = sum(1 for i in issues if i["severity"] == "WARN")
    status = "FAIL" if block_cnt > 0 else ("WARN" if warn_cnt > 0 else "PASS")

    return {
        "schema_version": "2.2",
        "gate_tier": "L1_PIXEL_ENHANCED_PREFLIGHT" if use_l1 else "L0_STATIC_PREFLIGHT_ONLY",
        "pixel_audit_backend": "PIL+numpy" if use_l1 else "none (stdlib L0 only)",
        "final_signoff_allowed": False,
        "profile": profile_name,
        "ultra": ultra,
        "status": status,
        "requires_dcc_engine_verification": l2_items,
        "summary": {
            "block_failures": block_cnt,
            "warnings": warn_cnt,
            "files_scanned": len(files),
            "meshes_audited": len(meshes),
            "textures_audited": len(textures),
            "unparsed_binary_dcc_files": len(unparsed_binary_dcc),
            "estimated_vram_mb": total_vram,
            "manifest_mesh_budget": manifest_mesh_budget,
        },
        "manifest_uv_summary": manifest_uv_summary,
        "meshes": meshes,
        "textures": textures,
        "motion_sequence": motion_report,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Built-in Dual-Tier Self-Test Harness (Pure Stdlib Fixtures + Optional L1)
# ---------------------------------------------------------------------------

def _make_png(
    path: Path,
    width: int,
    height: int,
    bit_depth: int,
    color_type: int,
    include_srgb: bool,
    pixel_seed: int = 0,
    pattern: str = "gradient",
) -> None:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, 0)
    ch = PNG_CHANNELS[color_type]
    rows = []
    for r in range(height):
        row = bytearray([0])  # filter type 0
        for c in range(width):
            if pattern == "flat_purple_normal":
                vals = [128, 128, 255, 255] if bit_depth == 8 else [32768, 32768, 65535, 65535]
            elif pattern == "valid_normal":
                rx = int(128 + 30 * math.sin((c + r) * 0.4))
                gy = int(128 + 30 * math.cos((c - r) * 0.4))
                vals = [rx, gy, 245, 255] if bit_depth == 8 else [rx * 257, gy * 257, 63000, 65535]
            elif pattern == "crushed_black":
                vals = [5, 5, 5, 255]
            elif pattern == "mid_albedo":
                v = 110 + ((c + r + pixel_seed) % 40)
                vals = [v, v, v, 255]
            elif pattern == "binary_sdf":
                v = 0 if c < width // 2 else (255 if bit_depth == 8 else 65535)
                vals = [v, v, v, 65535]
            elif pattern == "smooth_sdf":
                v = int((c / max(1, width - 1)) * (255 if bit_depth == 8 else 65535))
                vals = [v, v, v, 65535]
            else:
                v = (pixel_seed + r * 3 + c) & 0xFF
                vals = [v, v, v, 255] if bit_depth == 8 else [v * 257, v * 257, v * 257, 65535]
            for k in range(ch):
                if bit_depth == 16:
                    row.extend(struct.pack(">H", max(0, min(65535, vals[k]))))
                else:
                    row.append(max(0, min(255, vals[k])))
        rows.append(bytes(row))
    parts = [b"\x89PNG\r\n\x1a\n", chunk(b"IHDR", ihdr)]
    if include_srgb:
        parts.append(chunk(b"sRGB", b"\x00"))
    parts.append(chunk(b"IDAT", zlib.compress(b"".join(rows), level=1)))
    parts.append(chunk(b"IEND", b""))
    path.write_bytes(b"".join(parts))


def _make_glb(path: Path, alpha_mode: str = "OPAQUE", with_npr_attrs: bool = False) -> None:
    attrs = {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}
    if with_npr_attrs:
        attrs["TEXCOORD_1"] = 2
        attrs["COLOR_0"] = 1
    gltf = {
        "asset": {"version": "2.0"},
        "meshes": [{"primitives": [{"attributes": attrs, "material": 0}]}],
        "materials": [{"name": "M_Test", "alphaMode": alpha_mode}],
        "accessors": [
            {"componentType": 5126, "count": 3, "type": "VEC3", "min": [0.0, 0.0, 0.0], "max": [0.5, 0.5, 1.7]},
            {"componentType": 5126, "count": 3, "type": "VEC3"},
            {"componentType": 5126, "count": 3, "type": "VEC2"},
        ],
    }
    jbytes = json.dumps(gltf).encode("utf-8")
    jbytes += b" " * ((4 - (len(jbytes) % 4)) % 4)
    header = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(jbytes))
    jchunk = struct.pack("<II", len(jbytes), 0x4E4F534A) + jbytes
    path.write_bytes(header + jchunk)


def run_self_test(force_l0: bool = False) -> int:
    results = []
    use_l1 = (not force_l0) and HAS_PIXEL_LIBS
    with tempfile.TemporaryDirectory(prefix="preflight_selftest_") as tmp:
        root = Path(tmp)

        # Case 1: Clean P0 Hero (valid mid albedo + valid 16-bit normal + quad OBJ + clean USDA Groom + live motion)
        c1 = root / "case1_clean_hero"
        c1.mkdir()
        _make_png(c1 / "T_Hero_BaseColor.png", 64, 64, 8, 2, include_srgb=True, pattern="mid_albedo")
        _make_png(c1 / "T_Hero_Normal.png", 64, 64, 16, 2, include_srgb=False, pattern="valid_normal")
        (c1 / "hero_quad.obj").write_text(
            "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nvn 0 0 1\nf 1/1/1 2/2/1 3/3/1 4/4/1\n",
            encoding="utf-8",
        )
        (c1 / "hero_groom.usda").write_text(
            '#usda 1.0\n(\n    metersPerUnit = 1.0\n    upAxis = "Z"\n)\ndef BasisCurves "HairGroom" {\n'
            '    float[] primvars:groom_width = [0.00007]\n    float2[] primvars:groom_root_uv = [(0.5, 0.5)]\n'
            '    int[] primvars:groom_group_id = [0]\n}\n',
            encoding="utf-8",
        )
        f1 = root / "frames_live"
        f1.mkdir()
        for i in range(4):
            _make_png(f1 / f"frame_{i:02d}.png", 16, 16, 8, 2, include_srgb=True, pixel_seed=i * 33)

        r1 = audit_target(c1, "P0_Hero_SubD_Char", frames_dir=f1, enable_pixel_upgrade=use_l1)
        assert r1["status"] == "PASS" and r1["final_signoff_allowed"] is False and len(r1["requires_dcc_engine_verification"]) >= 3, f"Case 1 failed: {r1}"
        results.append({"case": "clean_hero_p0", "tier": r1["gate_tier"], "expected": "PASS", "actual": r1["status"]})

        # Case 2: Defective P0 (8-bit sRGB Normal + Non-POT + N-gon OBJ + Stuck Frames)
        c2 = root / "case2_bad_hero"
        c2.mkdir()
        _make_png(c2 / "T_Bad_Normal.png", 50, 50, 8, 2, include_srgb=True, pattern="valid_normal")
        (c2 / "bad_ngon.obj").write_text("v 0 0 0\nv 1 0 0\nv 1.5 0.5 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4 5\n", encoding="utf-8")
        f2 = root / "frames_stuck"
        f2.mkdir()
        _make_png(f2 / "frame_00.png", 16, 16, 8, 2, include_srgb=True, pixel_seed=7)
        _make_png(f2 / "frame_01.png", 16, 16, 8, 2, include_srgb=True, pixel_seed=7)
        r2 = audit_target(c2, "P0_Hero_SubD_Char", frames_dir=f2, enable_pixel_upgrade=use_l1)
        codes2 = {i["code"] for i in r2["issues"] if i["severity"] == "BLOCK"}
        assert r2["status"] == "FAIL" and {"TEX_NON_POT", "TEX_LINEAR_HAS_SRGB_TAG", "TEX_NORMAL_8BIT", "MESH_NGONS", "MESH_MISSING_UV", "MOTION_STUCK_FRAME"}.issubset(codes2), f"Case 2 failed: {codes2}"
        results.append({"case": "defective_hero_p0", "expected": "FAIL", "actual": r2["status"], "caught": sorted(codes2)})

        # Case 3: P1 Nanite Translucent Guard + Triangulated Mesh Exempt
        c3 = root / "case3_nanite_scan"
        c3.mkdir()
        _make_glb(c3 / "glass_prop.glb", alpha_mode="BLEND")
        (c3 / "tri_rock.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 0 1\nf 1/1 2/2 3/3\n", encoding="utf-8")
        r3 = audit_target(c3, "P1_Nanite_Env_Scan", enable_pixel_upgrade=use_l1)
        codes3 = {i["code"] for i in r3["issues"] if i["severity"] == "BLOCK"}
        assert r3["status"] == "FAIL" and "MAT_TRANSLUCENT_NANITE_GUARD" in codes3 and "MESH_LOW_QUAD_RATIO" not in codes3, f"Case 3 failed: {r3}"
        results.append({"case": "nanite_translucent_guard_p1", "expected": "FAIL", "actual": r3["status"]})

        # Case 4: P3 Anime NPR 8-bit SDF FAIL -> Smooth 16-bit SDF + NPR GLB PASS
        c4_bad = root / "case4_npr_bad"
        c4_bad.mkdir()
        _make_png(c4_bad / "T_Char_FaceSDF.png", 64, 64, 8, 0, include_srgb=False, pattern="smooth_sdf")
        r4_bad = audit_target(c4_bad, "P3_Stylized_Anime_NPR", enable_pixel_upgrade=use_l1)
        assert r4_bad["status"] == "FAIL" and any(i["code"] == "TEX_SDF_8BIT" for i in r4_bad["issues"]), f"Case 4a failed: {r4_bad}"

        c4_ok = root / "case4_npr_ok"
        c4_ok.mkdir()
        _make_png(c4_ok / "T_Char_FaceSDF.png", 64, 64, 16, 0, include_srgb=False, pattern="smooth_sdf")
        _make_png(c4_ok / "T_Char_Ramp.png", 256, 16, 8, 2, include_srgb=True, pattern="mid_albedo")
        _make_glb(c4_ok / "anime_char.glb", alpha_mode="OPAQUE", with_npr_attrs=True)
        r4_ok = audit_target(c4_ok, "P3_Stylized_Anime_NPR", enable_pixel_upgrade=use_l1)
        assert r4_ok["status"] == "PASS", f"Case 4b failed: {r4_ok}"
        results.append({"case": "anime_npr_sdf_p3", "expected": "FAIL->PASS", "actual": f"{r4_bad['status']}->{r4_ok['status']}"})

        # Case 5: Defective USDA Groom missing required attributes -> BLOCK
        c5 = root / "case5_bad_groom"
        c5.mkdir()
        (c5 / "bad_groom.usda").write_text('#usda 1.0\n(\n    metersPerUnit = 1.0\n)\ndef BasisCurves "Hair" {}\n', encoding="utf-8")
        r5 = audit_target(c5, "P0_Hero_SubD_Char", enable_pixel_upgrade=use_l1)
        assert r5["status"] == "FAIL" and any(i["code"] == "GROOM_MISSING_ATTRS" for i in r5["issues"]), f"Case 5 failed: {r5}"
        results.append({"case": "groom_missing_attrs_usd", "expected": "FAIL", "actual": r5["status"]})

        # Case 6 (L1 Pixel-Enhanced Regression when PIL+numpy installed): catches empty flat normal, crushed black albedo & binary 16-bit SDF!
        if use_l1:
            c6 = root / "case6_l1_pixels"
            c6.mkdir()
            _make_png(c6 / "T_Empty_Normal.png", 64, 64, 16, 2, include_srgb=False, pattern="flat_purple_normal")
            _make_png(c6 / "T_Crushed_BaseColor.png", 64, 64, 8, 2, include_srgb=True, pattern="crushed_black")
            r6 = audit_target(c6, "P0_Hero_SubD_Char", enable_pixel_upgrade=True)
            codes6 = {i["code"] for i in r6["issues"]}
            assert r6["status"] == "FAIL" and {"PIXEL_NORMAL_FLAT_EMPTY", "PIXEL_ALBEDO_CRUSHED_BLACK"}.issubset(codes6), f"Case 6a failed: {codes6}"

            c6b = root / "case6b_l1_binary_sdf"
            c6b.mkdir()
            _make_png(c6b / "T_Bad_FaceSDF.png", 64, 64, 16, 0, include_srgb=False, pattern="binary_sdf")
            r6b = audit_target(c6b, "P3_Stylized_Anime_NPR", enable_pixel_upgrade=True)
            assert r6b["status"] == "FAIL" and any(i["code"] == "PIXEL_SDF_NOT_SMOOTH" for i in r6b["issues"]), f"Case 6b failed: {r6b}"
            results.append({"case": "l1_pixel_audits_flat_normal_crushed_albedo_binary_sdf", "expected": "FAIL", "actual": "FAIL", "caught": sorted(codes6 | {"PIXEL_SDF_NOT_SMOOTH"})})

        # Case 7: Manifest tri-budget + DDS(DX10) header audit
        c7 = root / "case7_manifest_dds"
        c7.mkdir()
        dds_hdr = bytearray(128)
        dds_hdr[0:4] = b"DDS "
        struct.pack_into("<I", dds_hdr, 4, 124)
        struct.pack_into("<II", dds_hdr, 12, 1024, 1024)
        struct.pack_into("<I", dds_hdr, 28, 11)
        dds_hdr[84:88] = b"DX10"
        dds_dx10 = struct.pack("<IIIII", 98, 3, 0, 1, 0)
        (c7 / "T_Body_BaseColor.dds").write_bytes(bytes(dds_hdr) + dds_dx10)
        (c7 / "character_manifest.json").write_text(
            json.dumps({"quality_tier": "r6_spec", "mesh_budget": {"body_tris": 120000, "hair_tris": 30000}}),
            encoding="utf-8",
        )
        r7 = audit_target(c7, "P0_Hero_SubD_Char", ultra=False, enable_pixel_upgrade=use_l1)
        assert r7["status"] == "FAIL" and any(i["code"] == "MANIFEST_BODY_TRIS_EXCEEDED" for i in r7["issues"]), f"Case 7a failed: {r7}"
        r7u = audit_target(c7, "P0_Hero_SubD_Char", ultra=True, enable_pixel_upgrade=use_l1)
        assert r7u["status"] == "PASS" and r7u["summary"]["manifest_mesh_budget"]["body_tris"] == 120000, f"Case 7b failed: {r7u}"
        results.append({"case": "manifest_budget_and_dds_dx10", "expected": "FAIL(r6)->PASS(ultra)", "actual": f"{r7['status']}->{r7u['status']}"})

    print(json.dumps({
        "self_test": "PASS",
        "mode": "L1_PIXEL_ENHANCED" if use_l1 else "L0_STDLIB_ONLY",
        "pil_numpy_detected": HAS_PIXEL_LIBS,
        "cases_passed": len(results),
        "results": results,
    }, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AAA 3D/2D Visual Asset Dual-Tier Offline Preflight Auditor (v2.2, L0 Stdlib + Optional L1 Pixel)")
    parser.add_argument("--profile", choices=sorted(PROFILES.keys()), default=None, help="5-profile archetype gate (default: P0_Hero_SubD_Char or mapped from --tier)")
    parser.add_argument("--tier", choices=["auto", "r6_spec", "ultra", "hero_prop", "env_modular"], default=None, help="Optional legacy budget preset alias (auto-maps profile & --ultra)")
    parser.add_argument("--target", type=str, help="Asset file or directory to audit")
    parser.add_argument("--frames-dir", type=str, default=None, help="Optional directory of motion frames for SHA-256 anti-stuck-frame check")
    parser.add_argument("--ultra", action="store_true", help="Enable Ultra showcase texture/VRAM/tri ceilings")
    parser.add_argument("--no-pixel-upgrade", action="store_true", help="Force pure-stdlib L0 static preflight even if PIL/numpy are installed")
    parser.add_argument("--json-out", type=str, default=None, help="Optional path to save JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in regression test suite")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(force_l0=args.no_pixel_upgrade)

    if not args.target:
        parser.error("--target is required unless --self-test is set")

    target_path = Path(args.target)
    if not target_path.exists():
        print(json.dumps({"error": f"Target not found: {target_path}"}), file=sys.stderr)
        return 2

    frames_path = Path(args.frames_dir) if args.frames_dir else None
    if frames_path is not None and not frames_path.is_dir():
        print(json.dumps({"error": f"Frames directory not found: {frames_path}"}), file=sys.stderr)
        return 2

    ultra = bool(args.ultra)
    profile = args.profile
    if args.tier:
        resolved_tier = args.tier
        if resolved_tier == "auto" and target_path.is_dir():
            mi = load_manifest_summary(target_path)
            if mi and str(mi["data"].get("quality_tier", "")).lower() == "ultra":
                resolved_tier = "ultra"
        if resolved_tier == "ultra":
            ultra = True
        if profile is None:
            profile = "P1_Nanite_Env_Scan" if resolved_tier == "env_modular" else "P0_Hero_SubD_Char"
    if profile is None:
        profile = "P0_Hero_SubD_Char"

    report = audit_target(
        target_path,
        profile,
        ultra=ultra,
        frames_dir=frames_path,
        enable_pixel_upgrade=not args.no_pixel_upgrade,
    )
    out_text = json.dumps(report, indent=2)
    if args.json_out:
        Path(args.json_out).write_text(out_text, encoding="utf-8")
    print(out_text)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
