# 2D Visual Art, 3D Anime Cel NPR & Painterly Stylized Reference

Load for `P3_Stylized_Anime_NPR`: Japanese 3D anime/cel characters (55%), Western painterly/Arcane & Blender 5.x Grease Pencil 3.0 hybrids (25%), and 2D concept/UI/Live2D/Spine/pixel production (20%).

---

## 1. Japanese 3D Anime / Cel NPR Contract (55% — Genshin / HSR / GGST Standard)
Commercial anime 3D breaks photoreal PBR systematically. Never slap a raw Toon BSDF on realistic normals, and **never** build an anime character's head, face, hands, or body from scratch via raw Python `bmesh` math primitives—author the full geometry + channel-packed contract below:

### 1.0 Executable Forge3D Kit v3.1 Workflow (Track A — Zero Boilerplate Reinvention)
Do NOT hand-code 1,000 lines of bespoke `bpy` shader/hair/cloth boilerplate per character. Invoke the modular `scripts/forge3d_kit/` DAG (`templates/modular_anime_character.json` with SHA-256 node caching):
1. **Stage 0 & 0.5 — Blueprint & 2D Semantic Part Extraction (`character_blueprint.py` + `providers/part_extractor.py`)**: Auto-split turnaround views, measure `head_ratio` & concept palette, and run Stage 0.5 occlusion-inpainted 2D part extraction (`image-generator` / Tripo Element Extraction: `Bald Head + Eyes`, `Isolated Hair`, `Isolated Outfit`, `Isolated Boots`) so eyes/hair/garments get 100% unoccluded reference & UV projection quality.
2. **Stage 1 — Style-Isolated Base Mesh & Mesh-to-Canonical Wrapping (`asset_registry.py` + `topology_wrapper.py`)**: Load a style-matched bare anime base (`anime_girl_6head` with 58 facial morphs & 8 eye/lash/brow/highlight slots—NEVER photoreal DAZ G9!). Solve A-pose + 6-head proportion + Landmark 3D TPS / BVH Shrinkwrap + Taubin smoothing preserving all facial shape keys -> **STOP ONCE at G1 Golden Checkpoint** (2D overlay diff + face preview) for user confirmation.
3. **Stage 2 — Wide Overlapping 4-Layer S-Wave Hair & Cloth Sewing (`anime_hair_groom.py` + `cloth_sewing_sim.py` + `retopo_uv_bridge.py`)**: Build enveloping zero-bald-spot scalp dome + 3-tier staggered wide crescent S-bell clumps (outward cyan tips, never flat `WWWW` icicles!) + 7 sculpted curved bangs + true 3-strand sinusoidal braids; drape single-layer manifold capelet (shoulder-yoke pinned), pressure-puffed bishop sleeves, and pleat-AO knife-pleated skirt (`scale_length=1.0`, `bm.verts.index_update()`). Transfer weights via `DataTransfer` & heal zero-area UVs to `0.0%`.
4. **Stage 3 & 4 — Dual-Layer Delighting, Blender 5.3 EEVEE Cel & UE5 Contract (`texture_delight_proj.py` + `npr_lookdev_kit.py` + `ue5_contract_export.py`)**: Synthesize `256×16` Multi-Ramp LUT, continuous `16-bit` EDT `FaceSDF`, Linear `ILM`, and concept-projected sapphire iris. Render in Blender 5.3 **`BLENDER_EEVEE`** (`Standard`, zero ambient diffuse wash, smooth face normal `DataTransfer`, Kajiya-Kay Angel Ring, **`CompositorNodeTree + NodeGroupOutput`** ViewLayer Eyes-Over-Hair Stencil, harmonized slate/sepia `VC.G` Inverted-Hull + GP3 `LINEART.radius` inner creases strictly on outfit/folds). Export `UV2`-encoded FBX + UE 5.5/5.8 Cel Contract manifest.

### 1.1 ILM / LightMap 4-Channel Linear Packing (`*_ILM.png` / `*_LightMap.png`, Linear / `TC_MASKS`)
| Ch | Production Role | Hard Authoring Range & Rule |
| :--- | :--- | :--- |
| **R** | Specular Intensity / Step Mask | `0.0` matte skin/cloth -> `0.5` leather/satin -> `0.9–1.0` metal/gem (clean thresholds, no muddy gray) |
| **G** | Permanent Shadow / AO Bias | `0.0` forced permanent shadow (collar/pleats), `0.5` neutral transition, `1.0` force-lit zone (kills ugly nose/neck shadows) |
| **B** | Specular Power / Metal Ramp Switch | `< 0.2` soft cloth sheen, `0.4–0.7` hard anime spec dot, `> 0.85` switches to stylized **MatCap / Metallic Ramp** |
| **A** | Ramp Row ID OR Inner-Line Mask | Quantize into `8–10` discrete bands (`0.05, 0.15..0.95` for Ramp LUT row: Skin, Silk, Dark Cloth, Gold, Leather) OR `1–2 px` hand-painted inner lines |

### 1.2 Vertex Color 4-Channel Outline/Shading (`COLOR_0`) + Smooth-Normal Encoding
| Ch | Role | Authoring Rule |
| :--- | :--- | :--- |
| **VC.R** | Vertex AO / Shadow Bias | `0.5` neutral; `< 0.5` advances shadow terminator (chin underside, armpits) |
| **VC.G** | Outline Width Multiplier (`0–1`) | **`0.0`** nostrils/lips/inner lids/thin jewelry; `0.3–0.5` chin/fingers; `0.7–1.0` outer hair/cape silhouette |
| **VC.B** | Outline Z-Offset / Depth Bias | Pushes backface hull back along view ray so mouth/eyes/layered ribbons never Z-fight forward |
| **VC.A** | Rim / Material Mask | Masks screen-space rim (`0.0` suppresses neon rim inside ears/mouth/teeth) |
| **UV2 / Tangent Smooth Normals** | Zero-Crack Inverted-Hull Extrusion | Hard shading/UV seams split vertices and tear gaps on raw backface extrusion! Bake **angle-weighted averaged normals** into **Tangent-Space `(T,B,N)` stored in `UV2` (`TEXCOORD_1`) or Vertex Color**, reconstruct in vertex shader, and distance/FOV-clamp width (`1.0–2.2 px` at 1080p from `0.5–15 m`) |

