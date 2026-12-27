---
name: aaa-3d-art-lookdev
description: End-to-end AAA 3D asset modeling, topology, UV, PBR lookdev, lighting, and cross-engine (Blender 5.1+ MCP / 4.5+ Python + DAZ + UE5) verification protocol for characters, props, garments, footwear, environments, and architecture. Load for 3D asset creation, retopology, baking, lookdev, or visual auditing; use 3d-graphics-rigor for shader/math/physics code.
---

# AAA 3D Art, Modeling & Lookdev Protocol

Apply this protocol to 3D asset creation, retopology, baking, lookdev, and cross-engine visual verification. It complements `3d-graphics-rigor` (shader, rendering math, and physics code invariants).

## 0. Scope Gate & Reference Acquisition Fallback
Match pipeline depth to task scope so routine edits never stall or burn quota:
- **Hero / Production Asset**: Run the full 6-stage pipeline below with quantitative and visual gates.
- **Greybox / Targeted Fix / Existing-Scene Tweak**: Run only the affected stage(s) and their immediate topology/visual checks; skip downstream baking, rigging, or studio calibration unless impacted.
- **Missing References (Never Stall)**:
  1. Use user-provided references, `.blend`, or active scene proportions first.
  2. When visual references, CC0/licensed base assets, PBR specs, or DCC/UE5 APIs are missing (and not offline-only): delegate to `doc-sniffer` (`dcc-and-comfyui.md`: Poly Haven, AmbientCG, Fab/Quixel, Sketchfab, BlenderKit, local version probing) if installed, or fall back to native `search_web` / `browser`. For original hero assets lacking blueprints, generate clean orthographic turnarounds (`side`, `front`, `top`, `3/4`) via `image-generator`.
  3. For minor local edits needing no external reference, state explicit dimensional assumptions and proceed directly.

## 1. Strict 6-Stage Decoupling (Hero Assets)
Never bundle sculpting, UV/baking, rigging, cloth fitting, and engine export into one monolithic script. Advance to Stage N+1 only after Stage N passes its gates:

- **Stage 0 — Reference & Blueprint Extraction**: Lock orthographic references (`side`, `front`, `top`, `3/4`) and extract a machine-readable JSON blueprint (bounding ratios `L:H:W`, landmarks, silhouette polyline/mask, key curvature signs such as concave/convex profiles). Never sculpt hero silhouettes from vague adjectives alone.
- **Stage 1 — Pure Clay Modeling (Fast Loop)**: Build ONLY the standalone asset in clean clay shading (no body fitting, PBR bake, or UE5 import). Prefer live **Blender 5.1+ MCP** (`blender_blender`) in a dedicated scene for incremental edits, or fast single-asset Python (`< 10s`/iteration). **Never call `read_factory_settings()` while connected to Blender MCP** (it unloads the MCP add-on). For multi-part assemblies, enforce **interlocking overlap/skirts (`3–8 mm` recessed behind the outer lip)** rather than edge-to-edge butt joints so Catmull-Clark SubD shrinkage never opens creases, gaps, or inner-wall bleed.
- **Stage 2 — Multi-View Silhouette, Class-A Curvature & Topology Gate**:
  - **Multi-View Orthographic & Planform Verification**: Never sign off on a single-axis IoU alone. Render the primary orthographic silhouette (`Pixel IoU >= 0.90`, `Mean/P95 Contour Error <= 2.5%` of length, inspecting Red/Green/Yellow diff via `read_file`) AND verify all secondary reference axes (`front`/`rear`, `top`, `3/4`) for planform fullness, tapers, and multi-part junction continuity.
  - **Zebra Reflection Striping**: Render high-frequency reflection zebra stripes (`Texture Coordinate [Reflection] -> Wave Texture`) at `3/4`, `front`, `side`, and grazing angles; reject G1/G2 highlight kinks, dents, flat pinches, or crease ridges.
  - **Clean Quad Topology**: Hero SubD meshes require `0` N-gons, `0` non-manifold `>2`-face edges, `>= 90%` quads (`>= 99%` for SubD hero assets), `<= 3%` valence `>= 6` vertices, contour-following loops, and controlled aspect ratios (taper `Solidify` thickness via vertex groups along tucked margins or model explicit double-walled shells to avoid needle sliver spikes). Never run destructive `DECIMATE COLLAPSE` on a hero silhouette.
