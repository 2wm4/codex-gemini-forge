"""
PartExtractor2D Provider Protocol (Stage 0.5 — Tripo Element Extraction Pattern).
Standardizes 2D semantic part decomposition + occlusion inpainting prompts and manifest
for Antigravity `image-generator` (Nano Banana), Tripo Element Extraction, or pre-sliced sheets.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List


CORE_ANIME_PARTS: List[Dict[str, str]] = [
    {
        "id": "bald_head_face",
        "label": "Head including neck, excluding all hair",
        "prompt": (
            "From the provided anime character turnaround reference, isolate ONLY the front-facing head, "
            "ears, and neck on a flat neutral #E8ECF2 background, COMPLETELY removing all hair and bangs "
            "while cleanly inpainting the forehead, eyebrows, upper eyelids, eyelashes, large anime irises, "
            "eye highlights, nose dot, soft blush, and smile in the exact 2D anime illustration style and "
            "proportions of the original reference. Flat even studio lighting, crisp dark-indigo lineart, "
            "no hair strands remaining."
        ),
    },
    {
        "id": "isolated_hair",
        "label": "Hair including bangs, back S-wave volume, side braids, and hairpin",
        "prompt": (
            "From the provided anime character turnaround reference, isolate ONLY the complete silver-white "
            "to cyan-blue gradient hair (including feathered front bangs, twin side braids, layered outward-flared "
            "S-wave back hair volume, and gold crescent moon hairpin) on a flat neutral #E8ECF2 background. "
            "Remove the head, face, neck, and body completely, cleanly inpainting the hollow inner hair back-shell "
            "in the exact 2D anime style and palette."
        ),
    },
    {
        "id": "isolated_upper_garment",
        "label": "Upper garment (navy bell capelet, ribbon tie, white bishop-sleeve blouse, pleated skirt)",
        "prompt": (
            "From the provided anime character turnaround reference, isolate ONLY the complete outfit "
            "(navy bell-draped capelet with gold trim and crescent bow, white puffy bishop-sleeve blouse with "
            "gathered wrist cuffs, and navy knife-pleated skirt with gold waist chain and side pouch) floating "
            "cleanly on a flat neutral #E8ECF2 background. Remove the head, hair, hands, and legs completely, "
            "inpainting clean hollow collar, cuff, and hem openings."
        ),
    },
    {
        "id": "isolated_lower_boots",
        "label": "Lower body legs, thigh-high socks, and chunky buckle ankle boots",
        "prompt": (
            "From the provided anime character turnaround reference, isolate ONLY the lower legs from upper "
            "thighs down, dark navy thigh-high socks with gold top stripe, and chunky navy-and-gold buckled "
            "ankle boots on a flat neutral #E8ECF2 background. Remove the skirt and upper body completely, "
            "preserving exact youthful anime leg curvature and boot silhouette."
        ),
    },
]


def build_extraction_plan(concept_image: str, out_dir: Path, parts: List[Dict[str, str]] | None = None) -> Dict[str, object]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    selected = parts or CORE_ANIME_PARTS
    manifest = {
        "schema_version": "3.1",
        "concept_image": str(Path(concept_image).resolve()),
        "out_dir": str(out_dir.resolve()),
        "parts": [
            {
                "id": p["id"],
                "label": p["label"],
                "target_path": str((out_dir / f"part_{p['id']}.png").resolve()),
                "prompt": p["prompt"],
            }
            for p in selected
        ],
    }
    (out_dir / "part_extraction_plan.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def validate_extracted_parts(out_dir: Path, required_ids: List[str] | None = None) -> Dict[str, str]:
    out_dir = Path(out_dir)
    req = required_ids or [p["id"] for p in CORE_ANIME_PARTS]
    found: Dict[str, str] = {}
    for pid in req:
        cand = out_dir / f"part_{pid}.png"
        if cand.is_file() and cand.stat().st_size > 1024:
            found[pid] = str(cand.resolve())
    return found
