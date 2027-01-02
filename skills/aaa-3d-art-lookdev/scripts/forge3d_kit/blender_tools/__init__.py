"""
Fused Headless Blender 5.2/5.3 Tool Suite (`forge3d_kit.blender_tools`).

Selectively harvested under MIT License from `EL4CTEO/blender-skills` (see `LICENSE_EL4CTEO_MIT.txt`)
with zero always-on skill token bloat and zero hardcoded local paths:
  - Unified runner: `run_in_blender.py` (exit codes 0=ran, 1=error, 2=config/missing Blender, 3=--require-pass failed)
  - Stylized NPR & Smooth Outline Normals: `toon_setup.py` (`NPR_OutlineNormal` tangent-space encoding)
  - Hair Grooming & Game Hair Cards + Atlas: `groom.py` (`V: 0->1` ribbons + BC/RootTip/ID atlas)
  - Clothing Fit & Multi-Frame Penetration QA: `garment.py` (`--check --frames`)
  - Facial Shape Keys / ARKit Verification: `shapekeys.py` (`--report`, `--split`, `--mirror`, `--drivers`)
  - Export Delivery Per-Frame Vertex Parity: `check_export.py` (`--require skin animation --track-vertices`)
  - Asset QA, Review Shots & Texel/UV Pack: `qa_check.py`, `review_shots.py`, `texel_density.py`, `uv_pack.py`
  - Universal Cosmos / Multi-Representation: `splat.py` (Blender 5.3 native 3DGS), `gn_builder.py` (JSON->GeoNodes),
    `scene_mood.py`, `surface_weather.py`, `precipitation.py`, `lightning.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Optional

RUNNER_PATH = Path(__file__).resolve().parent / "run_in_blender.py"


def list_tools() -> List[str]:
    here = Path(__file__).resolve().parent
    return sorted(
        p.stem for p in here.glob("*.py")
        if not p.name.startswith("_") and p.stem not in {"run_in_blender", "track_camera"}
    )


def run_blender_tool(
    tool: str,
    tool_args: Optional[List[str]] = None,
    blend: Optional[str] = None,
    empty: bool = False,
    require_pass: bool = False,
    timeout_s: int = 300,
) -> Dict[str, Any]:
    """Invoke any fused tool through `run_in_blender.py` and return parsed JSON + exit code."""
    cmd = [sys.executable, str(RUNNER_PATH)]
    if blend:
        cmd.extend(["--blend", str(blend)])
    elif empty:
        cmd.append("--empty")
    cmd.extend(["--tool", tool])
    if require_pass:
        cmd.append("--require-pass")
    if tool_args:
        cmd.append("--")
        cmd.extend(tool_args)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    parsed: Any = None
    for line in reversed(proc.stdout.splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                parsed = json.loads(s)
                break
            except Exception:
                pass
    return {
        "returncode": proc.returncode,
        "result": parsed,
        "stdout": proc.stdout[-1500:],
        "stderr": proc.stderr[-1000:],
    }
