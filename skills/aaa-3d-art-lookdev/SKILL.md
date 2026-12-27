---
name: aaa-3d-art-lookdev
description: End-to-end AAA 3D asset modeling, topology, UV, PBR lookdev, rigging, animation/retargeting, and cross-engine (Blender 5.1+ MCP / DAZ / UE5) verification protocol for characters, props, garments, footwear, environments, and motion. Load for 3D asset creation, retopology, baking, lookdev, rigging, animation, or visual auditing; use 3d-graphics-rigor for shader/math/physics code.
---

# AAA 3D Art, Modeling, Rigging & Lookdev Protocol (v1.4)

## 0. Scope Gate & Reference Fallback
- **Hero / Production Asset**: Run the full 6-stage pipeline and load matching on-demand reference packs below.
- **Greybox / Targeted Fix / Existing-Scene Tweak**: Run only affected stage(s) and immediate topology/visual checks.
- **Missing References (Never Stall)**: Use user assets/scene first -> else load the `doc-sniffer` skill (`references/dcc-and-comfyui.md`) or `search_web`/`browser` for multi-view orthographic references or CC0/licensed base assets -> if still unavailable, ask the user for orthographic views (`side`, `front/rear`, `top`, `3/4`). Never assume an unlisted image-generation tool exists.

## 1. Non-Negotiable Red Lines
1. **Live Blender MCP Hygiene**: Never call `read_factory_settings()` (unloads MCP). Work in a dedicated scene, export standalone `.blend` via `bpy.data.libraries.write(path, {scene}, compress=True)`, and restore the user's original active scene (cleaning up temporary test scenes unless asked to keep).
2. **No Single-Axis Goodharting**: Never sign off on `side` IoU alone. Consume ALL extracted blueprint views (`side`, `front/rear`, `top`, `3/4`) and inspect baked 2K maps + all beauty views via `read_file`.
3. **Strict Cage vs. LP Separation**: Keep `Cage_Editable` (live `Subsurf`/`Solidify`) strictly separate from `LP_Baked_Export` (`SubD 1` / game budget, single packed `[0,1]` UV atlas).
4. **Loop Circuit Breaker**: After `>= 4` consecutive edits to the same modeling/rigging script without resolving a geometric or motion defect, STOP tweaking constants—switch modeling paradigm or escalate.

## 2. 6-Stage Pipeline Checklist (Advance Only After Gate Passes)
| Stage | Gate Summary | Reference Pack |
| :--- | :--- | :--- |
| **0. Blueprint** | Lock multi-view refs + JSON ratios (`L:H:W`, landmarks, curvature signs) | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **1. Pure Clay** | Choose paradigm (SubD cage / GeoNodes / 2D cloth / compiler); enforce `3–8 mm` interlocking shell overlaps | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **2. Multi-View & Topo** | `Side IoU >= 0.90`, `err <= 2.5%` + `rear`/`top` check, Zebra continuity, `>= 99%` SubD quads, `0` ngons, `0` `>2`-nm, `<= 1%` `>=6`-poles | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **3. Semantic UV** | Normalize `"UVMap"` pre-`join()`, self-healing zero-area guard, `0.0%` zero-area, `<= 0.1%` flip, `p95 <= 1.50` | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **4. 2K PBR Bake** | `16-bit` Normal (`GL +Y`/`DX -Y`) + denoised AO; ray-free `EMIT` albedo/rough/coat + per-part isolated Normal/AO | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **5. Rig, Motion & Physics** | Non-destructive morphs, bone roll/weights, `QUATERNION`/NLA continuity, UE5 `IKRig`/`PoseAsset`, anti-stuck-frame hash gate | [rigging-and-animation.md](./references/rigging-and-animation.md) |
| **6. OCIO & Real-Time** | Shared light rig + Macbeth/Grey/Chrome parity; separate offline MRQ from real-time TSR PIE | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |

> **Blender 4.x/5.x, 3ds Max, DAZ & ComfyUI API/UI Pitfalls** (e.g., localized `node.type`, `"UV贴图"`, `Subsurf.uv_smooth`, `use_tspace`): maintained in `doc-sniffer` (`references/dcc-and-comfyui.md`)—load on demand to avoid duplication.
