---
name: aaa-3d-art-lookdev
description: Full-scale AAA 3D & 2D/NPR visual protocol: modeling, topology, UV/UDIM, 16-bit baking, lookdev, Groom/facial/cloth, rigging/animation, lighting/ACES 2.0/AgX, ArchViz/vehicles/nature/cosmos, UE 5.5-5.8 (Substrate/MegaLights+Legacy), Blender 5.x MCP, USD/MaterialX & 5-profile gates. Code -> 3d-graphics-rigor; APIs -> doc-sniffer.
---

# AAA 3D & 2D Visual Production Protocol (v2.2)

## 0. Archetype Profile Gate (Pick ONE)
- `P0_Hero_SubD_Char`: Chars/Groom/cloth, creatures, vehicles/gems, food/props (Stages 0-6, quad/UV/parity).
- `P1_Nanite_Env_Scan`: Arch/ArchViz, Trim/Decal, scans, terrain/oceans, planets (tris OK; delight/LWC/HLOD).
- `P2_Foliage_Translucent_VFX`: Foliage, cards, glass, Niagara, clouds/nebulae/quantum (Nanite OFF translucent).
- `P3_Stylized_Anime_NPR`: Anime 3D, painterly, GP3, 2D/UI/Live2D/Spine (ILM/VC/UV2/SDF or 2D value-first).
- `P4_Greybox_Draft`: Blockouts/fixes (affected stage + P0). Refs: user -> `doc-sniffer`/`search_web` -> orthos.

## 1. Universal P0 Red Lines
1. **MCP/UE5**: No `read_factory_settings()` in live MCP; save live via `libraries.write(...,compress=True)` + restore (CLI Cloth: `wm.save_as_mainfile(compress=True)`). UE5: check `does_asset_exist()` & assert `get_editor_world().get_name()==expected_name` before deleting actors (blocks `new_level()->False` overwrite).
2. **Unit-Scale**: Cloth/Cycles/USD in **`1.0 m`** (`scale_length=1.0`, `metersPerUnit=1.0`); UE5 cm on export (FBX `apply_unit_scale=True`, Abc `global_scale=100.0`). `0.01` ONLY for cm rigs (no raw `BKE_cloth`; Cycles `x10,000` W). `<1mm`/`>5km`: `0.1-500 BU` + LWC.
3. **Color/16-bit/Reset**: Data maps = Linear (`TC_MASKS`+`SAMPLERTYPE_MASKS`); Hero Normal/Disp/SDF/AO = `16-bit`/EXR. Reset light size, ACES 2.0/AgX contrast, `Coat` & roughness on family switch.
4. **L0/L1/L2 & Motion**: Iterate `2x2` (`medium`/`low`); `high` ONLY for **Stage 4 Parity** & **Stage 6 Sign-off**. CLI is L0/L1 (`final_signoff_allowed: false`)—NEVER replaces L2 QA. SHA-256 motion: duplicate frames = **FAIL**.
5. **Split/3DGS/Breaker**: Split `Cage_Editable`/`LP_Baked_Export`. **3DGS** ONLY `>50m` backdrops or mesh extraction. `>=4` failed edits -> STOP & switch paradigm.

## 2. Two-Tier Reference Router (0-Token Until Loaded)

### Tier A: Core Pipeline
- [Model/UV/Bake](references/modeling-and-lookdev.md): SubD/sewing/GN, `UVMap`, thin cloth, 16-bit bake, Parity
- [Groom/Facial](references/character-groom-and-facial.md): Groom 6-attr/Cards, 5-zone skin, 4-part eye, FACS, Mutable
- [Rig/Cloth/Abc](references/rigging-and-animation.md): `SKEL_UE5_F`/heels, `index_update()`, Cloth/Abc `0.00 mm`, AnimNext
- [Env/VFX/Scans](references/environment-vfx-and-scans.md): Trim/RVT/HLOD, UE 5.7-5.8 Nanite Foliage, Niagara, 3DGS
- [Light/Color/QA](references/lighting-camera-and-post.md): Substrate<->`MSM_*`, MegaLights, EV100, ACES 2.0/AgX
- [2D/Anime/NPR](references/2d-and-stylized-art.md): Anime (ILM/VC/UV2/SDF/Stencil), Painterly/GP3, 2D/UI/Spine
- [5-Profile Gates](references/validation-gates-and-preflight.md): 5-profile matrix, L0/L1/L2 rules, CLI

### Tier B: Specialty Catalogs (ONLY For That Subject)
- [Food/ArchViz](references/catalogs/props-food-furniture-archviz.md): Food SSS/glaze, grain, ArchViz, meniscus
- [Vehicles/Gems](references/catalogs/vehicles-machinery-jewelry.md): Class-A G2, flake, gaps, heat-tint, gem fire
- [Creatures/Earth](references/catalogs/creatures-nature-earth.md): Dual fur, feathers, erosion/lava, oceans/clouds
- [Cosmos/Quantum](references/catalogs/cosmos-quantum-primordial.md): LWC, planets/nebulae/BH, quantum/pre-cosmic

> **CLI**: `python scripts/visual_asset_preflight.py --profile <P0..P4> --target <path>` (`--tier`, `--self-test`).
> **Delegates**: Shaders/XPBD, DX12/Vulkan/WebGPU/UE5 RDG-VSM-TSR Profiling & Offline EXR/LPE/Cryptomatte/MRG Comp -> `3d-graphics-rigor`; Blender 4-5.3/Max/DAZ/UE 5.5-5.8 APIs -> `doc-sniffer`.