- **Stage 3 — Semantic Seams, Conformal UV & Texel Density**: Place seams strictly along real construction joints/bevels. Normalize a single canonical UV layer name (`"UVMap"`) on every part BEFORE `join()` (localized Blender UI auto-creates names like `"UV贴图"` that silently produce zero-area UVs on join). Unwrap with LSCM/ABF (`no_flip=True`), guard against `Subsurf.uv_smooth` concave boundary folding (`"NONE"` on live SubD or post-SubD-1 LP re-unwrap + self-healing seam retry if any triangle UV area `< 1e-10`), and verify via numbered UV Checker (`0.0%` zero-area, `<= 0.1%` flipped, `aniso_stretch_p95 <= 1.5x`, uniform texel density).
- **Stage 4 — Physical Material & Cycles OptiX PBR Baking**: Bake onto a true game-ready LP (`SubD 1` / target budget, single packed `[0, 1]` UV atlas where appropriate) with `16-bit` Tangent Normal (`OpenGL +Y` and `DirectX -Y` sibling for UE5), Curvature, AO, and Thickness from high-poly SubD (plus optional dedicated 3D micro-detail meshes such as stitching) via Cycles OptiX (`>= 64–128 SPP`, denoised). On thin-walled multi-part shells, bake `BaseColor`/`Roughness`/`Coat` **ray-free directly from preserved LP semantic material slots (`EMIT`, `use_selected_to_active=False`)** to eliminate thin-wall bleed/missed-ray bands, and bake `Normal`/`AO` **per-part isolated** with part-adaptive `cage_extrusion`. Drive edge wear, stitching, piping, clearcoat, and sheen from 3D geodesic/curvature masks rather than flat 2D procedural noise.
- **Stage 5 — Non-Destructive Rigging, Fitting & Physics**: Never inflate or warp an approved Stage-2 silhouette to hide collisions. Resolve fits via isolated, reversible Morph slots (zero `Basis` drift), clean multi-bone weight transfer (with JCM propagation where applicable), and physical cloth simulation.
- **Stage 6 — Cross-Engine OCIO Parity & Real-Time Gate**:
  - Share one JSON studio light rig and upright `6x4` Macbeth ColorChecker + `Left 18% Grey / Right Chrome` calibration stage across Blender Cycles and UE5 (matching orientation, neutral exposure, unified ACEScg/AgX color discipline).
  - Separate **Offline Beauty MRQ** from **Real-Time 1080p TSR PIE Verification** (live FPS, `ProfileGPU`, translucency/raytracing parity, dynamic pose/cloth stress tests—never treat offline MRQ or static A-Pose as real-time sign-off).

## 2. Asset-Class Modeling Paradigm Router
Match the modeling method to the asset class instead of forcing raw procedural vertex math onto every genre:

1. **Organic Curves, Footwear & Sculpted Props**: Build a sparse, artist-grade **Quad SubD Control Cage** (200–1,200 cage quads with supporting loops, bevel weights, SubSurf Level 2–3) along smooth B-spline/Bezier cross-section ribs and guide rails—never dense algebraic point-cloud soups or destructive decimation. Keep distinct physical parts (shells, piping, lining, hardware, soles/heels) cleanly articulated.
2. **Hard-Surface, Architecture, Interiors & Mechanical Props**: Use **Blender Geometry Nodes**, modular kitbashing, exact chamfers/weighted normals, or parametric B-Rep CAD with world-scale trim sheets.
3. **Garments & Soft Fabrics**: Build **2D flat sewing pattern panels** with real darts, seam allowances, and elastic bands, then drape via **Blender Cloth Sewing Simulation**—never extrude/offset a body shell as clothing.
4. **Digital Humans & Characters**: Use a **schema-driven, character-agnostic compiler** with zero hardcoded character names, skin/hair tints, or fixed absolute world-Z heights.

## 3. Anti-Goodhart Visual Self-Review & Handoff
Inspect the diagnostic contact sheet (`Beauty`, `Clay`, `Wireframe`, `Zebra`, `Ortho Silhouette Diff`, `UV Checker`) via `read_file` before advancing or delivering:
- **Proportion & Negative Space**: Verify `H/L` and `W/L` ratios, negative-space cavities, and convex/concave profile signs against reference.
- **Surface Continuity & Macro Edges**: Trace Zebra bands continuously across transitions; inspect close-ups of high-contrast seams/material splits for aliasing, bleed, or stretched needle triangles.
- **Human-in-the-Loop `.blend` & Clean Isolation**: Save a clean, non-destructive `.blend` preserving live `Subdivision Surface` / `Solidify` / `Geometry Nodes` modifiers and named collections so the user can directly tweak loops in Blender GUI or via Blender MCP. Inside live MCP sessions, export the standalone asset scene with `bpy.data.libraries.write(filepath, {scene}, compress=True)` instead of `save_as_mainfile()` so unrelated user scenes and the user's open `.blend` path are never leaked or overwritten.
- **Baked Texture & Multi-View Inspection**: Inspect baked 2K maps (`BaseColor`, `Normal`, `AO`) alongside all beauty views (`side`, `3/4`, `rear`, `top`) via `read_file` to catch missed-ray bands, cross-part bleed, or inner-cavity gaps before handoff.
