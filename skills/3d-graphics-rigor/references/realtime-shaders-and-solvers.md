# Real-Time Shaders, Tangent Math, WebGPU/HLSL & Physics Solvers Reference

Load when implementing or debugging 3D math, coordinate/TBN conversions, GLSL/WGSL/HLSL/UE5 shaders, WebGL2/WebGPU buffers, or XPBD/Verlet/Chaos physics & cloth integrators. Cross-ref `fabric-and-material-optics.md` for BRDF constants.

## 1. Cross-Engine Coordinate, Handedness & Tangent-Space Conversion Matrix
| Engine / Format | Handedness | Up / Forward | Unit | Normal Green | Clip Z (NDC) | Conversion Trap |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Three.js / WebGL / glTF** | Right-Handed | `+Y` Up, `+Z` Cam-Back (`-Z` Fwd) | `1.0 m` | OpenGL **`+Y`** | `[-1, 1]` (GL) | glTF tangents store `w = ±1` bitangent sign; never drop `w` |
| **WebGPU (WGSL)** | Right-Handed (app) | App-defined (`+Y` standard) | `1.0 m` | OpenGL **`+Y`** | **`[0, 1]`** | Using OpenGL `[-1, 1]` projection clips near half of frustum! |
| **Blender (`bpy`)** | Right-Handed | `+Z` Up, `-Y` Fwd | **`1.0 m`** | OpenGL **`+Y`** | N/A | `scale_length=0.01` breaks `BKE_cloth` `100×` & Cycles watts `10,000×` |
| **Unreal Engine 5** | **Left-Handed** | **`+Z` Up, `+X` Fwd** | **`1.0 cm`** | **DirectX `-Y`** | **`[1, 0]`** (Rev-Z) | Exported GL normals need `-G` (`FlipGreenChannel=True`); Alembic needs `rot=(90,0,0), scale=(1,-1,1), flip_v=True` |
| **Unity** | Left-Handed | `+Y` Up, `+Z` Fwd | `1.0 m` | OpenGL **`+Y`** | `[1, 0]` (DX/Metal) | Left-handed mirroring flips triangle winding unless accounted for |

### Transform & MikkTSpace TBN Invariants
- **Non-Uniform Scale Normals**: `N_world = normalize(transpose(inverse(mat3(M))) * N_local)` (never `mat3(M) * N_local` when scale is non-uniform or mirrored!). If `det(mat3(M)) < 0`, flip face winding or normal sign explicitly.
- **MikkTSpace Exact Reconstruction**: Decode tangent normal `n_ts = vec3(rg * 2.0 - 1.0, sqrt(max(1.0 - dot(xy, xy), 0.0)))` (invert `y` when crossing GL<->DX); compute `B = tangent.w * cross(N, T)` **before** fragment re-normalization to preserve exact MikkTSpace parity, then normalize `N_world = normalize(n_ts.x * T + n_ts.y * B + n_ts.z * N)`.
- **Mirrored UV Seams**: MikkTSpace splits tangent sign `w = ±1` across mirrored halves; never average tangents across mirrored UV islands (`keep_custom_normals=True`, triangulate N-gons before FBX export so `use_tspace=True` does not silently abort).

## 2. Shader Numerical Stability, `fp16`, BRDF Energy & GPU Hygiene
- **Mandatory NaN / Inf Guards (GLSL / WGSL / HLSL)**:
  - Denominators: `1.0 / max(denom, 1e-6)` (especially GGX `4.0 * NdotV * NdotL + 1e-5` and `normalize(v)` where `length(v)` can hit `0.0`).
  - Domain functions: `pow(max(x, 1e-6), exp)` (undefined in GLSL/WGSL when `x <= 0`), `sqrt(max(x, 0.0))`, `acos(clamp(x, -1.0, 1.0))`, `NdotV = max(abs(dot(N, V)), 1e-4)` (prevents grazing specular fireflies on silhouette edges).
- **`fp16` (`mediump` / `half`) Overflow & Precision Traps**:
  - Max `fp16` finite value is **`65504.0`**: computing `alpha = roughness * roughness; a2 = alpha * alpha` at `roughness = 0.01` underflows `a2 = 1e-8` to `0.0` in `fp16`, causing **`0 / 0 = NaN` black squares** under bloom! Clamp `roughness >= 0.045` in `fp16` or evaluate GGX `D`/`V` terms in `fp32` (`highp`/`float`).
  - Never compute `worldPos - camPos` in `fp16`; apply camera-relative rendering (`worldPos - cameraOrigin`) in `fp32` before passing large open-world coordinates to shaders.
