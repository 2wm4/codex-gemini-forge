"""
Universal L3 Neuro-Symbolic 3D Engine Facade (`forge3d_kit.universal_l3`)

Provides topology-agnostic, domain-universal 3D deformation, verification, PureRef 50% overlay
diagnostics, RLVR/Dr.GRPO trajectory logging, Blender 5.3 Ctrl+Z counterfactual recording,
and Episodic 3D Experience Memory — with automatic 3-tier graceful runtime fallback:
  - Tier 1 (`neural_hybrid_cuda`): Local PyTorch CUDA + trained Uni3D-Cerebellum-Net & Uni3D-Critic-Net
  - Tier 2 (`pure_cuda_diffeo`):   Local PyTorch CUDA diffeomorphic B-spline solver (no neural weights)
  - Tier 3 (`v5_blender_fallback`): Pure Blender/NumPy v5.0 `artist_hands` (zero PyTorch required)
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

def _candidate_cuda_pythons() -> List[str]:
    cands: List[str] = []
    for env_key in ("FORGE3D_CUDA_PYTHON",):
        v = os.environ.get(env_key, "").strip()
        if v:
            cands.append(v)
    comfy_root = os.environ.get("COMFYUI_ROOT", "").strip()
    if comfy_root:
        for rel in ("python/python.exe", "../python_embeded/python.exe", "venv/Scripts/python.exe", "venv/bin/python"):
            cands.append(str(Path(comfy_root) / rel))
    conda_prefix = os.environ.get("CONDA_PREFIX", "").strip()
    if conda_prefix:
        for rel in ("python.exe", "bin/python"):
            cands.append(str(Path(conda_prefix) / rel))
    return cands


def _candidate_ckpt_dirs() -> List[str]:
    cands: List[str] = []
    env_dir = os.environ.get("FORGE3D_L3_CKPT_DIR", "").strip()
    if env_dir:
        cands.append(env_dir)
    cands.append(str(Path(__file__).resolve().parent / "checkpoints"))
    cands.append(str(Path.cwd() / "checkpoints"))
    return cands


def detect_l3_runtime(force_no_torch: bool = False) -> Dict[str, Any]:
    """
    Auto-detect available L3 runtime tier without ever crashing inside Blender's embedded Python.
    """
    in_proc_torch = (not force_no_torch) and (importlib.util.find_spec("torch") is not None)
    cuda_py: Optional[str] = None
    if not force_no_torch:
        for cand in _candidate_cuda_pythons():
            if cand and Path(cand).is_file():
                cuda_py = cand
                break

    cereb_ckpt: Optional[str] = None
    critic_ckpt: Optional[str] = None
    for d in _candidate_ckpt_dirs():
        if not d:
            continue
        p = Path(d)
        c1 = p / "uni3d_cerebellum_seed42.pt"
        c2 = p / "uni3d_critic_seed42.pt"
        if c1.is_file() and cereb_ckpt is None:
            cereb_ckpt = str(c1)
        if c2.is_file() and critic_ckpt is None:
            critic_ckpt = str(c2)

    has_gpu_bridge = in_proc_torch or (cuda_py is not None)
    if has_gpu_bridge and cereb_ckpt and critic_ckpt:
        tier = "Tier1_neural_hybrid_cuda"
    elif has_gpu_bridge:
        tier = "Tier2_pure_cuda_diffeo"
    else:
        tier = "Tier3_v5_blender_fallback"

    return {
        "schema_version": "6.0-universal-l3",
        "active_tier": tier,
        "in_process_torch": in_proc_torch,
        "external_cuda_python": cuda_py,
        "cerebellum_ckpt": cereb_ckpt,
        "critic_ckpt": critic_ckpt,
        "graceful_fallback_ready": True,
    }


def run_universal_l3_bridge(
    in_npz: str | Path,
    out_npz: str | Path,
    mode: str = "hybrid_best_of_n",
    polish_steps: int = 45,
    n_candidates: int = 4,
    sym_x: bool = True,
    lap_weight: float = 0.08,
    use_soft_dice: bool = True,
) -> Dict[str, Any]:
    """
    Invoke the Universal L3 Diffeomorphic Solver safely from Blender's embedded Python
    via the detected external PyTorch CUDA interpreter (or gracefully report Tier 3 fallback).
    """
    rt = detect_l3_runtime()
    if rt["active_tier"] == "Tier3_v5_blender_fallback":
        return {
            "executed": False,
            "tier": rt["active_tier"],
            "reason": "PyTorch CUDA environment unavailable; fall back gracefully to v5.0 artist_hands.",
        }

    py_exe = rt["external_cuda_python"] or "python"
    cli = Path(__file__).resolve().parent / "solve_universal_mesh_cli.py"
    ckpt_dir = str(Path(rt["cerebellum_ckpt"]).parent) if rt["cerebellum_ckpt"] else ""
    eff_mode = mode if rt["active_tier"] == "Tier1_neural_hybrid_cuda" else "pure_cuda"

    cmd = [
        py_exe,
        str(cli),
        "--in-npz", str(in_npz),
        "--out-npz", str(out_npz),
        "--mode", eff_mode,
        "--polish-steps", str(polish_steps),
        "--n-candidates", str(n_candidates),
        "--sym-x", "1" if sym_x else "0",
        "--lap-weight", str(lap_weight),
        "--use-soft-dice", "1" if use_soft_dice else "0",
    ]
    if ckpt_dir:
        cmd.extend(["--ckpt-dir", ckpt_dir])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return {
        "executed": True,
        "tier": rt["active_tier"],
        "mode": eff_mode,
        "stdout": proc.stdout.strip(),
    }
