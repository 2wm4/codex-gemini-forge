---
name: aaa-3d-art-lookdev
description: End-to-end AAA 3D & 2D/NPR visual production protocol covering modeling, topology, UV/UDIM, PBR/fabric lookdev, lighting/camera/post, rigging/animation/cloth, 2D/anime art craft, and cross-engine (Blender 5.1+ MCP / DAZ / UE5) verification. Load for 3D/2D asset creation, retopology, baking, lighting, lookdev, rigging, animation, or visual auditing; use 3d-graphics-rigor for shader/math/physics code.
---

# AAA 3D & 2D Art, Modeling, Lookdev, Lighting & Motion Protocol (v1.5)

## 0. Scope Gate & Reference Fallback
- **Hero / Production Asset**: Run the full 7-stage pipeline and load matching on-demand reference packs below.
- **Greybox / Targeted Fix / Existing-Scene Tweak**: Run only affected stage(s) and immediate topology/visual checks.
- **2D Concept / Illustration / UI / Anime-NPR**: Load [2d-and-stylized-art.md](./references/2d-and-stylized-art.md) directly.
- **Missing References (Never Stall)**: Use user assets/scene first -> else load `doc-sniffer` (`references/dcc-and-comfyui.md`) or `search_web`/`browser` for multi-view orthographic & material references -> if still unavailable, ask the user for orthographic views (`side`, `front/rear`, `top`, `3/4`). Never assume an unlisted image-generation tool exists.

## 1. Non-Negotiable Red Lines
1. **Live MCP vs. Standalone CLI Hygiene**: Never call `read_factory_settings()` in live MCP (unloads MCP). In live MCP multi-scene sessions, export standalone `.blend` via `bpy.data.libraries.write(path, {scene}, compress=True)` and restore the user's original active scene (cleaning up temp scenes). For standalone CLI builds that must preserve playable Cloth/physics caches, save via `bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)` instead.
2. **Physical Unit-Scale Law**: Use **`scale_length = 1.0` (`1 BU = 1 m`)** by default for all Blender Cloth, Force Field, Cycles radiometry, and new scenes—convert to UE5 cm on export (FBX `apply_unit_scale=True`, Alembic `global_scale=100.0`). Use `0.01` ONLY when a skeletal contract hard-locks cm BU (never run raw `BKE_cloth` in cm BU, and multiply Cycles watts `×10,000`).
3. **Reference Material Parity Gate & Tiered Visual Inspection**: Never export or sign off on `quad/UV/IoU` numbers alone. During geometry/multi-view/motion iteration, pack views/frames into a single `2x2` contact sheet and inspect at `MediaResolution: "medium"` (`"low"` for smoke checks) + consolidate build/diagnostics into one script emitting a concise JSON summary. Reserve dedicated full-frame `MediaResolution: "high"` strictly for **two mandatory precision gates**: (a) **Stage 4 Reference Material Parity Gate** (side-by-side vs Stage 0 reference: highlight width/softness, shadow depth/sheen, fold tension, light wrap) and (b) **Stage 6 Final Hero & 2K Baked Map Sign-off**.
4. **Anti-Context-Contamination Reset**: When switching asset families (e.g., hard-surface lacquer/metal -> soft fabric/skin/glass/2D-NPR), explicitly reset light source size, AgX contrast preset, `Coat Weight`, and roughness defaults—never inherit the previous asset's studio lookdev.
5. **Cage/LP Split & UE5 Level Safety**: Keep `Cage_Editable` strictly separate from `LP_Baked_Export`. Before deleting any Actor in UE5 Python, assert `UnrealEditorSubsystem.get_editor_world().get_name() == expected_name` (guards silent `new_level() -> False` overwrite!).
6. **Loop Circuit Breaker**: After `>= 4` consecutive same-region edits without resolving a geometric/lookdev/motion defect, STOP tweaking constants—switch paradigm or escalate.

## 2. 7-Stage Pipeline & On-Demand Reference Router
| Stage | Gate Summary | Reference Pack (0-Token Until Loaded) |
| :--- | :--- | :--- |
| **0. Direction & Blueprint** | Real-world scale/lens lock, multi-view refs + JSON ratios, material decomposition, **Anti-Context Reset** | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **1–2. Modeling & Topo** | Paradigm match (SubD / GeoNodes / 2D pattern cloth / compiler), micro-bevels (no razor CG edges), `3–8 mm` interlocking skirts, multi-view IoU `>= 0.90` & Zebra continuity, `>= 99%` hero quads / `0` ngons / `0` `>2`-nm / `<= 1%` `>=6`-poles | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **3. UV, UDIM & Texel** | Pre-`join()` `"UVMap"`, uniform texel density, dilation padding (`>=16/32 px`), single-layer thin cloth (no `Solidify` UV flip), `0.0%` zero-area / `<= 0.1%` flip / `p95 <= 1.50` | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **4. PBR Optics & Bake** | Anti-plastic dielectric bounds, domain BRDF (`fabric-and-material-optics.md` in `3d-graphics-rigor`), `16-bit` Normal (`GL/DX`) + denoised AO, **Reference Material Parity Gate** | [modeling-and-lookdev.md](./references/modeling-and-lookdev.md) |
| **5. Rig, Motion & Cloth** | 3-loop deformation joints, `bmesh.verts.index_update()`, Cloth bake without `Subsurf`/`Solidify`, Alembic `0.00 mm` UE5 alignment, animation arcs/CoM/contact lock, SHA-256 anti-stuck-frame gate | [rigging-and-animation.md](./references/rigging-and-animation.md) |
| **6. Light, Camera & Post** | Softbox size vs highlight width, physical focal length/DOF/composition, OCIO/AgX/ACES, restrained bloom/compositing, UE5 EV100 (`6.8–7.6`) & real-time VRAM/overdraw/TSR PIE QA | [lighting-camera-and-post.md](./references/lighting-camera-and-post.md) |
| **2D / Stylized / NPR** | Value-first readability, 60-30-10 color, line-weight hierarchy, layer/DPI export, Anime SDF face normals, cel-ramp shadow tint, inverted-hull outlines, Kajiya-Kay hair | [2d-and-stylized-art.md](./references/2d-and-stylized-art.md) |

> **Blender 4.x–5.3+, 3ds Max, DAZ, ComfyUI & UE 5.5 API Pitfalls**: maintained in `doc-sniffer` (`references/dcc-and-comfyui.md` & `references/ue5-and-cpp-vs2022.md`)—load on demand to avoid duplication.
