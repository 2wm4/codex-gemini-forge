"""
MeshGenerator3D Provider Protocol — v5.0 Fusion Fail-Closed Lane 2 Router (RTX 4060 8 GB Safe).

v5.0 Architectural Law:
  - `fallback_2d_ortho_loft` is PERMANENTLY RETIRED (violates Laurentini's Visual Hull Theorem
    and produced silent structural collapse in v3.1). Never degrade silently!
  - Lane 2 (Complex Freeform Organics / Creatures / Ornate Carvings) routes strictly across:
      Tier 1: Cloud MCP/API (`tripo-3d` / `meshy` / `hunyuan3d_cloud`, 0 local VRAM).
      Tier 2: Pluggable Local 8 GB Zero-Cost Open-Source Single-View Subprocess
              (`FORGE3D_LOCAL_I3D_CMD`: e.g., TripoSG MIT or official standalone `hy3dgen`,
              running in an isolated child process that releases 100% VRAM prior to Blender,
              optionally followed by local 3ds Max 2025 `3dsmaxbatch.exe` ReForm quad retopo).
              NOTE: ComfyUI native `Hunyuan3D-2mv-turbo` is explicitly blocked due to verified
              bimodal Z-axis shell-split defects on stylized anime inputs.
      Fail-Closed: When neither Tier 1 nor Tier 2 is configured, returns `blocked_no_lane2_backend`
                   and directs standard characters/garments/hair to `forge3d_kit.artist_hands`
                   (Track A/B: Canonical Basemesh + Mask-Extract + Blender Cloth LINEAR +
                   Geodesic Sculpt/Lattice + Smart Hybrid Curve Hair).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


BLOCKED_LOCAL_PROVIDERS = ("comfy_hunyuan3d_2mv_turbo", "fallback_2d_ortho_loft")


def detect_available_tier(registry: Dict[str, Any], mcp_available: Optional[List[str]] = None) -> Dict[str, Any]:
    mcps = set(mcp_available or [])
    if "tripo-3d" in mcps or os.environ.get("TRIPO_API_KEY"):
        return {"tier": 1, "provider": "mcp_tripo_3d", "vram_local_mb": 0, "fallback_allowed": False}
    if "meshy" in mcps or os.environ.get("MESHY_API_KEY"):
        return {"tier": 1, "provider": "mcp_meshy", "vram_local_mb": 0, "fallback_allowed": False}
    if "hunyuan3d-cloud" in mcps or os.environ.get("HUNYUAN3D_API_KEY"):
        return {"tier": 1, "provider": "hunyuan3d_cloud", "vram_local_mb": 0, "fallback_allowed": False}

    local_cmd = os.environ.get("FORGE3D_LOCAL_I3D_CMD", "").strip()
    if local_cmd:
        if any(bad in local_cmd.lower() for bad in ("2mv-turbo", "hunyuan3d-dit-v2-mv")):
            return {
                "tier": 0,
                "provider": "blocked_comfy_2mv_shell_split",
                "vram_local_mb": 0,
                "fallback_allowed": False,
                "reason": "ComfyUI native Hunyuan3D-2mv-turbo produces bimodal Z-axis shell splits; use TripoSG (MIT) or official standalone hy3dgen instead.",
            }
        max_batch = _detect_3dsmax_reform()
        return {
            "tier": 2,
            "provider": "local_open_source_single_view",
            "cmd": local_cmd,
            "vram_local_mb": 6000,
            "retopo_bridge": max_batch or "blender_quadriflow",
            "fallback_allowed": False,
        }

    # Fail-Closed: NEVER silently fall back to 2D ortho loft!
    return {
        "tier": 0,
        "provider": "blocked_no_lane2_backend",
        "vram_local_mb": 0,
        "fallback_allowed": False,
        "route_hint": (
            "Lane 2 neural 3D backend not configured. For stylized/humanoid characters, garments & hair, "
            "route to `forge3d_kit.artist_hands` (Canonical Basemesh + Mask-Extract + Blender Cloth LINEAR "
            "+ Geodesic Sculpt/Lattice + Smart Hybrid Curve Hair). For complex creatures/ornate carvings, "
            "configure `FORGE3D_LOCAL_I3D_CMD` (TripoSG / standalone hy3dgen) or Cloud Tripo/Meshy MCP."
        ),
    }


def _detect_3dsmax_reform() -> Optional[str]:
    env_bin = os.environ.get("FORGE3D_3DSMAX_BATCH", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    for k, v in os.environ.items():
        if k.upper().startswith("ADSK_3DSMAX_") and v:
            cand = Path(v) / "3dsmaxbatch.exe"
            if cand.is_file():
                return str(cand)
    if os.name == "nt":
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for sub in (r"SOFTWARE\Autodesk\3dsMax", r"SOFTWARE\WOW6432Node\Autodesk\3dsMax"):
                    try:
                        with winreg.OpenKey(hive, sub) as root_k:
                            i = 0
                            while True:
                                try:
                                    ver = winreg.EnumKey(root_k, i)
                                    i += 1
                                    with winreg.OpenKey(root_k, ver) as vk:
                                        install_dir, _ = winreg.QueryValueEx(vk, "Installdir")
                                        cand = Path(install_dir) / "3dsmaxbatch.exe"
                                        if cand.is_file():
                                            return str(cand)
                                except OSError:
                                    break
                    except OSError:
                        continue
        except Exception:
            pass
    return shutil.which("3dsmaxbatch.exe")


def run_local_isolated_subprocess(cmd: List[str], out_mesh: Path, timeout_s: int = 300) -> Path:
    """
    Runs a local 8 GB VRAM single-view open-source Image-to-3D script (e.g., TripoSG / hy3dgen)
    in a completely isolated child process so CUDA reclaims 100% GPU VRAM prior to Blender launch.
    """
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    if proc.returncode != 0:
        raise RuntimeError(f"Local Image-to-3D subprocess failed ({proc.returncode}): {proc.stderr[-600:]}")
    if not out_mesh.is_file():
        raise FileNotFoundError(f"Expected output mesh not created: {out_mesh}")
    return out_mesh


def build_ortho_volume_guide_spec(blueprint_json: Path, out_spec: Path) -> Dict[str, Any]:
    """
    PERMANENTLY RETIRED IN v5.0 FUSION.
    Raises RuntimeError (fail-closed) to prevent silent 2D visual-hull loft degradation.
    """
    raise RuntimeError(
        "BLOCKED (v5.0 Fail-Closed Contract): `fallback_2d_ortho_loft` / `build_ortho_volume_guide_spec` "
        "is permanently retired. Use `forge3d_kit.artist_hands` (Canonical Basemesh + Mask-Extract + "
        "Blender Cloth LINEAR + Geodesic Sculpt/Lattice + Curve Groom) or configure a valid Lane 2 backend."
    )


if __name__ == "__main__":
    info = detect_available_tier({})
    print(json.dumps({"status": "OK", "schema_version": "5.0-fusion", "detected_backend": info}, indent=2))
