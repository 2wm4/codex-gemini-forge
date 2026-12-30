---
name: aaa-3d-art-lookdev
description: Full-scale AAA 3D & 2D/NPR visual protocol: modeling, topology, UV/UDIM, 16-bit baking, lookdev, Groom/facial/cloth, rigging/animation, lighting/ACES 2.0/AgX, ArchViz/vehicles/nature/cosmos, UE 5.5-5.8 (Substrate/MegaLights+Legacy), Blender 5.x MCP, USD/MaterialX & 5-profile gates. Code -> 3d-graphics-rigor; APIs -> doc-sniffer.
---

# AAA 3D & 2D Visual Production Protocol (v6.0 — Universal Neuro-Symbolic & 5-Lane Fusion)

## 0. Archetype Profile Gate & Track Isolation (Pick ONE)
- `P0_Hero_SubD_Char` (**Track B — Photoreal PBR**): DAZ G9/MetaHuman, Groom/cloth, creatures, vehicles/gems, food/props (`CYCLES` AgX/ACES 2.0 + EXR AOV -> UE 5.5-5.8 Substrate/Lumen).
- `P1_Nanite_Env_Scan`: Arch/ArchViz, Trim/Decal, scans, terrain/oceans, planets (tris OK; delight/LWC/HLOD).
- `P2_Foliage_Translucent_VFX`: Foliage, cards, glass, Niagara, clouds/nebulae/quantum (Nanite OFF translucent).
- `P3_Stylized_Anime_NPR` (**Track A — Anime Cel NPR**): Canonical 5.5-6.5h Bare Anime Base + Smart Hybrid Hair (`canonical` + `curve_groom`) + `artist_hands` (Mask-Extract / Blender Cloth `LINEAR` / Geodesic Sculpt) + `BLENDER_EEVEE` 16-bit FaceSDF / Real BVH 4-Ch LightMap / Multi-Row Ramp / `GN_AnimeOutline` -> UE 5.5-5.8 Cel Contract. **NEVER cross-contaminate Track A with photoreal G9 or PBR ambient wash.**
- `P4_Greybox_Draft`: Blockouts/fixes (affected stage + P0). Refs: user -> `doc-sniffer`/`search_web` -> orthos.

## 1. Universal P0 Red Lines, L3 Neuro-Symbolic Motor Cortex & 5-Lane Action-Space
1. **Universal L3 Neuro-Symbolic Layer (`forge3d_kit/universal_l3/`, Topology-Agnostic `[-0.80, +0.80]^3`)**:
   - **Cerebrum + Trained Neural Cerebellum + Critic**: Pair VLM art direction with `Uni3DCerebellumNet` (tri-plane pixel-aligned $5^3$ cubic B-Spline SVF + $S=6$ RK2, provably $\det D\Phi > 0$) + `Uni3DCriticNet` Best-of-$N$ with **Monotone Trust-Region Anchor** (Candidate 0 = unmodified zero-shot neural prediction -> non-destructive Shape Key injection across characters, Class-A vehicles, architecture, creatures, and props).
   - **3-Tier Auto-Fallback (`detect_l3_runtime()`)**: `Tier1_neural_hybrid_cuda` -> `Tier2_pure_cuda_diffeo` -> `Tier3_v5_blender_fallback` (zero crash when PyTorch/CUDA is absent).
   - **Augmented Eyes + RLVR Flywheel**: Always verify hero likeness/curves with **1:1 Canonical PureRef 50% Overlay** + `4x` ROI closeups (`concept_sheet_prep.py`); record counterfactual/human `Ctrl+Z` branches via `blender_artist_gym.py` into `RLVR/Dr.GRPO` JSONL + `Episodic3DMemory`.
2. **5-Lane Action-Space Law (Zero Trig-Loft Clothes, Fail-Closed Lane 2)**:
   - **Lane 1 (Canonical Base)**: Vetted VRoid/DAZ/MetaHuman bare bases + Smart Hybrid Hair (`canonical` + `curve_groom` braids/hairpins).
   - **Lane 2 (Complex Freeform Organics/Carvings — Fail-Closed)**: Pluggable Cloud Tripo/Meshy OR isolated 8 GB open-source single-view (`TripoSG`/standalone `hy3dgen`) + local 3ds Max ReForm. **`fallback_2d_ortho_loft` & ComfyUI `Hunyuan3D-2mv-turbo` (shell-split) are PERMANENTLY BLOCKED.**
   - **Lane 3 (Human-Brain `artist_hands` Garments & Sculpting)**: NEVER hand-code garment vertex math (`sin(k*ang)` / `build_grid_mesh`) or world-space `Z` literals. Use `forge3d_kit/artist_hands/`: `LandmarkDB` (24 BVH anchors) -> `mask_extract_garment` (`bisect_plane` first!) & `sew_and_drape_garment` (`bending_model='LINEAR'` for sharp Z-pleats) -> Geodesic 3D Sculpt & native `LATTICE` FFD.
   - **Lane 4 (Parametric CAD/GeoNodes)**: ONLY for ArchViz, mechanical hard-surface, and structural props.
   - **Lane 5 (Lookdev/Rigging/UE5)**: Bake A-Pose as true `Armature` Rest Pose (`armature_apply`, preserving Face shape keys) BEFORE `DataTransfer` weights! Use real 16-bit JFA `Face_SDF`, real BVH 4-Ch `LightMap`, 8-Row `Ramp`, Head-Local Angel Ring (ZERO world `Position.Z`), and welded smooth-normal `GN_AnimeOutline`.