### 1.3 SDF Face Shadow Map, Stencil Eyes, Depth Rim & Hair Angel Ring
1. **SDF Face Shadow Map (`*_FaceSDF.png`, `16-bit` Linear, `512–1024 px`)**:
   - Author `8–16` clean cel shadow masks across yaw `0 deg` (front lit) -> `180 deg` (backlit) in front face UV -> interpolate via 2D SDF into ONE `16-bit` linear threshold map (zero 8-bit stair-stepping!).
   - Runtime: compare `SDF_val` vs `1.0 - (dot(L_xz, FaceForward_xz)*0.5 + 0.5)`; **flip `u = 1.0 - u`** when `dot(L_xz, FaceRight_xz) < 0` for symmetrical, triangle-free cheek/nose shadows.
2. **Eyes-Over-Hair Stencil / Depth-Offset**: Disable front-bang shadow casting onto eyes (`cast_shadow = False` or custom bias); render brows + upper iris highlights via **Stencil / Render-Queue** blended `35–65%` alpha over overlapping bangs.
3. **Screen-Space Depth-Buffer Rim Light**: Sample depth offset `+/- (1.5–3.0 px)` along view-space light XY (`depth_offset - depth_center > thresh`) for crisp uniform `2 px` anime edge rim independent of low-poly curvature.
4. **Kajiya-Kay Hair Angel Ring & Multi-Ramp LUT**: Align hair card UVs vertically (`V` root->tip); evaluate dual tangent-shifted Kajiya-Kay bands (`shift1 = -0.15` crisp white primary, `shift2 = +0.20` tinted secondary) through a crisp ribbon mask. Drive shading via **Multi-Ramp LUT** (`256×16 px`, `sRGB`, `Clamp`, no mipmaps; Day top rows / Night bottom rows) injecting a `0.02–0.06` **warm saturated terminator** (peach/coral on skin) into cool lavender/indigo core shadow—NEVER multiply albedo by gray!

---

## 2. Western Painterly / Arcane Stylized & Blender 5.x GP3 (25%)
1. **Painterly Brushstroke Surfaces (Arcane / Dishonored / Spider-Verse)**:
   - Paint directional bristle strokes directly into tangent normal (`strength 0.25–0.45`) and roughness (`0.45–0.85` matte pigment vs `0.20–0.35` wet oil glint) following anatomical plane breaks—reject generic procedural noise.
   - Restrict **Directional Kuwahara / Oil Filters** to background/midground or masked passes; never smear eyes or lips into watercolor mush.
2. **Stepped Animation & Anti-Swimming Patterns**:
   - Animate hero character rigs **`on 2s` (`12 fps` in 24 fps)** or selective **`on 3s`** holds while running **camera, cloth drift, and VFX `on 1s` (`24/60 fps`)**; add dedicated 3D smear/motion-trail meshes on fast arcs.
   - Bind halftones, Ben-Day dots, paper grain, and cross-hatching to **Object-Space Triplanar or Rest-Pose UV** (distance-LOD scaled), NEVER static 2D screen UVs that cause "shower-door" swimming.
3. **Blender 5.0–5.3 Grease Pencil 3.0 Hybrid 2D/3D**:
   - Pair **GP3 + LineArt Modifier** (silhouette/crease/material strokes, `3D Location` depth order, camera-clamped width) with **Blender 5.0+ GP3 Native Motion Blur** (adjustable quality steps) for crisp 2D/3D action arcs.

---

## 3. 2D Concept, Game UI / MSDF, Live2D / Spine & Pixel Art (20%)
1. **Universal 2D Composition & Color Gates**:
   - **Value-First Thumbnail**: Desaturate WIP at **`150 px` width**; silhouette + **3-value grouping** (Light/Mid/Shadow) must read clearly before detailing.
   - **60-30-10 & Temp Shift**: `60%` calm ambient, `30%` secondary mass, `10%` focal accent; oppose light/shadow hue temperatures, mix **Hard/Soft/Lost** edges, tint lineart dark-harmonized (sepia/indigo/burgundy) instead of harsh `#000000`.
2. **2D Rigs (Spine / Live2D)**: Overpaint `+15–25%` joint overlaps (arms, hair locks, lids, iris/sclera, neck) and build radial/edge-following triangulation meshes before weight painting so bends never crack white seams.
3. **UI / MSDF / Print & Pixel Art**:
   - **UI / Icons**: Snap to integer pixel grid; verify `16/32/64 px` + `@2x/@3x`; use **MSDF** or SVG for scalable glyphs; protect **9-slice** corners; enforce **WCAG (`>= 4.5:1` text, `>= 3.0:1` controls)**.
   - **Alpha & Print**: `sRGB` + clean **Straight vs Premultiplied Alpha** (zero dark/white fringe halos). Print: `300 DPI`, `3–5 mm` bleed, `CMYK` gamut check.
   - **Pixel Art**: Strict uniform grid (**zero mixels**), clean curves (no jagged staircases), restrained dithering, hue-shifted ramps, selective outline shading (**sel-out**).
