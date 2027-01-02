---
name: aaa-3d-art-lookdev
description: Full-scale AAA 3D & 2D/NPR visual protocol: modeling, topology, UV/UDIM, 16-bit baking, lookdev, Groom/facial/cloth, rigging/animation, lighting/ACES 2.0/AgX, ArchViz/vehicles/nature/cosmos, UE 5.5-5.8 (Substrate/MegaLights+Legacy), Blender 5.x MCP, USD/MaterialX & 5-profile gates. Code -> 3d-graphics-rigor; APIs -> doc-sniffer.
---

# AAA 3D & 2D Visual Production Protocol (v7.6 — Phase A+B + Fused Blender 5.3 Headless Tool Harness)

## 0. Archetype Profile Gate & Track Isolation (Pick ONE)
- `P0_Hero_SubD_Char` (**Track B — Photoreal PBR / Hard-Surface Mecha**): DAZ G9/MetaHuman, Groom/cloth, creatures, vehicles/gems, food/props, humanoid robots (`CYCLES` AgX/ACES 2.0 + EXR AOV -> UE 5.5-5.8 Substrate/Lumen).
- `P1_Nanite_Env_Scan`: Arch/ArchViz, Trim/Decal, scans, terrain/oceans, planets (tris OK; delight/LWC/HLOD).
- `P2_Foliage_Translucent_VFX`: Foliage, cards, glass, Niagara, clouds/nebulae/quantum (Nanite OFF translucent).
- `P3_Stylized_Anime_NPR` (**Track A — Anime Cel NPR**): Canonical 5.5-6.5h Bare Anime Base (60-BS animation face + articulated hands/legs + custom vertex normals + clean native UV paint, NO lumpy clay face!) + Curve Hair Ribbons (`curve_groom`) + `artist_hands` + `BLENDER_EEVEE` 16-bit FaceSDF / Real BVH 4-Ch LightMap / Multi-Row Ramp / weighted `GN_AnimeOutline` -> UE 5.5-5.8 Cel Contract. **NEVER cross-contaminate Track A with photoreal G9 or PBR ambient wash.**
- `P4_Greybox_Draft`: Blockouts/fixes (affected stage + P0). Refs: user -> `doc-sniffer`/`search_web` -> orthos.

## 1. Universal P0 Red Lines, Track-Routed Modeling & Anti-Metric-Theater Gates
1. **Track-Routed Geometry Paradigm (ZERO "High-Poly Everything" or Superellipse Balloons)**:
   - **Hard-Surface Mecha / Robotics / Industrial (`hard_surface_kit.py` + `providers/hy3d21_local.py`)**: **BAN global `SubSurf Lv2` over superellipse tubes** (melts armor into "kid robot" balloons). For complex compound organic-mecha sculpture curves, invoke **Phase B local 8 GB open-source `Hunyuan3D 2.1` (`hy3d21_local.py`, native FP16 + `LOWVRAM` + `reserve_vram=1.5`, `octree=384`, `~5.6 GB` VRAM; NEVER FP8 `addmm_cuda`!)** for base macro sculpt, then apply AAA quad retopo + hard-surface kitbashing/grafting + `WeightedNormal` + `mirror_mesh_clean()` + `assert_rig_weights_clean()`. **BAN running `QuadriFlow` directly on `>45k`-face meshes** (single-threaded hang; use `<10s` decimate/voxel or 3ds Max ReForm).
   - **Garments & Class-A Curves**: Garments require **true oversized 2D bias-cut patterns** (+35–50% excess fabric for real gravity cowl drapes/fluffy bows) via `artist_hands` (`LandmarkDB` + Cloth `LINEAR`, ZERO trig-loft vertex math); footwear/vehicles use sparse quad SubD cages (`uv_smooth='PRESERVE_CORNERS'` on closed beveled SubD; `'NONE'` on open flat cloth).
   - **Stylized Anime & Texture Anti-Mosaic Rule**: **BAN slicing diagonal bangs/outfits from isotropic square-grid clay shells + raw `Solidify` outline** (creates staircase zigzag ghosting) and **BAN raw low-res (`<1024px`) 2D RGB camera projection onto approximate clay meshes** (causes blur, Z-buffer mosaic, and ink-bleed smears). Use geometry-aligned multi-view neural texturing (`Hunyuan3D-Paint` / `MV-Adapter` + delighting + 4K upscale) or native 2K/4K clean UV painting on artist-authored continuous UVs. (`fallback_2d_ortho_loft` & `Hunyuan3D-2mv-turbo` PERMANENTLY BLOCKED).
2. **Universal L3 Neuro-Symbolic Layer (`forge3d_kit/universal_l3/`)**:
   - **Stage-1 Macro Proportion Wrapper Only (63 ms)**: `Uni3DCerebellumNet` ($5^3$ cubic B-Spline SVF + $S=6$ RK2, $\det D\Phi > 0$) + `Uni3DCriticNet` Best-of-$N$ (Candidate 0 anchor + 4th-view Back regression guard + `prepare_128_target_from_masks()`). 3-Tier auto-fallback (`Tier1 -> Tier2 -> Tier3`). Do NOT expect $5^3$ low-freq FFD to sculpt high-freq bevels/panel cutouts.
