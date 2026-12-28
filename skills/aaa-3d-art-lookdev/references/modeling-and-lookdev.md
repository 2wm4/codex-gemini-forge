# 3D Modeling, Topology, UV, PBR Baking & Material Parity Reference

Load this pack when executing Stages 0–4 of `aaa-3d-art-lookdev`. For calibrated physical BRDF tables (textiles/silk/sheer, skin/eyes/hair, glass, metals, UE 5.5 linear `FuzzColor`), also load `3d-graphics-rigor/references/fabric-and-material-optics.md`.

## 1. Asset-Class Modeling Paradigm & Craft Standards
Choose the paradigm matching the asset class—never force dense algebraic point-clouds or destructive `DECIMATE COLLAPSE` onto hero assets:
1. **Organic Curves, Footwear & Sculpted Props**: Build a sparse **Quad SubD Control Cage** (200–1,200 cage quads, contour-following loops, bevel/crease support, SubSurf Level 2–3) along smooth B-spline/Bezier cross-section ribs and guide rails. Keep physical parts cleanly articulated.
2. **Hard-Surface, Architecture & Mechanical Props**: Use **Blender Geometry Nodes**, modular kitbashing, weighted normals/exact chamfers, or parametric B-Rep CAD with world-scale trim sheets.
3. **Garments & Soft Fabrics**: Build **2D flat sewing pattern panels** with real darts, seam allowances, and elastic/horsehair hem bands (`Hem_Horsehair` bending-stiffness vertex group for natural flared skirt waves—never stuff a rigid cone liner that flattens soft cloth into a plastic lampshade!), then drape via **Blender Cloth Sewing Simulation**.
4. **Digital Humans & Characters**: Use a **schema-driven, character-agnostic compiler** with zero hardcoded character names, tints, or absolute world-Z heights.
5. **Universal Studio Craft Laws (Anti-"Cheap CG" Rule)**:
   - **Zero Razor `0.0 mm` Edges**: Every real manufactured or organic edge has a physical radius (`0.3–3 mm` bevel / weighted normal / chamfer) that catches natural rim light.
   - **Real-World Scale & Ergonomics**: Lock real dimensions up front (human `1.65–1.80 m`, door `2.10 m`, desk `0.75 m`, shoe `23–25 cm`) before detailing.
   - **Clean Grounding & Studio Floors**: Never flatten mesh feet by clamping local vertices to `z = 0` (causes degenerate collapsed rings); translate the whole mesh rigidly (`v.co.z -= min_z`). On circular/pole-tiled studio floor disks (`z < 0.02 m`), set `f.smooth = False` and `normal.z > 0` to eliminate black smooth-shading pole rings.

## 2. Geometry, Pattern-Sewing & Multi-View Silhouette Discipline (Stages 1–2)
- **Interlocking Shell Overlap (Skirt Rule)**: Adjacent rigid/semi-rigid shells (heel counter over heel seat, cuffs, armor trims, linings over footbeds) must intentionally **telescope/overlap by `3–8 mm` with the inner part recessed behind the outer lip**.
- **2D Cloth Pattern Integrity**:
  - Verify front/back side-seam pairing strictly by world `X` coordinates (`assert abs(v_a.co.x - v_b.co.x) < 0.08`) to prevent crossed twisted seams; explicitly flip back-panel face winding and mirror `u = 1 - u` so normals point outward and UV areas are positive.
  - **Bezier Convex-Hull Compensation**: Bernstein Bezier curves sit strictly inside their control polygon (middle control point of a 5-point quartic Bezier has max weight `3/8 = 0.375`). Compensate strap/arch control heights upward and assert measured `z_max` clearance (`+5–8 mm`) over shoulders/forms to prevent penetration.
- **Composite Curve, Boolean & Weighted-Normal Hygiene**:
  - When joining `CurveArc(0->π)` with straight legs into an arch/U-profile, apply `GeometryNodeReverseCurve` on the arc for consistent winding, and extend Boolean cutters `+1.0 cm` past tangent cylinder diameters to eliminate coplanar degenerate slivers.
  - When quantifying Weighted Normal planar deviation, filter strictly to flat polygons (`not p.use_smooth`) so smooth cylindrical vaults do not trigger false `90°` alerts.
- **Mandatory Multi-View Blueprint Consumption**: Extract and consume **every** available axis (`side`, `front`/`rear`, `top`):
  - Primary ortho silhouette: **Pixel IoU >= 0.90**, **Mean/P95 Contour Error <= 2.5%** of length (inspect diff PNG via `read_file`).
  - Secondary views (`rear`/`front`, `top`, `3/4`): verify planform fullness, tapers, negative-space cavities, and part junctions against references.
- **Zebra Curvature Continuity & Quad Budgets**: Render Reflection Wave/Sine zebra across `3/4`, `side`, `front`, grazing angles (no G1/G2 kinks/pinches); target `0` N-gons, `0` `>2`-nm edges, `>= 99%` hero SubD quads (`>= 90%` general), `<= 1%` valence `>= 6` poles (ideal `0%`).

