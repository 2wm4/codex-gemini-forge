"""
External Workstation Asset Registry & Track-Isolation Enforcer (v3.1).
Prevents cross-track contamination (e.g., photoreal 7.5-head G9 leaking into petite Track A anime)
and provides RTX 4060 8 GB VRAM-aware tool/backend discovery.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_REGISTRY_CANDIDATES = [
    os.environ.get("FORGE3D_ASSET_REGISTRY", ""),
    str(Path.cwd() / "asset_registry.json"),
    str(Path.home() / "Desktop" / "AAA3DForge" / "asset_registry.json"),
    str(Path.home() / "Desktop" / "软件开发" / "AAA3DForge" / "asset_registry.json"),
]


def find_registry_path(explicit_path: Optional[str] = None) -> Optional[Path]:
    if explicit_path:
        p = Path(explicit_path)
        return p if p.is_file() else None
    for cand in DEFAULT_REGISTRY_CANDIDATES:
        if cand and Path(cand).is_file():
            return Path(cand)
    return None


def load_registry(explicit_path: Optional[str] = None) -> Dict[str, Any]:
    p = find_registry_path(explicit_path)
    if p is None:
        raise FileNotFoundError(
            "Forge3D asset_registry.json not found. Set FORGE3D_ASSET_REGISTRY or create AAA3DForge/asset_registry.json."
        )
    data = json.loads(p.read_text(encoding="utf-8"))
    data["_registry_path"] = str(p)
    return data


def probe_gpu_vram_mb() -> Dict[str, Any]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
            text=True,
            timeout=5,
        ).strip()
        if out:
            parts = [x.strip() for x in out.splitlines()[0].split(",")]
            total = int(float(parts[1])) if len(parts) > 1 else 0
            free = int(float(parts[2])) if len(parts) > 2 else 0
            return {
                "gpu": parts[0],
                "total_mb": total,
                "free_mb": free,
                "tier": "8GB_constrained" if total <= 9000 else ("16GB_mid" if total <= 17000 else "24GB_plus"),
            }
    except Exception:
        pass
    return {"gpu": "unknown", "total_mb": 0, "free_mb": 0, "tier": "cpu_only"}


def select_base_mesh(
    registry: Dict[str, Any],
    track: str,
    target_head_ratio: Optional[float] = None,
    preferred_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Strictly enforce Track A (Anime NPR) vs Track B (Photoreal PBR) base-mesh isolation.
    Raises ValueError if caller attempts to use a photoreal G9 mesh for a petite Track A anime character.
    """
    meshes = registry.get("base_meshes", {})
    if preferred_id:
        if preferred_id not in meshes:
            raise KeyError(f"Base mesh '{preferred_id}' not in registry.")
        entry = dict(meshes[preferred_id])
        entry["id"] = preferred_id
        if entry.get("track") != track:
            raise ValueError(
                f"Cross-track contamination blocked: base mesh '{preferred_id}' belongs to "
                f"{entry.get('track')}, cannot be used for {track}."
            )
        if not Path(entry["path"]).exists():
            raise FileNotFoundError(f"Registered base mesh missing on disk: {entry['path']}")
        return entry

    candidates = []
    for mid, m in meshes.items():
        if m.get("track") != track:
            continue
        if not Path(m.get("path", "")).exists():
            continue
        item = dict(m)
        item["id"] = mid
        score = 0.0
        if target_head_ratio is not None and "head_ratio_default" in item:
            score += abs(float(item["head_ratio_default"]) - float(target_head_ratio))
        if item.get("facial_morph_count", 0) >= 40:
            score -= 1.0  # Strongly prefer full facial morph base
        candidates.append((score, item))

    if not candidates:
        raise FileNotFoundError(f"No valid base mesh found on disk for track '{track}'.")
    candidates.sort(key=lambda x: x[0])
    return candidates[0][1]


def save_calibrated_gates(registry_path: str, calibrated_gates: Dict[str, Any]) -> None:
    p = Path(registry_path)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["calibrated_gates"] = calibrated_gates
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=None)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    reg = load_registry(args.registry)
    a_mesh = select_base_mesh(reg, "Track_A_Anime_NPR", target_head_ratio=5.8)
    # Verify cross-track guard raises ValueError
    blocked = False
    try:
        select_base_mesh(reg, "Track_A_Anime_NPR", preferred_id="photoreal_g9_female")
    except ValueError:
        blocked = True
    assert blocked, "Cross-track isolation guard failed!"
    print(
        json.dumps(
            {
                "status": "OK",
                "registry": reg["_registry_path"],
                "gpu": probe_gpu_vram_mb(),
                "selected_track_a": a_mesh["id"],
                "cross_track_blocked": blocked,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
