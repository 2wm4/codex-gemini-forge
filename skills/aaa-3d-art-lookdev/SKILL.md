---
name: aaa-3d-art-lookdev
description: Full-scale AAA 3D & 2D/NPR visual protocol: modeling, topology, UV/UDIM, 16-bit baking, lookdev, Groom/facial/cloth, rigging/animation, lighting/ACES 2.0/AgX, ArchViz/vehicles/nature/cosmos, UE 5.5-5.8 (Substrate/MegaLights+Legacy), Blender 5.x MCP, USD/MaterialX & 5-profile gates. Code -> 3d-graphics-rigor; APIs -> doc-sniffer.
---

# AAA 3D & 2D Visual Production Protocol (v3.1 — Modular DAG & Forge3D Kit)

## 0. Archetype Profile Gate & Track Isolation (Pick ONE)
- `P0_Hero_SubD_Char` (**Track B — Photoreal PBR**): DAZ G9/MetaHuman, Groom/cloth, creatures, vehicles/gems, food/props (`CYCLES` AgX/ACES 2.0 + EXR AOV -> UE 5.5-5.8 Substrate/Lumen).
- `P1_Nanite_Env_Scan`: Arch/ArchViz, Trim/Decal, scans, terrain/oceans, planets (tris OK; delight/LWC/HLOD).
- `P2_Foliage_Translucent_VFX`: Foliage, cards, glass, Niagara, clouds/nebulae/quantum (Nanite OFF translucent).
- `P3_Stylized_Anime_NPR` (**Track A — Anime Cel NPR**): 5.5-6.5h Anime Base + 4-Layer S-Wave Hair + Cloth Sewing + `BLENDER_EEVEE` Multi-Ramp LUT/FaceSDF/ViewLayer Stencil/GP3+`VC.G` LineArt -> UE 5.5-5.8 Cel Contract. **NEVER cross-contaminate Track A with photoreal G9 or PBR ambient wash.**
- `P4_Greybox_Draft`: Blockouts/fixes (affected stage + P0). Refs: user -> `doc-sniffer`/`search_web` -> orthos.

## 1. Universal P0 Red Lines
1. **MCP/UE5**: No `read_factory_settings()` in live MCP; save live via `libraries.write(...,compress=True)` + restore (CLI Cloth: `wm.save_as_mainfile(compress=True)`). UE5: check `does_asset_exist()` & assert `get_editor_world().get_name()==expected_name` before deleting actors.
2. **Unit-Scale**: Cloth/Cycles/USD in **`1.0 m`** (`scale_length=1.0`, `metersPerUnit=1.0`); UE5 cm on export (FBX `apply_unit_scale=True`, Abc `global_scale=100.0`). `0.01` ONLY for cm rigs (no raw `BKE_cloth`; Cycles `x10,000` W). `<1mm`/`>5km`: `0.1-500 BU` + LWC.
3. **Color/16-bit/Reset**: Data maps = Linear (`TC_MASKS`+`SAMPLERTYPE_MASKS`); Hero Normal/Disp/SDF/AO = `16-bit`/EXR. Reset light size, ACES 2.0/AgX/Standard contrast, `Coat` & roughness on family switch.
4. **G1 Golden Checkpoint, L0/L1/L2 & Motion**: Iterate `2x2` (`medium`/`low`); `high` ONLY for **Stage 4 Parity** & **Stage 6 Sign-off**. Pause ONCE at **G1** (2D overlay proportion/face sign-off) before G2/G3 auto-loop. CLI is L0/L1 (`final_signoff_allowed: false`)—NEVER replaces L2 QA. SHA-256 motion: duplicate frames = **FAIL**.
5. **Split/3DGS/Breaker**: Split `Cage_Editable`/`LP_Baked_Export`. **3DGS** ONLY `>50m` backdrops or mesh extraction. `>=4` failed edits -> STOP & switch paradigm.
6. **Executable Kit & Anti-Primitive-Doll Gate (`scripts/forge3d_kit/`)**: NEVER hand-code Hero human/anime heads, hands, or boilerplate NPR shader/compositor graphs from scratch. Run the declarative DAG (`dag_runner.py` + `templates/{modular_anime_character,aaa_photoreal_character,static_figure_or_prop}.json`) with `asset_registry.py` (strict Track A/B isolation + 8 GB VRAM 3-tier `MeshGenerator3D`), **Stage 0.5 2D Part Extraction** (`image-generator` / Tripo), **Mesh-to-Canonical Non-Rigid Wrapping** (`topology_wrapper.py`), and `visual_qa_gate.py`.

## 2. Two-Tier Reference Router (0-Token Until Loaded)

### Tier A: Core Pipeline
- [Model/UV/Bake](references/modeling-and-lookdev.md): Hybrid 3-Track, Stage 0.5, SubD/sewing, Max ReForm/Blender UV, 16-bit bake
- [Groom/Facial](references/character-groom-and-facial.md): Groom 6-attr/Cards, 5-zone skin, 4-part eye, FACS, Mutable
- [Rig/Cloth/Abc](references/rigging-and-animation.md): `SKEL_UE5_F`/heels, `index_update()`, Cloth/Abc `0.00 mm`, AnimNext
- [Env/VFX/Scans](references/environment-vfx-and-scans.md): Trim/RVT/HLOD, UE 5.7-5.8 Nanite Foliage, Niagara, 3DGS
- [Light/Color/QA](references/lighting-camera-and-post.md): Substrate<->`MSM_*`, MegaLights, EV100, ACES 2.0/AgX
- [2D/Anime/NPR](references/2d-and-stylized-art.md): Track A `forge3d_kit` (DAG, Wrap, S-Wave Hair, Dual Delight, EEVEE/GP3/Stencil)
- [5-Profile Gates](references/validation-gates-and-preflight.md): 5-profile matrix, G1/G2/G3 telemetry, L0/L1/L2 CLI

### Tier B: Specialty Catalogs (ONLY For That Subject)
- [Food/ArchViz](references/catalogs/props-food-furniture-archviz.md): Food SSS/glaze, grain, ArchViz, meniscus
- [Vehicles/Gems](references/catalogs/vehicles-machinery-jewelry.md): Class-A G2, flake, gaps, heat-tint, gem fire
- [Creatures/Earth](references/catalogs/creatures-nature-earth.md): Dual fur, feathers, erosion/lava, oceans/clouds
- [Cosmos/Quantum](references/catalogs/cosmos-quantum-primordial.md): LWC, planets/nebulae/BH, quantum/pre-cosmic

> **CLI**: `python scripts/visual_asset_preflight.py --profile <P0..P4> --target <path>` (`--tier`, `--self-test`); **Kit**: `scripts/forge3d_kit/` (`asset_registry.py`, `dag_runner.py`, `character_blueprint.py`, `topology_wrapper.py`, `anime_hair_groom.py`, `cloth_sewing_sim.py`, `retopo_uv_bridge.py`, `texture_delight_proj.py`, `npr_lookdev_kit.py`, `ue5_contract_export.py`, `visual_qa_gate.py`).
> **Delegates**: Shaders/XPBD, DX12/Vulkan/WebGPU/UE5 RDG-VSM-TSR Profiling & Offline EXR/LPE/Cryptomatte/MRG Comp -> `3d-graphics-rigor`; Blender 4-5.3/Max/DAZ/UE 5.5-5.8 APIs -> `doc-sniffer`.
