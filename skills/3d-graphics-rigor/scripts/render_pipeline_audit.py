#!/usr/bin/env python3
"""
Dual-Mode Rendering Pipeline Auditor (Zero-Dependency Python 3 Stdlib)

Modes:
  - offline  : Binary OpenEXR 2.0/3.0 header parser (16f/32f bit depth, lossless vs lossy
               compression on Data/Cryptomatte passes, manifest JSON integrity, ACEScg/Rec709
               chromaticities, Deep flags) + AOV-to-Beauty energy conservation & premultiply audit.
  - realtime : UE5 ProfileGPU text log & WebGPU/Insights JSON GPU frame budget triage
               (60 FPS 16.67 ms baseline or custom --target-fps) + CVar/GPU contract validation
               (VSM/Substrate/TSR/MRG/Reverse-Z/Meshlet/ReSTIR/WGSL).
  - all      : Run both offline and realtime checks (including --self-test full suite).

Exit codes:
  0 = PASS (zero hard failures)
  1 = FAIL (one or more P0/P1 contract violations detected)
  2 = CLI / IO error
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import sys
import tempfile
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Constants & Canonical Thresholds
# ---------------------------------------------------------------------------

EXR_MAGIC = 20000630  # 0x01312f76 little-endian
EXR_FLAG_SINGLE_TILE = 0x0200
EXR_FLAG_LONG_NAMES = 0x0400
EXR_FLAG_NON_IMAGE_DEEP = 0x0800
EXR_FLAG_MULTI_PART = 0x1000

EXR_PIXEL_TYPES = {0: "UINT", 1: "HALF", 2: "FLOAT"}
EXR_COMPRESSIONS = {
    0: "NONE",
    1: "RLE",
    2: "ZIPS",
    3: "ZIP",
    4: "PIZ",
    5: "PXR24",
    6: "B44",
    7: "B44A",
    8: "DWAA",
    9: "DWAB",
}
EXR_LOSSY_COMPRESSIONS = {"PXR24", "B44", "B44A", "DWAA", "DWAB"}

# Regex heuristics identifying Data & Cryptomatte channels requiring 32-bit FLOAT + lossless
CRYPTO_CHANNEL_RE = re.compile(r"(^|\.)crypto(object|material|asset|matte)?\d*\.[rgba]$", re.IGNORECASE)
DATA_CHANNEL_RE = re.compile(
    r"(^|\.)(z|zback|depth|scenedepth|p|pos|position|pref|n|normal|worldnormal|"
    r"motion|velocity|vector|uv|st|id|objectid)(\.[xyzrgbauvw0-9]+)?$",
    re.IGNORECASE,
)

# Known linear color space chromaticities (rx, ry, gx, gy, bx, by, wx, wy)
KNOWN_CHROMATICITIES = {
    "ACEScg_AP1": (0.713, 0.293, 0.165, 0.830, 0.128, 0.044, 0.32168, 0.33767),
    "ACES2065_1_AP0": (0.7347, 0.2653, 0.0000, 1.0000, 0.0001, -0.0770, 0.32168, 0.33767),
    "Linear_Rec709_sRGB": (0.640, 0.330, 0.300, 0.600, 0.150, 0.060, 0.3127, 0.3290),
    "Linear_Rec2020": (0.708, 0.292, 0.170, 0.797, 0.131, 0.046, 0.3127, 0.3290),
}

# 60 FPS (16.667 ms @ 1440p -> 4K) canonical per-bucket hard fail thresholds (ms)
BASE_BUCKET_FAIL_MS_60FPS = {
    "BasePass_VisBuffer_Nanite": 4.5,
    "Shadows_VSM": 3.2,
    "Lumen_GI_RT": 4.5,
    "Lights_MegaLights": 2.5,
    "Translucency_Hair_OIT": 2.5,
    "Post_TSR_Denoise": 3.0,
    "Sync_Idle_Other": 1.3,
}

BUCKET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("Shadows_VSM", re.compile(r"(shadow|vsm|virtualshadow|csm|raytracedshadow|deepshadow)", re.IGNORECASE)),
    ("Lumen_GI_RT", re.compile(r"(lumen|restir|raytrac|rtgi|rtrefl|radiancecache|screenprobe|ssgi|gi)", re.IGNORECASE)),
    ("Lights_MegaLights", re.compile(r"(megalight|lights|clusteredlight|deferredlight|lightgrid|directlight)", re.IGNORECASE)),
    ("Translucency_Hair_OIT", re.compile(r"(translucen|hair|groom|oit|volumetric|fog|cloud|particle|niagara)", re.IGNORECASE)),
    ("Post_TSR_Denoise", re.compile(r"(tsr|taa|dlss|fsr|xess|postprocess|tonemap|bloom|dof|motionblur|denois|svgf|nrd|upscal)", re.IGNORECASE)),
    ("BasePass_VisBuffer_Nanite", re.compile(r"(basepass|nanite|visbuffer|visibility|prepass|depth|zpass|gbuffer|hiz|cull|meshlet|velocity)", re.IGNORECASE)),
]


# ---------------------------------------------------------------------------
# Offline Engine 1: Native Binary OpenEXR 2.0/3.0 Header Parser & Auditor
# ---------------------------------------------------------------------------

def _read_cstring(buf: bytes, offset: int) -> Tuple[str, int]:
    end = buf.find(b"\x00", offset)
    if end == -1:
        raise ValueError(f"Unterminated C-string in EXR header at byte {offset}")
    return buf[offset:end].decode("utf-8", errors="replace"), end + 1


def _parse_chlist(val: bytes) -> List[Dict[str, Any]]:
    channels: List[Dict[str, Any]] = []
    pos = 0
    while pos < len(val):
        if val[pos] == 0:
            pos += 1
            break
        name, pos = _read_cstring(val, pos)
        if pos + 16 > len(val):
            raise ValueError(f"Truncated chlist entry for channel '{name}'")
        pixel_type, p_linear, _, _, _, x_samp, y_samp = struct.unpack_from("<iBBBBii", val, pos)
        pos += 16
        channels.append(
            {
                "name": name,
                "pixel_type": EXR_PIXEL_TYPES.get(pixel_type, f"UNKNOWN({pixel_type})"),
                "p_linear": bool(p_linear),
                "sampling": [x_samp, y_samp],
            }
        )
    return channels


def _identify_chromaticities(vals: Tuple[float, ...]) -> str:
    for label, ref in KNOWN_CHROMATICITIES.items():
        if all(abs(a - b) <= 0.005 for a, b in zip(vals, ref)):
            return label
    return "Custom"


def parse_exr_header(path: str) -> Dict[str, Any]:
    """Parse OpenEXR 2.0/3.0 single-part, multi-part, and deep headers via stdlib struct."""
    with open(path, "rb") as f:
        data = f.read(1024 * 1024)  # 1 MB comfortably holds multi-part EXR headers & manifests

    if len(data) < 8:
        raise ValueError("File too small to be a valid OpenEXR")
    magic, version_field = struct.unpack_from("<II", data, 0)
    if magic != EXR_MAGIC:
        raise ValueError(f"Invalid OpenEXR magic: 0x{magic:08x} (expected 0x{EXR_MAGIC:08x})")

    version = version_field & 0xFF
    is_tiled = bool(version_field & EXR_FLAG_SINGLE_TILE)
    is_deep = bool(version_field & EXR_FLAG_NON_IMAGE_DEEP)
    is_multipart = bool(version_field & EXR_FLAG_MULTI_PART)

    pos = 8
    parts: List[Dict[str, Any]] = []
    while pos < len(data):
        if is_multipart and data[pos] == 0:
            pos += 1
            break
        attrs: Dict[str, Any] = {}
        while pos < len(data):
            if data[pos] == 0:
                pos += 1
                break
            attr_name, pos = _read_cstring(data, pos)
            attr_type, pos = _read_cstring(data, pos)
            if pos + 4 > len(data):
                raise ValueError(f"Truncated attribute size for '{attr_name}'")
            (attr_size,) = struct.unpack_from("<I", data, pos)
            pos += 4
            if pos + attr_size > len(data):
                raise ValueError(f"Truncated attribute value for '{attr_name}'")
            raw_val = data[pos : pos + attr_size]
            pos += attr_size

            if attr_type == "chlist":
                attrs[attr_name] = _parse_chlist(raw_val)
            elif attr_type == "compression" and attr_size == 1:
                attrs[attr_name] = EXR_COMPRESSIONS.get(raw_val[0], f"UNKNOWN({raw_val[0]})")
            elif attr_type == "box2i" and attr_size == 16:
                attrs[attr_name] = list(struct.unpack("<4i", raw_val))
            elif attr_type == "string":
                attrs[attr_name] = raw_val.decode("utf-8", errors="replace")
            elif attr_type == "chromaticities" and attr_size == 32:
                chroma = struct.unpack("<8f", raw_val)
                attrs[attr_name] = {
                    "values": [round(v, 5) for v in chroma],
                    "matched_space": _identify_chromaticities(chroma),
                }
            elif attr_type == "int" and attr_size == 4:
                attrs[attr_name] = struct.unpack("<i", raw_val)[0]
            elif attr_type == "float" and attr_size == 4:
                attrs[attr_name] = round(struct.unpack("<f", raw_val)[0], 6)
            else:
                attrs[attr_name] = f"<{attr_type}:{attr_size}B>"

        parts.append(attrs)
        if not is_multipart:
            break

    return {
        "file": os.path.basename(path),
        "version": version,
        "is_tiled": is_tiled,
        "is_deep": is_deep or any("deep" in str(p.get("type", "")).lower() for p in parts),
        "is_multipart": is_multipart,
        "part_count": len(parts),
        "parts": parts,
    }


def audit_exr_file(path: str) -> Dict[str, Any]:
    """Audit an OpenEXR file against VFX production bit-depth, compression & Cryptomatte rules."""
    header = parse_exr_header(path)
    errors: List[str] = []
    warnings: List[str] = []
    summary_parts: List[Dict[str, Any]] = []

    for idx, part in enumerate(header["parts"]):
        part_name = str(part.get("name", f"part_{idx}"))
        compression = str(part.get("compression", "UNKNOWN"))
        channels: List[Dict[str, Any]] = part.get("channels", [])
        crypto_channels: List[str] = []
        data_channels: List[str] = []
        beauty_channels: List[str] = []

        for ch in channels:
            cname = ch["name"]
            ptype = ch["pixel_type"]
            if CRYPTO_CHANNEL_RE.search(cname):
                crypto_channels.append(cname)
                if ptype != "FLOAT":
                    errors.append(
                        f"[{part_name}] Cryptomatte channel '{cname}' is {ptype}; MUST be 32-bit FLOAT (16f corrupts MurmurHash3 IDs)."
                    )
            elif DATA_CHANNEL_RE.search(cname):
                data_channels.append(cname)
                if ptype != "FLOAT":
                    errors.append(
                        f"[{part_name}] Data AOV channel '{cname}' is {ptype}; MUST be 32-bit FLOAT."
                    )
            else:
                beauty_channels.append(cname)
                if ptype == "UINT":
                    errors.append(f"[{part_name}] Radiance channel '{cname}' uses UINT; MUST be HALF or FLOAT.")

        if (crypto_channels or data_channels) and compression in EXR_LOSSY_COMPRESSIONS:
            errors.append(
                f"[{part_name}] Lossy compression '{compression}' used on Data/Cryptomatte channels; MUST use lossless ZIP/ZIPS/PIZ/NONE."
            )

        # Verify Cryptomatte manifest metadata exists and parses as valid JSON
        manifest_keys = [k for k in part.keys() if k.startswith("cryptomatte/") and k.endswith("/manifest")]
        if crypto_channels and not manifest_keys:
            errors.append(
                f"[{part_name}] Cryptomatte channels present ({len(crypto_channels)}) but 'cryptomatte/<id>/manifest' metadata is missing."
            )
        for mk in manifest_keys:
            raw_manifest = part.get(mk, "")
            try:
                parsed_manifest = json.loads(raw_manifest)
                if not isinstance(parsed_manifest, dict) or len(parsed_manifest) == 0:
                    errors.append(f"[{part_name}] Cryptomatte manifest '{mk}' is empty or not a JSON object.")
            except Exception as exc:
                errors.append(f"[{part_name}] Cryptomatte manifest '{mk}' invalid JSON: {exc}")

        chroma = part.get("chromaticities")
        if not chroma:
            warnings.append(
                f"[{part_name}] Missing EXR 'chromaticities' attribute; tag Linear ACEScg / Rec.709 explicitly for OCIO."
            )

        summary_parts.append(
            {
                "part": part_name,
                "compression": compression,
                "channel_count": len(channels),
                "beauty_channels": len(beauty_channels),
                "data_channels": len(data_channels),
                "crypto_channels": len(crypto_channels),
                "color_space": chroma["matched_space"] if isinstance(chroma, dict) else "Untagged",
            }
        )

    return {
        "check": "openexr_header_audit",
        "file": header["file"],
        "is_multipart": header["is_multipart"],
        "is_deep": header["is_deep"],
        "parts": summary_parts,
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Offline Engine 2: AOV Beauty Energy Conservation & Radiometry Auditor
# ---------------------------------------------------------------------------

def _rgb_add(a: List[float], b: List[float]) -> List[float]:
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def _rgb_mul(a: List[float], b: List[float]) -> List[float]:
    return [a[0] * b[0], a[1] * b[1], a[2] * b[2]]


def audit_aov_energy(payload: Dict[str, Any], abs_tol: float = 1e-3, rel_tol: float = 1e-3) -> Dict[str, Any]:
    """
    Validate Beauty == Reconstructed AOV energy conservation, NaN/Inf, negative radiance,
    firefly spike ratios, and premultiplied alpha consistency.

    Supported modes in payload['mode']:
      - 'additive' (Light Groups / LPE additive passes): sum(payload['passes'].values())
      - 'cycles'   (Albedo-demodulated Cycles passes):
            (DiffDir+DiffInd)*DiffCol + (GlossDir+GlossInd)*GlossCol
            + (TransDir+TransInd)*TransCol + VolDir + VolInd + Emit + Env
    """
    mode = str(payload.get("mode", "additive")).lower()
    beauty: List[List[float]] = payload["beauty"]
    passes: Dict[str, List[List[float]]] = payload["passes"]
    alpha: Optional[List[float]] = payload.get("alpha")
    n = len(beauty)

    errors: List[str] = []
    warnings: List[str] = []
    zeros = [[0.0, 0.0, 0.0] for _ in range(n)]

    # Check for forbidden AO addition hint in additive passes
    if mode == "additive" and any(k.lower() in ("ao", "ambient_occlusion", "ambientocclusion") for k in passes):
        errors.append("Ambient Occlusion ('AO') found inside additive Beauty pass list; AO is a utility pass and violates energy conservation!")

    def get_pass(name: str) -> List[List[float]]:
        return passes.get(name, zeros)

    reconstructed: List[List[float]] = []
    if mode == "cycles":
        dd, di, dc = get_pass("DiffDir"), get_pass("DiffInd"), get_pass("DiffCol")
        gd, gi, gc = get_pass("GlossDir"), get_pass("GlossInd"), get_pass("GlossCol")
        td, ti, tc = get_pass("TransDir"), get_pass("TransInd"), get_pass("TransCol")
        vd, vi, em, env = get_pass("VolDir"), get_pass("VolInd"), get_pass("Emit"), get_pass("Env")
        for i in range(n):
            val = _rgb_mul(_rgb_add(dd[i], di[i]), dc[i])
            val = _rgb_add(val, _rgb_mul(_rgb_add(gd[i], gi[i]), gc[i]))
            val = _rgb_add(val, _rgb_mul(_rgb_add(td[i], ti[i]), tc[i]))
            val = _rgb_add(val, _rgb_add(vd[i], vi[i]))
            val = _rgb_add(val, _rgb_add(em[i], env[i]))
            reconstructed.append(val)
    elif mode == "additive":
        for i in range(n):
            acc = [0.0, 0.0, 0.0]
            for pname, pdata in passes.items():
                if pname.lower() in ("ao", "ambient_occlusion", "ambientocclusion"):
                    continue
                acc = _rgb_add(acc, pdata[i])
            reconstructed.append(acc)
    else:
        raise ValueError(f"Unsupported AOV reconstruction mode '{mode}' (use 'additive' or 'cycles')")

    # Radiometry & residual checks
    nan_inf_count = 0
    neg_count = 0
    unpremult_leak_count = 0
    max_abs_err = 0.0
    sq_err_sum = 0.0
    sq_ref_sum = 0.0
    luminances: List[float] = []

    for i in range(n):
        b_px = beauty[i]
        r_px = reconstructed[i]
        for c in range(3):
            bv, rv = b_px[c], r_px[c]
            if not (math.isfinite(bv) and math.isfinite(rv)):
                nan_inf_count += 1
                continue
            if bv < -1e-6 or rv < -1e-6:
                neg_count += 1
            diff = abs(bv - rv)
            if diff > max_abs_err:
                max_abs_err = diff
            sq_err_sum += diff * diff
            sq_ref_sum += bv * bv

        if all(math.isfinite(v) for v in b_px):
            lum = 0.2126 * b_px[0] + 0.7152 * b_px[1] + 0.0722 * b_px[2]
            luminances.append(lum)
            if alpha is not None and alpha[i] <= 1e-6 and lum > 1e-4:
                unpremult_leak_count += 1

    rms_err = math.sqrt(sq_err_sum / max(n * 3, 1))
    rel_l2_err = math.sqrt(sq_err_sum) / max(math.sqrt(sq_ref_sum), 1e-8)

    firefly_ratio = 0.0
    if luminances:
        sorted_lum = sorted(luminances)
        p95_idx = min(len(sorted_lum) - 1, int(0.95 * (len(sorted_lum) - 1)))
        p95 = max(sorted_lum[p95_idx], 1e-4)
        firefly_ratio = sorted_lum[-1] / p95
        if firefly_ratio > 100.0 and sorted_lum[-1] > 50.0:
            warnings.append(
                f"Extreme firefly spike detected (max/p95 = {firefly_ratio:.1f}x, maxLum={sorted_lum[-1]:.2f}); verify Indirect Clamp (5-10) before FFT bloom."
            )

    if nan_inf_count > 0:
        errors.append(f"Detected {nan_inf_count} NaN/Inf channel samples (causes black squares in FFT bloom/glare).")
    if neg_count > 0:
        errors.append(f"Detected {neg_count} negative radiance samples (< -1e-6); check unpremult/wide-gamut clamping.")
    if max_abs_err > abs_tol or rel_l2_err > rel_tol:
        errors.append(
            f"Beauty reconstruction energy mismatch (max_abs={max_abs_err:.5f}, rel_l2={rel_l2_err:.5f}); "
            "check missing lobe (Coat/Sheen/Emission/Transmission/Volume) or mismatched AOV clamping."
        )
    if unpremult_leak_count > 0:
        warnings.append(
            f"{unpremult_leak_count} pixels have RGB > 1e-4 where Alpha == 0 (valid only for pure emissive/additive FX; otherwise premultiply leak)."
        )

    return {
        "check": "aov_energy_conservation",
        "mode": mode,
        "pixel_count": n,
        "max_abs_err": round(max_abs_err, 6),
        "rms_err": round(rms_err, 6),
        "rel_l2_err": round(rel_l2_err, 6),
        "firefly_max_p95_ratio": round(firefly_ratio, 2),
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Realtime Engine 1: UE5 ProfileGPU / WebGPU Timestamp Frame Budget Triage
# ---------------------------------------------------------------------------

PROFILE_GPU_LINE_RE = re.compile(
    r"(?:LogRHI:\s*)?(?:[\d.]+%\s+)?(?P<ms>\d+(?:\.\d+)?)\s*ms\s+(?P<name>[A-Za-z0-9_.:/\- ]+?)(?:\s+\d+\s+draws|\s*$)",
    re.IGNORECASE,
)


def classify_gpu_pass(pass_name: str) -> str:
    for bucket, pat in BUCKET_PATTERNS:
        if pat.search(pass_name):
            return bucket
    return "Sync_Idle_Other"


def parse_profilegpu_text(text: str) -> List[Dict[str, Any]]:
    """Parse leaf/top-level timing lines from UE5 ProfileGPU console dumps."""
    passes: List[Dict[str, Any]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith(("profilegpu", "total", "scene ")):
            continue
        m = PROFILE_GPU_LINE_RE.search(line)
        if m:
            ms = float(m.group("ms"))
            name = m.group("name").strip(" -:")
            if name and ms >= 0.0:
                passes.append({"name": name, "ms": ms})
    return passes


def audit_gpu_frame(passes: List[Dict[str, Any]], target_fps: float = 60.0) -> Dict[str, Any]:
    """Triage GPU frame passes against target FPS budget and 7 canonical pipeline buckets."""
    budget_ms = 1000.0 / target_fps
    scale = budget_ms / (1000.0 / 60.0)

    buckets: Dict[str, float] = {k: 0.0 for k in BASE_BUCKET_FAIL_MS_60FPS}
    top_pass = {"name": "None", "ms": 0.0, "bucket": "Sync_Idle_Other"}
    total_ms = 0.0

    for item in passes:
        name = str(item["name"])
        ms = float(item["ms"]) if "ms" in item else float(item.get("ns", 0.0)) / 1e6
        bucket = classify_gpu_pass(name)
        buckets[bucket] += ms
        total_ms += ms
        if ms > top_pass["ms"]:
            top_pass = {"name": name, "ms": round(ms, 3), "bucket": bucket}

    errors: List[str] = []
    warnings: List[str] = []

    if total_ms > budget_ms:
        errors.append(
            f"Total GPU frame time {total_ms:.2f} ms exceeds {target_fps:.0f} FPS budget ({budget_ms:.2f} ms) by +{total_ms - budget_ms:.2f} ms."
        )

    bucket_report: Dict[str, Dict[str, Any]] = {}
    for bname, bms in buckets.items():
        limit = BASE_BUCKET_FAIL_MS_60FPS[bname] * scale
        status = "OK"
        if bms > limit:
            status = "OVER_BUDGET"
            errors.append(f"Bucket '{bname}' = {bms:.2f} ms exceeds threshold {limit:.2f} ms.")
        elif bms > limit * 0.85:
            status = "WARN"
            warnings.append(f"Bucket '{bname}' = {bms:.2f} ms is within 15% of threshold {limit:.2f} ms.")
        bucket_report[bname] = {"ms": round(bms, 3), "limit_ms": round(limit, 3), "status": status}

    sync_pct = (buckets["Sync_Idle_Other"] / max(total_ms, 1e-6)) * 100.0
    if sync_pct > 8.0 and buckets["Sync_Idle_Other"] > 0.8:
        warnings.append(f"Sync/Idle/Other accounts for {sync_pct:.1f}% of frame; check barrier bubbles or CPU starvation.")

    return {
        "check": "realtime_gpu_frame_triage",
        "target_fps": target_fps,
        "budget_ms": round(budget_ms, 3),
        "total_gpu_ms": round(total_ms, 3),
        "headroom_ms": round(budget_ms - total_ms, 3),
        "primary_bottleneck": top_pass,
        "buckets": bucket_report,
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Realtime Engine 2: Cross-API & UE5 CVar / Pipeline Contract Auditor
# ---------------------------------------------------------------------------

def audit_realtime_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Validate UE5 5.5-5.8 CVars + DX12/Vulkan/WebGPU architecture invariants."""
    errors: List[str] = []
    warnings: List[str] = []

    # 1. UE5 Substrate gameplay B/px ceiling
    sub_bpp = cfg.get("r.Substrate.BytesPerPixel")
    is_gameplay = cfg.get("tier", "gameplay") == "gameplay"
    if sub_bpp is not None and is_gameplay and sub_bpp > 96:
        errors.append(f"r.Substrate.BytesPerPixel={sub_bpp} exceeds 60 FPS gameplay ceiling (<= 96 B/px; <= 2 slabs).")

    # 2. UE5 MRG multisampling + TSR conflict (P0)
    if cfg.get("mrg_multisample_active") and cfg.get("tsr_enabled", True):
        errors.append("UE5 MRG Spatial/Temporal multisampling active with TSR/TAA enabled; MUST set Anti-Aliasing Override = None!")

    # 3. UE5 VSM Page Pool & Static/Dynamic separation
    vsm_pages = cfg.get("r.Shadow.Virtual.MaxPhysicalPages")
    if vsm_pages is not None and vsm_pages > 24576:
        warnings.append(f"r.Shadow.Virtual.MaxPhysicalPages={vsm_pages} is very high; audit WPO/skinned VSM invalidations before inflating VRAM.")
    if cfg.get("r.Shadow.Virtual.Cache.StaticSeparate") == 0:
        warnings.append("r.Shadow.Virtual.Cache.StaticSeparate=0 causes moving characters to invalidate static VSM pages.")

    # 4. TSR motion vector & sheer-cloth velocity invariants
    if cfg.get("custom_wpo_active") and not cfg.get("previous_frame_switch_wired", False):
        errors.append("Active WPO/vertex deformation missing PreviousFrameSwitch; causes severe TSR ghosting/smearing.")
    if cfg.get("sheer_cloth_active") and not cfg.get("translucent_output_velocity", False):
        errors.append("Hero sheer cloth/stockings missing Translucent 'Output Velocity=True' (Before DOF); causes TSR leg silhouette smear.")
    tsr_hist = cfg.get("r.TSR.History.ScreenPercentage")
    if cfg.get("micro_weave_active") and tsr_hist is not None and tsr_hist < 150:
        warnings.append(f"r.TSR.History.ScreenPercentage={tsr_hist} < 150 on micro-weave torture case; recommend 200 to prevent weave aliasing.")

    # 5. Cross-API GPU Architecture Contracts
    if cfg.get("reverse_z") is False:
        errors.append("reverse_z=False; modern DX12/Vulkan/WebGPU pipelines MUST use Reverse-Z [1, 0] depth for precision.")
    m_verts = cfg.get("meshlet_max_verts")
    m_tris = cfg.get("meshlet_max_tris")
    if m_verts is not None and m_verts > 64:
        errors.append(f"meshlet_max_verts={m_verts} exceeds optimal 64-vertex wave limit.")
    if m_tris is not None and m_tris > 126:
        errors.append(f"meshlet_max_tris={m_tris} exceeds optimal 124-126 triangle meshlet cap.")
    restir_m = cfg.get("restir_temporal_m_cap")
    if restir_m is not None and restir_m > 30:
        errors.append(f"restir_temporal_m_cap={restir_m} > 30; unbounded ReSTIR temporal history causes lighting lag & dark bias.")
    if cfg.get("wgsl_vec3_unpadded_uniform"):
        errors.append("Unpadded WGSL vec3<f32> in uniform/storage buffer; pad explicitly to 16-byte alignment.")

    return {
        "check": "realtime_pipeline_config_audit",
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Synthetic OpenEXR Binary Writer (For Zero-Dependency Self-Tests)
# ---------------------------------------------------------------------------

def _pack_exr_attr(name: str, atype: str, value: bytes) -> bytes:
    return name.encode("ascii") + b"\x00" + atype.encode("ascii") + b"\x00" + struct.pack("<I", len(value)) + value


def _pack_chlist(channels: List[Tuple[str, int]]) -> bytes:
    out = bytearray()
    for cname, ptype in channels:
        out += cname.encode("ascii") + b"\x00" + struct.pack("<iBBBBii", ptype, 0, 0, 0, 0, 1, 1)
    out += b"\x00"
    return bytes(out)


def _write_synthetic_exr(
    path: str,
    channels: List[Tuple[str, int]],
    compression: int,
    chroma: Optional[Tuple[float, ...]] = None,
    manifest: Optional[Dict[str, str]] = None,
    deep: bool = False,
) -> None:
    flags = 2 | (EXR_FLAG_NON_IMAGE_DEEP if deep else 0)
    buf = bytearray(struct.pack("<II", EXR_MAGIC, flags))
    buf += _pack_exr_attr("channels", "chlist", _pack_chlist(channels))
    buf += _pack_exr_attr("compression", "compression", struct.pack("<B", compression))
    buf += _pack_exr_attr("dataWindow", "box2i", struct.pack("<4i", 0, 0, 15, 15))
    buf += _pack_exr_attr("displayWindow", "box2i", struct.pack("<4i", 0, 0, 15, 15))
    if chroma is not None:
        buf += _pack_exr_attr("chromaticities", "chromaticities", struct.pack("<8f", *chroma))
    if manifest is not None:
        raw_json = json.dumps(manifest).encode("utf-8")
        buf += _pack_exr_attr("cryptomatte/a1b2c3d/manifest", "string", raw_json)
    buf += b"\x00"  # End of header
    with open(path, "wb") as f:
        f.write(buf)


def _write_synthetic_multipart_deep_exr(path: str) -> None:
    """Write a valid 2-part OpenEXR (Part 0: HALF ZIP Beauty ACEScg; Part 1: FLOAT ZIPS Deep + Crypto)."""
    flags = 2 | EXR_FLAG_MULTI_PART | EXR_FLAG_NON_IMAGE_DEEP
    buf = bytearray(struct.pack("<II", EXR_MAGIC, flags))
    # Part 0: Beauty scanline image (HALF, ZIP, ACEScg)
    buf += _pack_exr_attr("name", "string", b"beauty")
    buf += _pack_exr_attr("type", "string", b"scanlineimage")
    buf += _pack_exr_attr("channels", "chlist", _pack_chlist([("R", 1), ("G", 1), ("B", 1), ("A", 1)]))
    buf += _pack_exr_attr("compression", "compression", struct.pack("<B", 3))
    buf += _pack_exr_attr("dataWindow", "box2i", struct.pack("<4i", 0, 0, 15, 15))
    buf += _pack_exr_attr("displayWindow", "box2i", struct.pack("<4i", 0, 0, 15, 15))
    buf += _pack_exr_attr("chromaticities", "chromaticities", struct.pack("<8f", *KNOWN_CHROMATICITIES["ACEScg_AP1"]))
    buf += b"\x00"
    # Part 1: Deep + Cryptomatte data part (FLOAT, ZIPS lossless)
    buf += _pack_exr_attr("name", "string", b"deep_crypto")
    buf += _pack_exr_attr("type", "string", b"deepscanline")
    buf += _pack_exr_attr(
        "channels",
        "chlist",
        _pack_chlist([("Z", 2), ("ZBack", 2), ("CryptoMaterial00.R", 2), ("CryptoMaterial00.G", 2)]),
    )
    buf += _pack_exr_attr("compression", "compression", struct.pack("<B", 2))  # ZIPS lossless
    buf += _pack_exr_attr("dataWindow", "box2i", struct.pack("<4i", 0, 0, 15, 15))
    buf += _pack_exr_attr("displayWindow", "box2i", struct.pack("<4i", 0, 0, 15, 15))
    buf += _pack_exr_attr("chromaticities", "chromaticities", struct.pack("<8f", *KNOWN_CHROMATICITIES["ACEScg_AP1"]))
    buf += _pack_exr_attr("cryptomatte/f9e8d7c/manifest", "string", json.dumps({"M_Hair": "3f800010", "M_Lace": "3f800011"}).encode("utf-8"))
    buf += b"\x00"
    buf += b"\x00"  # End of multi-part header list
    with open(path, "wb") as f:
        f.write(buf)


# ---------------------------------------------------------------------------
# Self-Test Suite (Positive PASS + Negative Fault-Injection Verification)
# ---------------------------------------------------------------------------

def run_self_test(mode: str) -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = []

    if mode in ("offline", "all"):
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Valid ACEScg Multi-Layer EXR (16f Beauty + 32f Z & Cryptomatte, ZIP lossless)
            good_exr = os.path.join(tmp, "good_acescg_crypto.exr")
            _write_synthetic_exr(
                good_exr,
                channels=[
                    ("R", 1), ("G", 1), ("B", 1), ("A", 1),
                    ("Z", 2),
                    ("CryptoMaterial00.R", 2), ("CryptoMaterial00.G", 2),
                    ("CryptoMaterial00.B", 2), ("CryptoMaterial00.A", 2),
                ],
                compression=3,  # ZIP lossless
                chroma=KNOWN_CHROMATICITIES["ACEScg_AP1"],
                manifest={"M_BodySkin": "3f800001", "M_SheerStocking": "3f800002"},
            )
            res_good_exr = audit_exr_file(good_exr)
            ok = res_good_exr["pass"] and res_good_exr["parts"][0]["color_space"] == "ACEScg_AP1"
            cases.append({"name": "offline_exr_valid_acescg_crypto", "expected": "PASS", "verified": ok, "detail": res_good_exr})

            # 1b. Valid Multi-Part + Deep EXR (Part 0 HALF ZIP Beauty + Part 1 FLOAT ZIPS Deep/Crypto)
            mp_deep_exr = os.path.join(tmp, "good_multipart_deep.exr")
            _write_synthetic_multipart_deep_exr(mp_deep_exr)
            res_mp_deep = audit_exr_file(mp_deep_exr)
            ok = res_mp_deep["pass"] and res_mp_deep["is_multipart"] and res_mp_deep["is_deep"] and len(res_mp_deep["parts"]) == 2
            cases.append({"name": "offline_exr_valid_multipart_deep", "expected": "PASS", "verified": ok, "parts": len(res_mp_deep["parts"])})

            # 2. Broken EXR: 16f Cryptomatte + lossy DWAA + missing manifest -> MUST FAIL
            bad_exr = os.path.join(tmp, "bad_dwaa_16f_crypto.exr")
            _write_synthetic_exr(
                bad_exr,
                channels=[("R", 1), ("G", 1), ("B", 1), ("Z", 1), ("CryptoObject00.R", 1)],
                compression=8,  # DWAA lossy!
                chroma=None,
                manifest=None,
            )
            res_bad_exr = audit_exr_file(bad_exr)
            ok = (not res_bad_exr["pass"]) and len(res_bad_exr["errors"]) >= 4
            cases.append({"name": "offline_exr_fault_dwaa_16f_crypto", "expected": "FAIL_CAUGHT", "verified": ok, "errors_caught": len(res_bad_exr["errors"])})

        # 3. Valid Cycles Albedo-Demodulated AOV Reconstruction -> PASS
        cycles_good = {
            "mode": "cycles",
            "beauty": [[0.55, 0.39, 0.28], [1.20, 0.90, 0.70]],
            "passes": {
                "DiffDir": [[0.4, 0.3, 0.2], [0.5, 0.4, 0.3]],
                "DiffInd": [[0.1, 0.1, 0.1], [0.2, 0.2, 0.2]],
                "DiffCol": [[0.5, 0.4, 0.3], [0.6, 0.5, 0.4]],
                "GlossDir": [[0.2, 0.15, 0.1], [0.6, 0.45, 0.35]],
                "GlossInd": [[0.05, 0.05, 0.05], [0.1, 0.05, 0.05]],
                "GlossCol": [[1.0, 1.0, 1.0], [1.0, 1.0, 1.0]],
                "Emit": [[0.05, 0.03, 0.04], [0.08, 0.10, 0.10]],
            },
            "alpha": [1.0, 1.0],
        }
        res_cyc_good = audit_aov_energy(cycles_good)
        cases.append({"name": "offline_aov_cycles_energy_valid", "expected": "PASS", "verified": res_cyc_good["pass"], "max_abs_err": res_cyc_good["max_abs_err"]})

        # 4. Broken Additive AOV: missing Rim Light Group + illegal AO + NaN -> MUST FAIL
        aov_bad = {
            "mode": "additive",
            "beauty": [[1.0, 0.8, 0.6], [float("nan"), 0.5, 0.5]],
            "passes": {
                "Combined_Key": [[0.6, 0.5, 0.4], [0.3, 0.3, 0.3]],
                "Combined_Fill": [[0.2, 0.1, 0.1], [0.2, 0.2, 0.2]],
                "AO": [[0.9, 0.9, 0.9], [0.8, 0.8, 0.8]],
            },
        }
        res_aov_bad = audit_aov_energy(aov_bad)
        ok = (not res_aov_bad["pass"]) and len(res_aov_bad["errors"]) >= 3
        cases.append({"name": "offline_aov_fault_missing_lobe_ao_nan", "expected": "FAIL_CAUGHT", "verified": ok, "errors_caught": len(res_aov_bad["errors"])})

    if mode in ("realtime", "all"):
        # 5. Compliant 60 FPS WebGPU / UE5 Frame Trace -> PASS
        rt_good_passes = [
            {"name": "NaniteVisBufferBasePass", "ms": 3.10},
            {"name": "VirtualShadowMaps", "ms": 2.15},
            {"name": "LumenScreenProbeGather", "ms": 2.95},
            {"name": "MegaLightsDirect", "ms": 1.35},
            {"name": "TranslucencyBeforeDOF_Hair", "ms": 1.40},
            {"name": "TSR_Upscale_Tonemap", "ms": 2.10},
            {"name": "GPU_Sync_Idle", "ms": 0.45},
        ]
        res_rt_good = audit_gpu_frame(rt_good_passes, target_fps=60.0)
        cases.append({"name": "realtime_60fps_frame_valid", "expected": "PASS", "verified": res_rt_good["pass"], "total_gpu_ms": res_rt_good["total_gpu_ms"]})

        # 6. UE5 ProfileGPU text dump with WPO VSM spike + over-budget frame -> MUST FAIL
        profile_dump = """
        LogRHI: 19.2%  4.20ms  BasePass 340 draws
        LogRHI: 26.8%  5.85ms  VirtualShadowMaps 190 draws
        LogRHI: 22.4%  4.90ms  LumenReflections_HWRT 42 draws
        LogRHI: 12.6%  2.75ms  Translucency_SheerStocking 18 draws
        LogRHI: 11.4%  2.50ms  TSR_PostProcessing 22 draws
        LogRHI:  7.6%  1.65ms  FlushBarrierIdle
        """
        parsed_dump = parse_profilegpu_text(profile_dump)
        res_rt_bad = audit_gpu_frame(parsed_dump, target_fps=60.0)
        ok = (not res_rt_bad["pass"]) and res_rt_bad["primary_bottleneck"]["name"] == "VirtualShadowMaps"
        cases.append({"name": "realtime_profilegpu_fault_vsm_lumen_spike", "expected": "FAIL_CAUGHT", "verified": ok, "primary_bottleneck": res_rt_bad["primary_bottleneck"]})

        # 7. Compliant Pipeline Config -> PASS
        cfg_good = {
            "tier": "gameplay",
            "r.Substrate.BytesPerPixel": 64,
            "r.Shadow.Virtual.MaxPhysicalPages": 8192,
            "r.Shadow.Virtual.Cache.StaticSeparate": 1,
            "mrg_multisample_active": False,
            "tsr_enabled": True,
            "custom_wpo_active": True,
            "previous_frame_switch_wired": True,
            "sheer_cloth_active": True,
            "translucent_output_velocity": True,
            "micro_weave_active": True,
            "r.TSR.History.ScreenPercentage": 200,
            "reverse_z": True,
            "meshlet_max_verts": 64,
            "meshlet_max_tris": 124,
            "restir_temporal_m_cap": 20,
            "wgsl_vec3_unpadded_uniform": False,
        }
        res_cfg_good = audit_realtime_config(cfg_good)
        cases.append({"name": "realtime_config_valid", "expected": "PASS", "verified": res_cfg_good["pass"]})

        # 8. Broken Pipeline Config (Substrate 128B, MRG+TSR, missing velocity, ReSTIR M=100, Meshlet 96v) -> MUST FAIL
        cfg_bad = {
            "tier": "gameplay",
            "r.Substrate.BytesPerPixel": 128,
            "mrg_multisample_active": True,
            "tsr_enabled": True,
            "custom_wpo_active": True,
            "previous_frame_switch_wired": False,
            "sheer_cloth_active": True,
            "translucent_output_velocity": False,
            "reverse_z": False,
            "meshlet_max_verts": 96,
            "meshlet_max_tris": 200,
            "restir_temporal_m_cap": 100,
            "wgsl_vec3_unpadded_uniform": True,
        }
        res_cfg_bad = audit_realtime_config(cfg_bad)
        ok = (not res_cfg_bad["pass"]) and len(res_cfg_bad["errors"]) >= 8
        cases.append({"name": "realtime_config_fault_injection", "expected": "FAIL_CAUGHT", "verified": ok, "errors_caught": len(res_cfg_bad["errors"])})

        # 9. Motion Vector & Temporal Jitter Contract (Valid -> PASS)
        mv_good = {
            "render_res": [2560, 1440],
            "output_res": [3840, 2160],
            "jitter_sequence": "halton_2_3",
            "jitter_phases": 18,
            "mip_bias": -1.08,
            "probes": [
                {"kind": "static", "curr_ndc_unjit": [0.25, -0.10], "prev_ndc_unjit": [0.25, -0.10], "reported_velocity_ndc": [0.0, 0.0]},
                {"kind": "deforming", "curr_ndc_unjit": [0.28, -0.05], "prev_ndc_unjit": [0.25, -0.10], "reported_velocity_ndc": [0.03, 0.05]},
            ],
        }
        res_mv_good = audit_motion_vectors(mv_good)
        cases.append({"name": "realtime_motion_vector_valid", "expected": "PASS", "verified": res_mv_good["pass"], "expected_mip_bias": res_mv_good["expected_mip_bias"]})

        # 10. Motion Vector Faults (under-jittered, jitter leak on static, missing deforming velocity) -> MUST FAIL
        mv_bad = {
            "render_res": [2560, 1440],
            "output_res": [3840, 2160],
            "jitter_sequence": "halton_2_3",
            "jitter_phases": 4,
            "mip_bias": 0.0,
            "probes": [
                {"kind": "static", "curr_ndc_unjit": [0.25, -0.10], "prev_ndc_unjit": [0.25, -0.10], "reported_velocity_ndc": [0.002, -0.001]},
                {"kind": "deforming", "curr_ndc_unjit": [0.28, -0.05], "prev_ndc_unjit": [0.25, -0.10], "reported_velocity_ndc": [0.0, 0.0]},
            ],
        }
        res_mv_bad = audit_motion_vectors(mv_bad)
        ok = (not res_mv_bad["pass"]) and len(res_mv_bad["errors"]) >= 3
        cases.append({"name": "realtime_motion_vector_fault_injection", "expected": "FAIL_CAUGHT", "verified": ok, "errors_caught": len(res_mv_bad["errors"])})

    all_ok = all(c["verified"] for c in cases)
    return {
        "suite": "render_pipeline_audit_self_test",
        "mode": mode,
        "cases_total": len(cases),
        "cases_verified": sum(1 for c in cases if c["verified"]),
        "pass": all_ok,
        "cases": cases,
    }


def audit_motion_vectors(spec: Dict[str, Any], tol: float = 1e-4) -> Dict[str, Any]:
    """Verify Halton/R2 jitter phase count, un-jittered static velocity, deforming velocity parity, and mip-bias."""
    errors: List[str] = []
    warnings: List[str] = []
    r_res = spec.get("render_res", [1920, 1080])
    o_res = spec.get("output_res", r_res)
    scale = max(float(o_res[0]) / max(float(r_res[0]), 1.0), float(o_res[1]) / max(float(r_res[1]), 1.0))
    min_phases = int(math.ceil(8.0 * scale * scale))
    phases = int(spec.get("jitter_phases", 0))
    if phases < min_phases:
        errors.append(f"MV_JITTER_PHASES_LOW: jitter_phases={phases} < min_recommended={min_phases} for {scale:.2f}x upscale")

    expected_mip = round(math.log2(1.0 / max(scale, 1e-6)) - 0.5, 3)
    if "mip_bias" in spec and abs(float(spec["mip_bias"]) - expected_mip) > 0.75:
        warnings.append(f"MV_MIP_BIAS_DRIFT: mip_bias={spec['mip_bias']} deviates from recommended {expected_mip}")

    max_static_err = 0.0
    max_deform_err = 0.0
    probes = spec.get("probes", [])
    for idx, pr in enumerate(probes):
        c = pr.get("curr_ndc_unjit", [0.0, 0.0])
        p = pr.get("prev_ndc_unjit", [0.0, 0.0])
        rep = pr.get("reported_velocity_ndc", [0.0, 0.0])
        exp_v = [float(c[0]) - float(p[0]), float(c[1]) - float(p[1])]
        err = math.hypot(float(rep[0]) - exp_v[0], float(rep[1]) - exp_v[1])
        kind = str(pr.get("kind", "static")).lower()
        if kind == "static":
            max_static_err = max(max_static_err, err)
            if err > tol:
                errors.append(f"MV_STATIC_JITTER_LEAK: probe[{idx}] static velocity err={err:.6f} > {tol}")
        else:
            max_deform_err = max(max_deform_err, err)
            if err > tol:
                errors.append(f"MV_DEFORM_VELOCITY_MISMATCH: probe[{idx}] deforming velocity err={err:.6f} > {tol}")

    return {
        "check": "motion_vector_contract",
        "min_recommended_phases": min_phases,
        "expected_mip_bias": expected_mip,
        "max_static_err_ndc": round(max_static_err, 6),
        "max_deform_err_ndc": round(max_deform_err, 6),
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Dual-mode Real-Time & Offline Rendering Pipeline Auditor")
    parser.add_argument("--mode", choices=["realtime", "offline", "all"], default="all", help="Audit domain")
    parser.add_argument("--self-test", action="store_true", help="Run built-in positive + fault-injection self-tests")
    parser.add_argument("--exr", help="Path to OpenEXR file for header/compression/Cryptomatte audit (offline)")
    parser.add_argument("--aov", help="Path to AOV linear RGB JSON fixture for energy conservation audit (offline)")
    parser.add_argument("--profile", help="Path to UE5 ProfileGPU text log or GPU timestamp JSON (realtime)")
    parser.add_argument("--config", help="Path to JSON config/CVar snapshot for pipeline contract audit (realtime)")
    parser.add_argument("--motion-vector", help="Path to JSON motion-vector & Halton jitter probe fixture (realtime)")
    parser.add_argument("--target-fps", type=float, default=60.0, help="Target real-time FPS budget (default: 60.0)")
    args = parser.parse_args(argv)

    if args.self_test:
        report = run_self_test(args.mode)
        print(json.dumps(report, indent=2))
        return 0 if report["pass"] else 1

    results: List[Dict[str, Any]] = []
    try:
        if args.mode in ("offline", "all"):
            if args.exr:
                results.append(audit_exr_file(args.exr))
            if args.aov:
                with open(args.aov, "r", encoding="utf-8") as f:
                    results.append(audit_aov_energy(json.load(f)))

        if args.mode in ("realtime", "all"):
            if args.profile:
                with open(args.profile, "r", encoding="utf-8") as f:
                    raw = f.read()
                if args.profile.lower().endswith(".json"):
                    data = json.loads(raw)
                    passes = data["passes"] if isinstance(data, dict) else data
                else:
                    passes = parse_profilegpu_text(raw)
                results.append(audit_gpu_frame(passes, target_fps=args.target_fps))
            if args.config:
                with open(args.config, "r", encoding="utf-8") as f:
                    results.append(audit_realtime_config(json.load(f)))
            if args.motion_vector:
                with open(args.motion_vector, "r", encoding="utf-8") as f:
                    results.append(audit_motion_vectors(json.load(f)))
    except Exception as exc:
        print(json.dumps({"pass": False, "fatal_error": str(exc)}, indent=2))
        return 2

    if not results:
        parser.print_help()
        return 2

    overall_pass = all(r.get("pass", False) for r in results)
    print(json.dumps({"mode": args.mode, "pass": overall_pass, "results": results}, indent=2))
    return 0 if overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
