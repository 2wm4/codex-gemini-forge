# Modeling, Topology, UV/UDIM, Baking & Material Parity

Load for Stages 0–4. Pair with calibrated BRDF tables in `3d-graphics-rigor/references/fabric-and-material-optics.md`, 5-profile gates in `./validation-gates-and-preflight.md`, and DCC API traps in `doc-sniffer/references/dcc-and-comfyui.md`.

## 1. Asset-Class Modeling Paradigm Matrix
Lock the paradigm at Stage 0; never force dense point-clouds or destructive `DECIMATE COLLAPSE` onto Hero assets:

| Asset Class | Paradigm | Hard Craft Parameters | Reject Anti-Pattern |
|---|---|---|---|
| **Organic Curves, Footwear, Hero Props** | Sparse Quad SubD Cage (`200–1,200` cage quads) + B-spline/Bezier ribs | SubSurf Lv 2–3; contour edge loops; `0.3–1.5 mm` micro-bevels | Raw dense tris, curved-silhouette boolean soup, razor `0.0 mm` edges |
| **Hard-Surface, Arch, Mechanical** | Blender 5.x GeoNodes (OpenVDB/SDF/Bundles), modular kits, weighted normals, CAD | Chamfer `0.5–3.0 mm`; 45-deg face-weighted normals; extend Boolean cutters `+10 mm` past tangent cylinders | Unbeveled 90-deg boxes, coplanar slivers, flat-deviation check on curved vaults |
| **Garments & Soft Fabrics** | 2D flat sewing patterns + darts -> Blender Cloth Sewing (`scale_length=1.0`) | World-X side-seam pairing (`abs(x_a-x_b)<0.08 m`); flip back winding + mirror `u=1-u`; `Hem_Horsehair` bend group | Rigid cone liners flattening drapes; `Solidify` on thin silk/organza |
| **Digital Humans & Characters (`P0`/`P3`)** | **Canonical Base Mesh** (DAZ G9/VRM/VRoid/MetaHuman/studio `.blend/.fbx`, read-only copy) -> proportion fit + curve hair + sewn outfit; OR **Multi-View Image-to-3D** -> quad retopo | Zero hardcoded IDs/skin tints/world-Z; real height (`1.55–1.85 m`); real eye sockets/nose/lips/5-finger hands | **NEVER** synthesize Hero human/anime heads, faces, hands, or bodies from raw Python `bmesh` math primitives/lofts (egg-heads, ball-joint dolls, broomstick hair); un-retopo sculpt decimation on faces |
| **Scans / Cliffs / Natural Rocks** | Cross-pol delight -> Nanite dense mesh OR QuadRemesher + 16-bit Disp/Normal | Scale-bar calibrated; watertight underside/ground skirt | Raw scan spikes or baked sunlight in BaseColor |

### Stage 0–1 Modular Character Acquisition, VRAM-Tiered 3D & Retopo Ladder (v3.1)
Code (`bpy`/`bmesh`/GeoNodes) excels at footwear, hard-surface, 2D-pattern cloth sewing, curve hair, rigging, baking, and shaders—**NOT** inventing organic human/anime facial & hand topography from raw math coordinates. Orchestrate via `scripts/forge3d_kit/dag_runner.py` (SHA-256 node cache):
1. **Stage 0.5 — 2D Semantic Part Extraction (`providers/part_extractor.py`)**: For heavily occluded characters, split/inpaint isolated `Bald Head + Eyes`, `Isolated Hair`, `Isolated Outfit`, and `Isolated Boots` via `image-generator` or Tripo Element Extraction before 3D generation or UV projection.
2. **Dynamic Deliverable Router (`templates/*.json`)**:
   - **Riggable / Game Hero (`Track A` / `Track B`)**: Select style-isolated canonical base via `asset_registry.py` (strictly blocking photoreal G9 in petite Track A!) -> generate whole-body anchor & head guide via VRAM-aware `MeshGenerator3D` (**Tier 1**: Cloud `tripo-3d`/`meshy` MCP 0 local VRAM -> **Tier 2**: local 8 GB quantized subprocess exiting before Blender -> **Tier 3**: deterministic 2D ortho contour volume spec) -> run **Mesh-to-Canonical Non-Rigid Wrapping** (`topology_wrapper.py` TPS + BVH Shrinkwrap + Taubin smoothing preserving facial shape keys) -> **G1 Golden Human Checkpoint**.
   - **Static Figure / Footwear / Props**: Image-to-3D direct master -> semantic part split (`PartCrafter`/Tripo) -> **Tiered Retopo Ladder** (`retopo_uv_bridge.py`: Upstream Smart Mesh -> headless **3ds Max 2025 `ReForm` via `3dsmaxbatch.exe`** -> **Blender 5.3 `Quadriflow` + `SLIM UV` + 2-pass zero-area self-heal**) -> Dual-Layer Delighting (`texture_delight_proj.py`).