3. **Clay-First Truth Serum & Anti-Metric-Theater Gate**: Pass **Stage 1–3 ZBrush Clay + 1:1 PureRef 50% Overlay** BEFORE cel/PBR shaders. **`cv2.Canny` inner-line gating is RETIRED.** Enforce 6 v5 invariants (`visual_qa_gate.py --v5-audit`) AND universal L3 diffeomorphic gate (`--v6-l3-audit`: `flipped_faces == 0`, `nan_count == 0`, `min_det_J > 0`).
4. **MCP/UE5, Unit-Scale, Color & Circuit Breaker**: No `read_factory_settings()` in live MCP; save via `libraries.write(...,compress=True)`. Cloth/Cycles/USD in **`1.0 m`** (`scale_length=1.0`); UE5 cm on FBX export (`apply_unit_scale=True`). Data maps = Linear (`TC_MASKS`); Hero Normal/Disp/SDF/AO = `16-bit`/EXR. Iterate `2x2` (`medium`/`low`); `high` strictly for Parity & Final Sign-off. `>=4` failed edits -> STOP & switch paradigm.

## 2. Two-Tier Reference Router (0-Token Until Loaded)

### Tier A: Core Pipeline
- [Model/UV/Bake](references/modeling-and-lookdev.md): 5-Lane Fusion, Stage 0.5, SubD/sewing, Max ReForm/Blender UV, 16-bit bake
- [Groom/Facial](references/character-groom-and-facial.md): Groom 6-attr/Cards, 5-zone skin, 4-part eye, FACS, Mutable
- [Rig/Cloth/Abc](references/rigging-and-animation.md): `SKEL_UE5_F`/heels, Rest-Pose `armature_apply`, Cloth `LINEAR`, AnimNext
- [Env/VFX/Scans](references/environment-vfx-and-scans.md): Trim/RVT/HLOD, UE 5.7-5.8 Nanite Foliage, Niagara, 3DGS
- [Light/Color/QA](references/lighting-camera-and-post.md): Substrate<->`MSM_*`, MegaLights, EV100, ACES 2.0/AgX
- [2D/Anime/NPR](references/2d-and-stylized-art.md): Track A v6.0 Neuro-Symbolic + `artist_hands` (LandmarkDB, Cloth `LINEAR`, FaceSDF, `GN_AnimeOutline`)
- [5-Profile Gates](references/validation-gates-and-preflight.md): 5-profile matrix, G1/G2/G3 telemetry, v5 + v6 L3 automated gates

### Tier B: Specialty Catalogs (ONLY For That Subject)
- [Food/ArchViz](references/catalogs/props-food-furniture-archviz.md): Food SSS/glaze, grain, ArchViz, meniscus
- [Vehicles/Gems](references/catalogs/vehicles-machinery-jewelry.md): Class-A G2, flake, gaps, heat-tint, gem fire
- [Creatures/Earth](references/catalogs/creatures-nature-earth.md): Dual fur, feathers, erosion/lava, oceans/clouds
- [Cosmos/Quantum](references/catalogs/cosmos-quantum-primordial.md): LWC, planets/nebulae/BH, quantum/pre-cosmic

> **CLI**: `python scripts/visual_asset_preflight.py --profile <P0..P4> --target <path>` (`--tier`, `--self-test`); **Kit**: `scripts/forge3d_kit/` (`universal_l3/{diffeo_field,ortho_raster_cuda,models_cerebellum_critic,cuda_polish_solver,blender_artist_gym,concept_sheet_prep,solve_universal_mesh_cli}.py`, `artist_hands/`, `providers/mesh_gen.py`, `visual_qa_gate.py`, `dag_runner.py`, `asset_registry.py`, `ue5_contract_export.py`).
> **Delegates**: Shaders/XPBD, DX12/Vulkan/WebGPU/UE5 RDG-VSM-TSR Profiling -> `3d-graphics-rigor`; Blender 4-5.3/Max/DAZ/UE 5.5-5.8 APIs -> `doc-sniffer`.
