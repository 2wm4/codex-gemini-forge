"""
MeshGenerator3D Provider Protocol — RTX 4060 8 GB VRAM-Aware 3-Tier Router (v3.1).
Tier 1: Cloud MCP/API (tripo-3d / meshy / hunyuan3d cloud) — 0 local VRAM contention.
Tier 2: Local 8 GB Quantized Subprocess (Hunyuan3D-2mini-Turbo / TripoSG / PartCrafter) —
        strictly isolated child process releasing 100% GPU VRAM before Blender runs.
Tier 3: Deterministic 2D Multi-View Ortho Volume Proxy (0 GPU VRAM, always available).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def detect_available_tier(registry: Dict[str, Any], mcp_available: Optional[List[str]] = None) -> Dict[str, Any]:
    mcps = set(mcp_available or [])
    if "tripo-3d" in mcps or os.environ.get("TRIPO_API_KEY"):
        return {"tier": 1, "provider": "mcp_tripo_3d", "vram_local_mb": 0}
    if "meshy" in mcps or os.environ.get("MESHY_API_KEY"):
        return {"tier": 1, "provider": "mcp_meshy", "vram_local_mb": 0}
    local_cmd = os.environ.get("FORGE3D_LOCAL_I3D_CMD", "")
    if local_cmd:
        return {"tier": 2, "provider": "local_quantized_subprocess", "cmd": local_cmd, "vram_local_mb": 6000}
    return {"tier": 3, "provider": "fallback_2d_ortho_loft", "vram_local_mb": 0}


def run_local_isolated_subprocess(cmd: List[str], out_mesh: Path, timeout_s: int = 300) -> Path:
    """
    Runs a local 8 GB VRAM Image-to-3D script in a completely separate child process.
    Because the child exits before returning, Windows/CUDA reclaims 100% GPU VRAM prior to Blender launch.
    """
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    if proc.returncode != 0:
        raise RuntimeError(f"Local Image-to-3D subprocess failed ({proc.returncode}): {proc.stderr[-600:]}")
    if not out_mesh.is_file():
        raise FileNotFoundError(f"Expected output mesh not created: {out_mesh}")
    return out_mesh


def build_ortho_volume_guide_spec(blueprint_json: Path, out_spec: Path) -> Dict[str, Any]:
    """
    Tier 3 Deterministic Fallback: converts Front + Side + Back silhouette envelopes from
    character_blueprint.py into a 3D visual-hull / cross-section volume proxy spec consumed by
    topology_wrapper.py and anime_hair_groom.py.
    """
    bp = json.loads(Path(blueprint_json).read_text(encoding="utf-8"))
    spec = {
        "schema_version": "3.1",
        "provider": "fallback_2d_ortho_loft",
        "source_blueprint": str(Path(blueprint_json).resolve()),
        "target_height_m": bp.get("target_height_m", 1.54),
        "proportions": bp.get("proportions", {}),
        "front_width_curve": bp.get("views", {}).get("front", {}).get("width_profile", []),
        "side_depth_curve": bp.get("views", {}).get("side", {}).get("width_profile", []),
        "back_width_curve": bp.get("views", {}).get("back", {}).get("width_profile", []),
        "side_center_y_curve": bp.get("views", {}).get("side", {}).get("center_profile", []),
    }
    Path(out_spec).write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return spec


if __name__ == "__main__":
    info = detect_available_tier({})
    print(json.dumps({"status": "OK", "detected_backend": info}, indent=2))