3. **Hard Stop & Ask**: If neither a style-matched Base Mesh in `asset_registry.json` nor a 3D backend exists, **STOP at Stage 0** and ask the user (never silently emit a primitive doll unless `P4_Greybox_Draft` is approved).

### Universal Studio Craft Laws
- **Zero Razor `0.0 mm` Edges**: Every real edge needs a `0.3–3.0 mm` bevel/chamfer/weighted normal to catch physical rim highlights.
- **Interlocking Shell Overlap (Skirt Rule)**: Rigid/semi-rigid junctions (heel counter over seat, cuffs, armor trims, linings, wall moldings) MUST telescope/overlap `3–8 mm` with the inner shell recessed behind the outer lip to prevent light leaks.
- **Bezier Convex-Hull Compensation**: Quartic 5-point Bezier midpoint weight is `3/8 = 0.375` (curve sits strictly inside control hull). Bias strap/arch control heights upward and assert `+5–8 mm` measured `z_max` clearance over forms.
- **Rigid Grounding & Studio Floors**: Never clamp local vertices to `z=0` (collapses edge rings); translate rigidly (`v.co.z -= min_z`). On circular studio floor disks (`z < 0.02 m`), set `f.smooth = False` and `normal.z > 0` to eliminate dark pole rings.
- **Composite Curves & Weighted Normals**: Apply `GeometryNodeReverseCurve` on open `CurveArc(0->pi)` before joining straight legs. Filter planar Weighted Normal checks strictly to flat polygons (`not p.use_smooth`).

## 2. Multi-View Silhouette & Profile Topology Budgets
Consume every orthographic axis (`side`, `front/rear`, `top`, `3/4`):
- **`P0_Hero_SubD_Char`**: Primary ortho **Pixel IoU >= 0.90**, Mean/P95 contour error **<= 2.5%** of length (inspect diff PNG via `read_file`). Reflection Wave/Sine Zebra across `3/4`, `side`, `front`, grazing angles with zero G1/G2 kinks. Quads `>= 99%` SubD (`>= 90%` general hero), `0` N-gons, `0` `>2`-nm edges, `<= 1%` valence `>= 6` poles (`0%` on glossy/deforming zones).
- **`P1_Nanite_Env_Scan`**: Dense triangulated Nanite allowed; `0` zero-area tris, `0` inverted shells, clean ground skirts.
- **`P2_Foliage_Translucent_VFX`**: Tight alpha cutout silhouettes (`<= 25%` wasted empty alpha pixels per card).
- **`P3_Stylized_Anime_NPR`**: Clean face/silhouette quad loops for smooth inverted-hull normals; isolate hard seams from transferred smooth normals.

