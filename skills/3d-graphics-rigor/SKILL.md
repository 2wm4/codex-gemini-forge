---
name: 3d-graphics-rigor
description: Engineering rigor for 3D rendering code, Three.js/WebGL/WebGPU, GLSL/WGSL shaders, procedural fabric optics, cloth/physics simulation, and UE5 engine algorithms. Load when implementing, debugging, or verifying 3D math, shaders, physics, or code-driven animations; use aaa-3d-art-lookdev for Blender/UE5 asset modeling, topology, UV, baking, and lookdev.
---

# 3D Graphics, Shaders, Physics & Engine Rigor (v2.1)

Apply when writing, refactoring, or debugging 3D rendering, GLSL/WGSL/HLSL shaders, cloth/physics solvers, procedural geometry, or engine algorithms (Three.js, WebGL2/WebGPU, Blender Python, UE5 C++/HLSL).

## 1. Anti-Fake & Physical Fidelity Mandate
- Combine grounded physics, watertight topology, and coherent composition.
- Reject visual cheats masking broken math: no 2D warp substitutes for 3D deformation, no unphysical lighting hacks, and no silent clamps hiding exploding solvers.

## 2. Mandatory Invariant Checklist (Verify Before Tuning)
1. **Coordinates & Physics Scale**: Lock handedness (Three.js/glTF RH Y-up, Blender RH Z-up, UE5 LH Z-up), winding, and units (m/cm, rad/deg). Blender Cloth (`BKE_cloth.cc`), Force Fields, and Cycles solve in **meters (`scale_length=1.0`)**—`0.01` scales gravity/collisions `100×`! Convert on export (FBX `apply_unit_scale=True`, Alembic `global_scale=100.0`). Never guess axis signs or paths: derive `(x_sign, y_sign)` from a landmark bbox (`get_bounding_box()`/`get_actor_bounds()`) and query real paths via `list_assets()` + `assert asset is not None`.
2. **Transforms & TBN**: Transform normals via `transpose(inverse(mat3(M)))` under non-uniform scale; verify MikkTSpace TBN (`+Y` GL vs `-Y` DX), re-orthogonalize, and re-normalize after interpolation.
3. **Color Space & Radiometry**: Keep lighting, BRDF, transmission, and fabric optics **Linear**; apply sRGB/OCIO at display output only. Enforce energy conservation & grazing Fresnel. Legacy `scale_length=0.01` attenuates Cycles inverse-square lights `10,000×` (`×10,000` watts, divide back for UE5 Lumens); UE5 `ExtendDefaultLuminanceRange=True` uses **EV100** (`6.8–7.6` indoor `250–450 lux`, never `1.0`).
4. **Numerical & Solver Stability**: Guard divisions, `pow(neg, x)`, `sqrt(neg)`, `acos` out-of-`[-1,1]`, and zero-length vectors against `NaN`/`Inf`. Enforce deterministic `dt` clamping, XPBD/Verlet/implicit substep convergence, and rest-state zero drift.
5. **GPU Lifecycle**: Dispose dynamic geometries, materials, textures, buffers, and FBOs; zero per-frame heap allocations in hot loops.

## 3. Root-Cause Debugging & Verification (L2 + Selective L3)
- **Isolate & Derive**: Trace defects to geometry/UV, CPU sim, buffer upload, shader math, or tonemap; derive analytically before tuning; keep pure math decoupled from WebGL/UI glue.
- **L2 (Always)**: Run typecheck/build + deterministic tests (angles `0°/45°/89.9°`, rest-pose drift `== 0`, symmetry, conservation, `0` `NaN`/`Inf`).
- **L3 (Selective)**: Invoke `browser` ONLY when rendered visuals, shaders, or motion materially change (verify zero WebGL/console errors + coherent motion).

## 4. On-Demand Reference Packs (0-Token Until Loaded)
| Domain | Contents | Reference Pack |
| :--- | :--- | :--- |
| **Material, Fabric & Substrate Optics** | Anti-plastic bounds, 6-family textile BRDF, UE5 `MSM_CLOTH` linear `FuzzColor`, UE 5.5/5.6 Substrate slabs, OpenPBR/MaterialX, skin/eye/hair/glass/metal | [fabric-and-material-optics.md](./references/fabric-and-material-optics.md) |
| **Shaders, TBN, WebGPU & Solvers** | Handedness/TBN matrix, GLSL/WGSL/HLSL `fp16`/NaN/energy traps, UE5 `SM6`/`SAMPLERTYPE_MASKS`, XPBD/Verlet/Chaos stability, L2 test contract | [realtime-shaders-and-solvers.md](./references/realtime-shaders-and-solvers.md) |
| **Real-Time GPU Pipeline & ReSTIR** | Frame-graph aliasing, DX12 Work Graphs & Enhanced Barriers, Vulkan 1.4, WebGPU, Hi-Z/Meshlets/VisBuf, ReSTIR DI/GI/PT, Froxels, SVGF/NRD, OIT & 60 FPS budgets | [realtime-gpu-architecture.md](./references/realtime-gpu-architecture.md) |
| **UE 5.5–5.8 Rendering Internals** | C++ RDG (`FRDGBuilder`/`FSceneViewExtensionBase`), VSM pool/WPO/`BoxCull` invalidation, Lumen/MegaLights coupling, TSR velocity/anti-shimmer, GPU profiling | [ue5-rendering-pipeline-internals.md](./references/ue5-rendering-pipeline-internals.md) |
| **Offline Path Tracing & EXR AOV** | Cycles 5.x OpenPGL/Light Tree, LPE & AOV Beauty energy equations, OpenEXR 16f/32f/Cryptomatte/Deep EXR, premult linear comp, UE5 MRG | [offline-pathtracing-aov-compositing.md](./references/offline-pathtracing-aov-compositing.md) |

> **Audit CLI**: `python scripts/render_pipeline_audit.py --mode realtime|offline|all [--exr <file>|--aov <json>|--profile <log|json>|--config <json>|--motion-vector <json>] [--self-test]`