3. **Single-Gamma 4K Bake Parity & Studio Optical LookDev**:
   - Disable `scene.cycles.use_denoising` during `>=4K` GPU baking (`configure_gpu_bake_safe()` prevents 8 GB VRAM stalls). Encode BaseColor with `linear_to_srgb_u8()` ONCE and enforce **`compute_cage_vs_baked_parity()` (`MAE <= 0.02`, `p95 <= 0.08`)** so baked LP never ships grey-blue/washed-out.
   - Photoreal white studio renders MUST split `Light Path -> Is Camera Ray` (pure `#FFFFFF` camera BG + dark negative-fill reflection cards); silk uses soft `Sheen` + warp-aligned `Anisotropic` (never glossy PVC latex highlights).
4. **Stage 4 Information-Isolated Blind Art Director Gate (Anti-Metric-Theater)**:
   - Pass **Clay + 1:1 PureRef 50% Overlay + `4×` Ref-vs-Render ROI Crop Sheet (`compose_4x_roi_audit_sheet()`)**. **`cv2.Canny` inner-line gating is RETIRED.**
   - Before final sign-off on Hero P0/P3 assets, invoke **1 fresh code-blind Adversarial Art Director subagent** (ZERO code / ZERO IoU exposure; reads ONLY `macro` + `4×` ROI + `3/4 hero/pose` sheets at `high`) — require **`>= 80%` visual likeness & `0 P0` defects** (`visual_qa_gate.py --v5-audit` / `--v6-l3-audit`).
5. **MCP/UE5, Unit-Scale, Module Cap & Circuit Breaker**:
   - No `read_factory_settings()` in live MCP; save via `libraries.write(...,compress=True)`. Blender `1.0 m` (`scale_length=1.0`); UE5 cm on FBX (`apply_unit_scale=True`). `me.materials.clear()` resets `material_index` (preserve indices!). Split complex scripts to `<=300` lines/module; iterate `2x2` (`medium`, draft `<=90s`); `high` strictly for Parity & Final Sign-off. `>=4` failed edits -> STOP & escalate.

## 2. Two-Tier Reference Router (0-Token Until Loaded)

### Tier A: Core Pipeline
- [Model/UV/Bake](references/modeling-and-lookdev.md): Track-routed mid-poly/SubD/sewing, Max ReForm/SLIM UV, single-gamma 16-bit/4K bake
- [Groom/Facial](references/character-groom-and-facial.md): Groom 6-attr/Cards, 5-zone skin, 4-part eye, FACS, Mutable
- [Rig/Cloth/Abc](references/rigging-and-animation.md): `SKEL_UE5_F`/heels, Rest-Pose `armature_apply`, Cloth `LINEAR`, AnimNext
- [Env/VFX/Scans](references/environment-vfx-and-scans.md): Trim/RVT/HLOD, UE 5.7-5.8 Nanite Foliage, Niagara, 3DGS
- [Light/Color/QA](references/lighting-camera-and-post.md): `Light Path` studio negative-fill, Substrate<->`MSM_*`, MegaLights, ACES 2.0/AgX
- [2D/Anime/NPR](references/2d-and-stylized-art.md): Track A Direct Low/Mid-Poly + Custom Vertex Normals + `artist_hands` + FaceSDF + `GN_AnimeOutline`
- [5-Profile Gates](references/validation-gates-and-preflight.md): 5-profile matrix, Cage-vs-Baked parity, Blind Art Director 4x ROI, v5/v6/v7 gates
- [Blender 5.x API](references/blender-5x-api-changes.md): Blender 5.2 LTS / 5.3.1 verified API breaking changes & workarounds

### Tier B: Specialty Catalogs (ONLY For That Subject)
- [Food/ArchViz](references/catalogs/props-food-furniture-archviz.md): Food SSS/glaze, grain, ArchViz, meniscus
- [Vehicles/Gems](references/catalogs/vehicles-machinery-jewelry.md): Class-A G2, flake, gaps, heat-tint, gem fire
- [Creatures/Earth](references/catalogs/creatures-nature-earth.md): Dual fur, feathers, erosion/lava, oceans/clouds
- [Cosmos/Quantum](references/catalogs/cosmos-quantum-primordial.md): LWC, planets/nebulae/BH, quantum/pre-cosmic

> **CLI**: `python scripts/visual_asset_preflight.py --profile <P0..P4> --target <path>`; **Fused Blender 5.3 Runner**: `python scripts/forge3d_kit/blender_tools/run_in_blender.py --list` (`toon_setup` smooth outline normals, `groom` hair cards/atlas, `garment` multi-frame poke-through QA, `shapekeys` ARKit audit, `check_export` per-frame vertex parity, `qa_check`, `texel_density`, `uv_pack`, `splat` native 5.3 3DGS, `gn_builder` JSON->GeoNodes, `scene_mood`/`surface_weather`/`precipitation`/`lightning`); **Kit**: `scripts/forge3d_kit/` (`hard_surface_kit.py`, `universal_l3/`, `artist_hands/`, `providers/`, `blender_tools/`, `visual_qa_gate.py`, `dag_runner.py`, `asset_registry.py`, `ue5_contract_export.py`).
> **Delegates**: Shaders/XPBD, DX12/Vulkan/WebGPU/UE5 RDG-VSM-TSR Profiling -> `3d-graphics-rigor`; Blender 4-5.3/Max/DAZ/UE 5.5-5.8 APIs -> `doc-sniffer`.