## 3. Cage/LP Split, Thin-Cloth Law, UV/UDIM & Texel Density
1. **Two Explicit Collections**: Keep `Cage_Editable` (live `Subsurf`/`GeoNodes`) strictly separate from `LP_Baked_Export` (frozen LOD0, clean `[0,1]` atlas or UDIM `1001+`; single-slot `Slot 0` BodySkin for seamless garment/stocking projection).
2. **Thin Cloth = Single-Layer Manifold + Two-Sided**: NEVER apply `Solidify` to silk, organza, lace, or ribbons (`~47%` flipped inner UVs, `~6%` zero-area rim UVs, `2×` Alembic size, UE5 Z-fighting). Use single-layer manifold + `two_sided=True` -> **`0.0%` zero-area, `0.0%` flipped**.
3. **Pre-Join UV Normalization, Texel Density & Dilation**:
   - Rename `mesh.uv_layers[0].name = "UVMap"` on EVERY object BEFORE `join()` (prevents localized `"UV贴图"` zero-UV wipes).
   - **Texel Density**: FP/Hero Prop/Face `10.24–20.48 px/cm`; TP Character/Arch `5.12–10.24 px/cm`; Vista/Terrain `1.28–2.56 px/cm` (`+/- 15%` max variance across adjacent shells).
   - **Mipmap Dilation Padding**: `>= 8 px` (1K), `>= 16 px` (2K), `>= 32 px` (4K), `>= 64 px` (8K).
   - **UV Gate**: `0.0%` zero-area faces (2-pass self-heal if `abs(area)<1e-10`; for closed GN cylinders unwrap `phi_v - phi_f in [-0.5, 0.5]` in `CORNER` via `GeometryNodeFieldOnDomain(domain='FACE')`), `<= 0.1%` flipped (offset intentional mirrored islands `+1.0 U` pre-bake), `aniso_stretch_p95 <= 1.50`.
   - **MikkTSpace Pre-Bake Triangulation**: Triangulate via `quad_method="SHORTEST_DIAGONAL"`, `keep_custom_normals=True` so DCC and UE5 share identical tangent splits.

## 4. Cycles PBR Baking, Anti-Context Reset & Reference Material Parity
- **Baking Hygiene**: GPU fallback `OPTIX -> CUDA/HIP -> CPU`. Bake `BaseColor`/`Roughness`/`Metallic`/`Coat` ray-free via `EMIT` (`use_selected_to_active=False`) from preserved semantic slots; isolate per-part `16-bit` Tangent Normal (`GL +Y` Blender/glTF vs `DX -Y` UE5, `>= 64 SPP`, denoised) and `16-bit` AO (`>= 128 SPP`, denoised; cap ray distance in cavities). Write PNGs directly from float32 `img.pixels` (or restore `view_transform='Standard'` after `'Raw'`).
- **Anti-Context-Contamination Reset Matrix (Mandatory on Asset-Family Switch)**:

| Asset Family | Key Emitter | ACES 2.0 / AgX | `Coat` | Roughness | Critical Guard |
|---|---|---|---|---|---|
| **Lacquer / Patent / Auto / Metal** | Narrow strip (`0.4–1.0 m`) | AgX `Med High` / ACES 2.0 | `0.8–1.0` / `0.0` | `0.04–0.28` | Crisp dual-lobe + negative fill |
| **Silk / Velvet / Wool / Cloth** | Giant softbox (`2.5–3.5 m`) | AgX `Base` / `Med Low` | **`0.0`** | **`0.42–0.85`** | Sheen + UE5 Linear Fuzz `0.018–0.032` |
| **Human Skin / Organics** | Large soft key (`1.8–3.0 m`) | AgX `Base` / `Med Low` | `0.0` / `0.15` wet | `0.28–0.52` | Dual-lobe pore + multi-bounce SSS |
| **Glass / Gems / Liquids** | Crisp area + dark cards | AgX `Base` / `Med High` | `0.0` | `0.01–0.08` | Beer-Lambert volume; Nanite OFF |
| **2D / Stylized / Anime NPR** | Directional cel + rim | `Standard` / `AgX Base` | `0.0` | Stepped/ILM | Use [2d-and-stylized-art.md](./2d-and-stylized-art.md) |

- **Reference Material Parity Gate (Stage 4 Full-Frame `high` Inspection)**:
  Compare beauty renders side-by-side vs Stage 0 references via `read_file` (`MediaResolution: "high"`), verifying ALL 4:
  1. **Highlight Width & Softness**: Broad creamy sheen on silk/skin vs sharp ribbon on patent/metal—reject "black PVC/latex" glare on textiles or waxy shine on skin.
  2. **Shadow Depth & Microfiber/SSS**: Readable form with subtle grazing sheen or warm skin scatter—no crushed `#000` silhouettes or gray linear-Fuzz washout.
  3. **Fold Frequency & Tension**: Natural gravity drapes with plausible pinch/tension; zero rigid-cone flattening.
  4. **Light Wrap & Engine Guard**: Harmonious fill/rim wrap; assert `nanite_settings.enabled = False` on any static mesh with `BLEND_TRANSLUCENT` slots; pass [visual_asset_preflight.py](../scripts/visual_asset_preflight.py).
