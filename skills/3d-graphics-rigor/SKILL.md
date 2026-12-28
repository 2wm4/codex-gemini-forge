---
name: 3d-graphics-rigor
description: Engineering rigor for 3D rendering code, Three.js/WebGL/WebGPU, GLSL/WGSL shaders, procedural fabric optics, cloth/physics simulation, and UE5 engine algorithms. Load when implementing, debugging, or verifying 3D math, shaders, physics, or code-driven animations; use aaa-3d-art-lookdev for Blender/UE5 asset modeling, topology, UV, baking, and lookdev.
---

# 3D Graphics, Physics & Engine Rigor

Apply this protocol whenever writing, refactoring, or debugging 3D rendering, shaders, cloth/physics solvers, procedural geometry, or game-engine algorithms (Three.js, WebGL/WebGPU, GLSL/WGSL, UE5 C++/HLSL).

## 1. Anti-Fake & Physical Fidelity Mandate
- Code-driven 2D/3D visuals and animations must combine grounded physics, consistent geometry/topology, and coherent scene composition.
- Reject visual cheats that mask broken math: no flat 2D warping substitutes for 3D deformation, no hardcoded optical/lighting constants that violate physical behavior, and no silent clamping hacks that hide exploding solvers without fixing the cause.

## 2. Mandatory Invariant Checklist (Verify Before Tuning)
Before modifying shader parameters or solver constants, verify the relevant invariants in code:
1. **Coordinate System & Units**: Confirm handedness (Three.js/WebGL right-handed Y-up vs. UE5 left-handed Z-up), rotation order, winding order (CCW/CW front-face), and consistent physical units (meters vs. centimeters, radians vs. degrees). **Physics Scale Rule**: Blender Cloth (`BKE_cloth.cc`), Force Fields, and Cycles radiometry natively solve in **meters (`scale_length = 1.0`, `1 BU = 1 m`)**—running Cloth at `scale_length = 0.01` scales gravity/collisions by `100×`! Use `1.0 m` natively and convert on export (FBX `apply_unit_scale=True`, Alembic `global_scale=100.0` for UE5 cm). **Never guess cross-engine axis signs or asset paths** from memory: empirically derive `(x_sign, y_sign)` from an imported landmark's bounding box (`get_bounding_box()` / `get_actor_bounds()`) and query real project paths via `list_assets()` + `assert asset is not None`.
2. **Transform & Tangent Spaces**: Transform normals with the inverse-transpose of the upper-left 3x3 model matrix under non-uniform scale; verify TBN basis handedness and re-orthogonalization; keep dot products and vectors normalized after interpolation.
3. **Color Space, Radiometric Units & Material Optics**: Keep lighting, BRDF, transmission, and procedural fabric optics in **Linear** space; convert to **sRGB** only at output/tone-mapping boundaries. Check energy conservation (diffuse + specular + sheen/transmission reflectance bounds) and grazing-angle Fresnel behavior. For fabrics, skin, hair, glass, and metals (including Blender `Microfiber Sheen` <-> UE 5.5 `MSM_CLOTH` linear `FuzzColor` conversion and anti-plastic bounds), load **[fabric-and-material-optics.md](./references/fabric-and-material-optics.md)**. Guard unit-coupled radiometry: if a legacy scene locks `scale_length=0.01` (`1 BU = 1 cm`), Cycles attenuates inverse-square lights by `10,000×` (scale Cycles watts by `10,000` and divide back for UE5 Lumens); UE5 `ExtendDefaultLuminanceRange=True` puts `min/max_brightness` in physical **EV100** (indoor `250–450 lux` ≈ `EV100 6.8–7.6`, never `1.0`).
4. **Numerical & Solver Stability**: Guard divisions, `pow(negative, x)`, `sqrt(negative)`, `acos` out-of-`[-1, 1]`, and zero-length normalizations against `NaN`/`Inf`. For cloth/physics integrators (Verlet, PBD/XPBD, implicit/substepped), enforce deterministic timestep clamping (`dt`), constraint convergence, and rest-state equilibrium.
5. **GPU & Memory Lifecycle**: Dispose dynamically created geometries, materials, textures, and render targets; avoid per-frame heap allocations inside hot render/simulation loops.

## 3. Root-Cause Debugging Over Blind Parameter Guessing
When visual artifacts, optical mismatches, or unstable motion occur:
1. **Isolate the stage**: Determine whether the bug originates in geometry/UV/normal generation, CPU simulation state, uniform/attribute upload, vertex/fragment shader math, or post-processing/tone-mapping.
2. **Derive before tweaking**: Trace the equation or shader expression analytically (or inspect intermediate values via deterministic unit tests / debug visualization channels) before changing constants.
3. **Preserve architectural boundaries**: Keep solver math testable in pure TypeScript/C++ modules decoupled from WebGL/UI glue whenever practical.

## 4. Tiered Verification (L2 + Selective L3)
- **L2 (Always for 3D math/physics/shaders)**: Run `typecheck`/build plus targeted deterministic tests checking mathematical invariants (boundary angles, rest-pose zero drift, symmetry, conservation, zero `NaN`/`Inf`).
- **L3 (Selective visual verification)**: Only when a change materially affects rendered output, shader look, or frame-to-frame motion—or when console/WebGL errors are suspected—invoke the `browser` subagent to verify:
  - Zero WebGL shader compilation warnings/errors and zero runtime console errors.
  - Visual coherence across keyframes (e.g., anchored cloth pins stay planted, folds respond continuously without teleporting or popping, lighting reacts smoothly to camera/light changes).
- Do not open the browser for pure CPU math refactors already proven by L1/L2 checks.