## 3. Semantic Seams, Texel Density, UDIM, Padding & Cage/LP Split (Stage 3)
- **Two Explicit Collections**:
  - `Cage_Editable`: live non-destructive `Subsurf`/`Solidify`/`GeoNodes` source meshes for artist iteration.
  - `LP_Baked_Export`: single game-ready mesh (`SubD 1` / runtime budget, clean `[0, 1]` UV atlas or UDIM tiles `1001+` for hero characters/environments).
- **Thin Cloth = Single-Layer Manifold + Two-Sided**: NEVER apply `Solidify` to thin fabrics/silk/organza—it creates `~47%` flipped inner UVs, `~6%` zero-area rim UVs, double Alembic size, and UE5 Z-fighting. Use a clean single-layer mesh with two-sided rendering (`Cycles` native / UE5 `two_sided = True`) -> **`0.0%` zero-area, `0.0%` flipped**.
- **Pre-Join UV Normalization, Texel Density & Dilation Padding**:
  - Rename `mesh.uv_layers[0].name = "UVMap"` on EVERY object BEFORE `join()` (prevents localized `"UV贴图"` zero-UV bugs).
  - Match **Texel Density** consistently across neighboring parts (e.g., `10.24 px/cm` first-person/hero props, `5.12 px/cm` third-person/architecture) and enforce island margin/bleed dilation (`>= 16 px` at 2K, `>= 32 px` at 4K) so mipmaps never bleed background seams.
  - Run a 2-pass self-healing unwrap guard (`if abs(area) < 1e-10`: mark face edges as seams and re-unwrap). For closed procedural GN cylinders, unwrap `phi_v - phi_f ∈ [-0.5, 0.5]` in `CORNER` domain via `GeometryNodeFieldOnDomain(domain='FACE')` (`-phi_unwrapped` on outer RH walls) and flip tri-planar U on `+Y`/`-X`/`-Z`. Enforce `0.0%` zero-area, `<= 0.1%` flipped, `aniso_stretch_p95 <= 1.50`.

## 4. Cycles PBR Baking, Anti-Context Reset & Reference Material Parity Gate (Stage 4)
- **Device Fallback & Ray-Free Thin-Shell Baking**:
  - Select `CYCLES` GPU via `OPTIX -> CUDA/HIP -> CPU`.
  - Bake `BaseColor`/`Roughness`/`Coat` ray-free via `EMIT` (`use_selected_to_active=False`) from preserved LP slots; isolate per-part `16-bit` Normal (`GL +Y`/`DX -Y`, `>= 64 SPP`, denoised, with real 3D stitching/seam detail meshes) and `16-bit` AO (`>= 128 SPP`, denoised; clamp/limit ray distance inside deep cavities so interiors stay natural).
  - Read float32 `img.pixels` directly to write lossless PNGs (or strictly restore `view_transform = 'Standard'` after `'Raw'` Normal/AO bakes).
- **Anti-Context-Contamination Reset Matrix (Mandatory When Switching Asset Families)**:
  | Asset Family | Key Light Size | AgX Contrast | `Coat Weight` | Roughness Band |
  | :--- | :--- | :--- | :--- | :--- |
  | **Lacquer / Patent Leather / Car / Metal** | Narrow strip (`0.4–1.0 m`) | `Medium High` | `0.8–1.0` (dielectric) / `0.0` (metal) | `0.04–0.28` |
  | **Silk / Velvet / Wool / Garments** | Giant softbox (`2.5–3.5 m`) | `Base` / `Medium Low` | **`0.0`** | **`0.42–0.85`** (+ high Microfiber Sheen) |
  | **Human Skin / Organics** | Large soft key (`1.8–3.0 m`) + warm/cool fill | `Base` / `Medium Low` | `0.0` (dry) / `0.15` (sweat) | `0.32–0.48` (+ Random-Walk SSS) |
  | **Glass / Gems / Liquids** | Crisp area + dark negative fill cards | `Base` / `Medium High` | `0.0` | `0.01–0.08` (IOR + Beer-Lambert tint) |
  | **2D / Stylized / Anime NPR** | Directional cel key + flat ambient/rim | `Standard` / `AgX Base` | `0.0` | Stepped/stylized (see `2d-and-stylized-art.md`) |
- **Reference Material Parity Gate (Mandatory 4-Point Visual Check Before Engine Export)**:
  Even when `quad/UV/IoU` are 100% green, compare final beauty renders side-by-side with Stage 0 references via `read_file` and verify ALL 4:
  1. **Highlight Width & Softness**: Do highlights match the real material (broad creamy silk glow vs sharp patent stripe)? Reject "black PVC/latex" glare on fabrics or waxy shine on skin.
  2. **Shadow Depth & Microfiber Sheen**: Are dark areas rich with readable form and subtle grazing sheen (neither crushed `#000` black silhouettes nor washed-out gray from linear Fuzz overexposure)?
  3. **Fold Frequency & Silhouette Tension**: Do drapes hang naturally under gravity with believable tension and zero rigid-cone flattening or garbage-bag pinching?
  4. **Lighting Wrap & Nanite Compatibility**: Does light wrap harmoniously across the subject? When exporting to UE5, **disable Nanite (`nanite_settings.enabled = False`)** on any static mesh containing a `BLEND_TRANSLUCENT` material slot (organza, glass, hair cards).
