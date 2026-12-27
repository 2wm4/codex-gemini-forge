# 3D Modeling, Topology, UV, PBR Baking & Lookdev Reference

Load this pack when executing Stages 0–4 or Stage 6 of `aaa-3d-art-lookdev`.

## 1. Asset-Class Modeling Paradigm Router
Choose the paradigm matching the asset class—never force dense algebraic point-clouds or destructive `DECIMATE COLLAPSE` onto hero assets:
1. **Organic Curves, Footwear & Sculpted Props**: Build a sparse **Quad SubD Control Cage** (200–1,200 cage quads, contour-following loops, bevel/crease support, SubSurf Level 2–3) along smooth B-spline/Bezier cross-section ribs and guide rails. Keep physical parts cleanly articulated.
2. **Hard-Surface, Architecture & Mechanical Props**: Use **Blender Geometry Nodes**, modular kitbashing, weighted normals/exact chamfers, or parametric B-Rep CAD with world-scale trim sheets.
3. **Garments & Soft Fabrics**: Build **2D flat sewing pattern panels** with real darts, seam allowances, and elastic bands, then drape via **Blender Cloth Sewing Simulation**—never offset a body shell as clothing.
4. **Digital Humans & Characters**: Use a **schema-driven, character-agnostic compiler** with zero hardcoded character names, tints, or absolute world-Z heights.

## 2. Multi-Part Interlocking & Multi-View Silhouette Discipline (Stages 1–2)
- **Interlocking Shell Overlap (Skirt Rule)**: Adjacent shells (e.g., heel counter over heel seat, cuffs, armor trims, inner linings over footbeds) must intentionally **telescope/overlap by `3–8 mm` with the inner part recessed behind the outer lip**. Never butt edges co-planarly where Catmull-Clark SubD shrinkage opens creases, gaps, or inner-wall bleed.
- **No Unbounded Needle Slivers**: When using `Solidify` on thin shells, taper thickness via a vertex group along tucked/lasted margins—or author explicit closed double-walled shells—so aspect ratios stay bounded (avoid `> 100:1` rim spikes).
- **Mandatory Multi-View Blueprint Consumption**: Extract and actively consume **every** available blueprint axis (`side`, `front`/`rear`, `top`). Verify:
  - Primary ortho silhouette: **Pixel IoU >= 0.90**, **Mean/P95 Contour Error <= 2.5%** of length (inspect Red/Green/Yellow diff via `read_file`).
  - Secondary views (`rear`/`front`, `top`, `3/4`): verify planform fullness, tapers, negative-space cavities, and part junctions directly against references.
- **Zebra Curvature Continuity**: Render `Texture Coordinate [Reflection] -> Wave/Sine` striping across `3/4`, `side`, `front`, and grazing angles; reject G1/G2 highlight kinks, flats, or pinches.
- **Quad Topology Targets**: `0` N-gons, `0` non-manifold `>2`-face edges, `>= 99%` quads on hero SubD (`>= 90%` general), `<= 1%` valence `>= 6` poles (ideal `0%`).

## 3. Semantic Seams, Self-Healing UV & Cage/LP Split (Stage 3)
- **Two Explicit Collections/Objects**:
  - `Cage_Editable` collection: live non-destructive `Subsurf`/`Solidify`/`GeoNodes` parts preserved for artist iteration.
  - `LP_Baked_Export` collection: single game-ready Static/Skeletal Mesh (`SubD 1` / true runtime poly budget, single `[0, 1]` UV atlas, single material slot unless engine requires material splits).
- **Pre-Join UV Normalization**: Explicitly create/rename `mesh.uv_layers[0].name = "UVMap"` on every part BEFORE `join()` (prevents localized Blender UI `"UV贴图"` splits that zero-out UVs).
- **Self-Healing Unwrap Guard**: Place seams on real construction joints, unwrap with `ANGLE_BASED`/`CONFORMAL` (`no_flip=True`), pack with uniform texel density, and run a 2-pass guard checking triangle UV area (`if abs(area) < 1e-10`: mark face edges as seams and re-unwrap). Enforce `0.0%` zero-area, `<= 0.1%` flipped, `aniso_stretch_p95 <= 1.50`.

## 4. Thin-Shell Cycles PBR Baking & Lookdev (Stage 4 & Stage 6)
- **Device Fallback Chain**: Select `CYCLES` GPU via `OPTIX -> CUDA/HIP -> CPU` cleanly; never hard-crash on non-NVIDIA hosts.
- **Ray-Free Albedo/Roughness/Coat on Thin Shells**: Preserve semantic material slots on LP parts during `EMIT` baking and bake `BaseColor`, `Roughness`, and `Coat Weight` directly with `use_selected_to_active=False` -> **0 thin-wall bleed specks, 0 missed-ray black stripes**.
- **Per-Part Isolated `Normal` & Interior-Safe `AO`**:
  - Bake `16-bit` Tangent Normal (`>= 64 SPP`, denoised, saving both OpenGL `+Y` and DirectX `-Y` for UE5) per-part isolated with part-adaptive `cage_extrusion` (tighter on thin double-walled shells, wider on curved thick parts). Include dedicated 3D micro-detail bake meshes (stitching, piping, seams) when baking fine surface craft—never leave a detail helper function as an empty `-Y`-flip stub.
  - Bake `16-bit` raytraced AO (`>= 128 SPP`, denoised) with non-target LP parts hidden (`hide_render=True`). For deep enclosed cavities (e.g., shoe interior lining/footbed), clamp or blend AO multiply strength (`<= 0.35–0.45`) or limit AO ray distance so recessed interiors stay natural rather than baking muddy black.
- **Live MCP Scene Cleanup**: Record `orig_scene = bpy.context.window.scene` before creating an isolated working scene; export standalone `.blend` via `bpy.data.libraries.write(filepath, {work_scene}, compress=True)`, then switch back to `orig_scene` and remove temporary diagnostic/test scenes unless the user explicitly asked to keep them open.
- **Cross-Engine OCIO & Real-Time Parity (Stage 6)**: Share one JSON studio light rig + upright `6x4` Macbeth ColorChecker + `Left 18% Grey / Right Chrome` calibration stage across Blender Cycles and UE5 (neutral exposure, AgX/ACEScg discipline). Always verify **Real-Time 1080p TSR PIE** (live FPS, `ProfileGPU`, translucency/raytracing parity) separately from offline Beauty MRQ.