- **Energy Conservation & Multi-Scattering**:
  - Dielectric diffuse + specular: `(1.0 - F) * (1.0 - metallic) * albedo / PI + F * D * G / (4.0 * NdotV * NdotL)`. For rough surfaces (`roughness > 0.6`), apply **Kulla-Conty / Turquin multi-scattering compensation** (`1 + F0 * (1 / E_ss - 1)`) so rough metals don't darken unphysically.
  - Layering sheen/clearcoat (e.g., Charlie sheen or UE5 Substrate `VerticalLayer`): attenuate underlying base lobe by `(1.0 - coatWeight * F_coat)` or `(1.0 - sheenWeight * E_sheen)` so grazing edges never radiate > 100% incoming energy.
- **WebGL2 / WebGPU / UE5 Pipeline Traps**:
  - **WGSL Alignment**: `vec3<f32>` has `16-byte` alignment (size `12`, padded to `16` in `uniform`/`storage` structs); always pad explicitly or pack `vec4<f32>` to prevent silent CPU/GPU struct offset skew.
  - **UE5 SM6 & Custom HLSL**: Match `TC_MASKS` textures strictly to `SAMPLERTYPE_MASKS` (else SM6 shader compile fails -> checkerboard); avoid dynamic divergent loops inside translucent pixel shaders; in UE 5.5/5.6 **Substrate**, check `FSubstrateData` slab budget (prefer `<= 2` slabs per pixel in gameplay).
  - **Resource Lifecycle**: Explicitly `.dispose()` Three.js/WebGL geometries, materials, textures, VAOs, and FBOs; destroy WebGPU `GPUBuffer`/`GPUTexture` on resize/unmount; pre-allocate scratch `vec3`/`mat4` pools outside `requestAnimationFrame` / `Tick()`.

## 3. Cloth, Soft-Body & Rigid Physics Integrator Stability (XPBD / Verlet / Chaos)
| Integrator / Constraint | Stability & Convergence Rule | Fatal Failure Mode & Fix |
| :--- | :--- | :--- |
| **XPBD (Recommended Real-Time)** | Compliance `alpha_tilde = alpha / (dt * dt)`; iterate **`4–10` substeps × `1–2` solver passes** (`substeps > iterations` improves stiffness & collision accuracy far more than `1 substep × 20 iterations`!) | Running 1 substep at 30 FPS (`dt=33 ms`) -> rubbery stretch + tunneling; fix: clamp `dt <= 1/60`, split into `>= 4` substeps |
| **Verlet / PBD (Legacy)** | Stiffness depends on iteration count `k_eff = 1 - (1 - k)^(1/N)`; damp velocities via Rayleigh/drag (`v *= exp(-drag * dt)`) rather than hard clamping | Changing FPS changes cloth stiffness; fix: migrate to fixed-`dt` accumulator or XPBD compliance |
| **Bending & Shear (Cloth)** | Couple distance stretch (`alpha ≈ 1e-6–1e-5`) with **dihedral-angle isometric bending** (preserves rest curvature without shrinking area); add anisotropic warp/weft compliance for woven silk/denim | Cross-diagonal spring bending alone collapses under shear; fix: dihedral angle constraint + rest-length lock |
| **Collision & Self-Collision** | Use continuous swept collision (CCD) or substepped SDF proxy + **`+1.5–2.0 mm` skin-normal shell offset**; run spatial-hash broadphase (`cell = 2 × thickness`) | Zero-offset mesh collision leaks body skin through stockings/cloth during fast limb swings |
| **Rest-State & Pinning** | Verify pinned vertices (`invMass = 0`) never drift; assert rest-pose gravity equilibrium settles within `< 1%` strain with zero kinetic-energy blowup over `120` frames | Un-indexed `bmesh` pin group (`v.index == -1`) drops pins -> garment falls into void |

## 4. Mandatory L2 Deterministic Test Contract (Run Before Visual L3)
Before launching a browser or GPU capture, every 3D math/shader/solver module MUST pass automated unit assertions:
1. **Boundary & Grazing Invariants**: Evaluate BRDF/Fresnel/TBN at `NdotV ∈ {0.0, 1e-4, 0.5, 1.0}` and `roughness ∈ {0.045, 0.5, 1.0}` -> assert `isfinite()`, `>= 0.0`, and directional reflectance `<= 1.0 + 1e-4`.
2. **Coordinate Round-Trip**: Verify `world -> local -> world` and `Blender(m, RH, +Z) -> UE5(cm, LH, +Z)` transform exact landmark vectors within `<= 1e-4 m` (`0.1 mm`) with preserved handedness/winding.
3. **Solver Conservation & Determinism**: Step physics `120` fixed frames from fixed PRNG seed -> assert `0` `NaN`/`Inf`, pinned displacement `== 0.0`, bounded kinetic energy, zero ground/body penetration (`signed_dist >= 0`), and identical hash across two runs.
4. **Selective L3 Gate**: Invoke `browser` ONLY when visual shader/motion output changes; verify zero WebGL/WGSL compile warnings, zero runtime errors, and hash-unique motion frames across keyframes.
