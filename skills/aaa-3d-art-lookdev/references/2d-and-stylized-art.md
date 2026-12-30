# 2D Visual Art, 3D Anime Cel NPR & Painterly Stylized Reference

Load for `P3_Stylized_Anime_NPR`: Japanese 3D anime/cel characters (55%), Western painterly/Arcane & Blender 5.x Grease Pencil 3.0 hybrids (25%), and 2D concept/UI/Live2D/Spine/pixel production (20%).

---

## 1. Japanese 3D Anime / Cel NPR Contract (55% — Genshin / HSR / GGST Standard)
Commercial anime 3D breaks photoreal PBR systematically. Never slap a raw Toon BSDF on realistic normals, and **never** build an anime character's head, face, hands, or body from scratch via raw Python `bmesh` math primitives—author the full geometry + channel-packed contract below:

### 1.0 Executable v5.0 Fusion Human-Brain Visual-Motor Pipeline (`scripts/forge3d_kit/artist_hands/`)
Do NOT hand-code coordinate-math garment lofts (`sin(k*ang)`, `build_grid_mesh`), world-space `Z` literals, or `fallback_2d_ortho_loft` proxies. Execute incremental `.blend` checkpoints (`stage0` -> `stage4`) using `artist_hands/` (100% deterministic in both `--background` CLI and live `blender_blender` MCP):
1. **Stage 0 — Canonical Bare Basemesh & Landmark Calibration (`artist_hands/landmarks.py`)**: Load vetted anime base (keep bare neutral skin `Body` + 58-blendshape `Face` + `Armature`; bridge any VRoid midriff skin cutout cleanly into a watertight mannequin), pose into A-pose matching turnaround refs, and calibrate **24+ BVH surface landmarks (`LandmarkDB`)** (`query_surface`, `extract_section_contour` with arm-cleared `ray_radius <= 0.19 m`).
2. **Stage 1 — Dual-Track Studio Garment Construction (`artist_hands/garment_craft.py`)**:
   - *Track 2A (`mask_extract_garment`)*: Fitted garments (blouse bodice, stand collar, cuffs, thigh-high socks, boot uppers) — run clean `bmesh.ops.bisect_plane` cuts FIRST before face deletion (eliminating sawtooth hems!), fair boundaries onto Body BVH, then `Shrinkwrap` + `CorrectiveSmooth` + `Solidify` + `Subsurf`.
   - *Track 2B (`sew_and_drape_garment`)*: Draped/gathered/pleated garments (circular wool capelet, sewing-spring + pressure bishop sleeves, true 3D overlapping Z-fold knife-pleat skirt) — simulate in `scale_length=1.0` with **`bending_model='LINEAR'`** (prevents Bridson angular-spring singularities at sharp `170°` Z-pleat folds!) against smooth manifold colliders.
   - **Clay-First Gate**: Inspect `2x2` ZBrush MatCap Clay + Front Silhouette Diff (`diagnostics.py`) BEFORE moving to Stage 2.
3. **Stage 2 & 3 — Geodesic Sculpting, Lattice FFD, Smart Hybrid Hair & True Rest-Pose Skinning (`sculpt_deform.py` + `hair_groom.py`)**:
   - Curate raw cloth noise via volume-preserving **Taubin Smooth** (`mode='taubin'`), carve intentional anime Y/Z folds via geodesic-isolated **`sculpt_crease_line`**, refine silhouette via native **`lattice_deform_box`**, extract fold-hugging piping/stripes via `extract_boundary_piping`, and raycast-anchor bows/buttons/pouches/chains/buckles via `query_surface`.
   - **Smart Hybrid Hair**: Keep & BVH-clear close canonical VRoid/DAZ hair base (cool-graded + Head-Local Angel Ring) and augment with `hair_groom.py` curve-profile 3-strand braids & hairpins; use full 3-tier bald `curve_groom` (`crescent`/`diamond`/`flat_w`/`wisp`) when no canonical base fits.
   - **Rest-Pose Rigging Law**: Apply A-Pose onto `Body` & `Hair` and execute `bpy.ops.pose.armature_apply(selected=False)` (preserving `Face`'s 58 Shape Keys since Head rotation is identity in A-Pose!) BEFORE `DataTransfer` (`VGROUP_WEIGHTS`) + `ARMATURE` modifiers — guarantees zero double-transform during live pose tests!
4. **Stage 4 — True Mihoyo/Kuro Lookdev & 6-Invariant Audit (`lookdev_npr.py` + `audit.py`)**:
   - Bake **16-bit Linear `T_Face_SDF.png`** via pure-NumPy vectorized Jump Flooding 2D EDT across 19 azimuths (`~30ms/mask`, zero SciPy!) with synchronized `NG_KeySunDir` (`u <-> 1-u` mirror flip).
   - Bake **16-bit Linear 4-Ch `T_Outfit_LightMap.png`** via real hemisphere BVH AO + dihedral curvature cavity; generate **8-Row Hue-Shifted `T_Ramp_Palette.png`**; drive Hair Angel Ring strictly via Head-Local / UV-Tangent (ZERO `NewGeometry.Position.Z`!).
   - Attach **Blender 5.3 native per-object `GN_AnimeOutline`** (welded `SmoothOutlineNormal` + `OutlineWeight=0.0` around eyes/nose/mouth; copy node group & bind sockets directly to avoid deprecated `NodesModifier[id]` assignment).
   - Pass **7-azimuth (`-90°..+90°`) Face SDF SHA-256 Sweep** + **`visual_qa_gate.py --v5-audit`** (`6/6` invariants green) before UE 5.5/5.8 FBX + texture handoff.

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
