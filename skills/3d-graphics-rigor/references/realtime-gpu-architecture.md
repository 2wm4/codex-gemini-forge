# Real-Time GPU Pipeline Architecture: DX12, Vulkan 1.4, WebGPU, VisBuffer & ReSTIR

Load when architecting or debugging frame graphs, async compute, GPU synchronization, bindless descriptors, GPU-driven culling, Mesh Shaders, DX12 Work Graphs, Visibility Buffers, ReSTIR GI/PT, spatiotemporal denoisers (SVGF/NRD), or order-independent transparency. Cross-ref `realtime-shaders-and-solvers.md` (handedness/TBN/fp16/WGSL struct padding) & `ue5-rendering-pipeline-internals.md` (UE5 RDG/VSM/Lumen/TSR).

## 1. Frame-Graph Architecture, Modern Barriers & Cross-API Parity
Compile each frame as a pass DAG declaring read/write subresources before command recording:
- **Transient Resource Aliasing**: Compute `[firstUse, lastUse]` pass intervals; pack non-overlapping transient RTs/UAVs onto shared heaps (`CreatePlacedResource` / `vkBindImageMemory`) to cut transient VRAM `35-55%`. Emit aliasing barriers (`D3D12_RESOURCE_BARRIER_TYPE_ALIASING` / Enhanced Barrier `DISCARD` layout) on reuse.
- **Barrier Batching & Split Barriers**: Never emit per-draw barriers. Coalesce transitions at pass boundaries; use split barriers (`BEGIN_ONLY`/`END_ONLY` or `vkCmdSetEvent2`/`vkCmdWaitEvents2`) to hide cache flushes across unrelated passes.
- **Async Compute Overlap**: Overlap ALU-bound compute (Hi-Z, light clustering, SSAO, particle sim) strictly with BW/ROP-bound raster passes (Shadows, Depth Pre-Pass, G-Buffer). Never overlap two register-heavy RT passes—occupancy collapse makes async slower than serial; confirm timeline overlap in PIX/Nsight/RGP.
- **Ring-Buffer Hygiene**: Use `N = 2..3` frames-in-flight fence ring buffers for dynamic uploads; never stall CPU with `vkDeviceWaitIdle` or same-frame `mapAsync` readbacks (pipeline readbacks `>= 2` frames).

| Subsystem | DX12 (Agility SDK / SM 6.8) | Vulkan 1.4 (Core + Bindless) | WebGPU (WGSL / Browser & Dawn) |
| :--- | :--- | :--- | :--- |
| **Sync / Barriers** | **Enhanced Barriers** (`SYNC`/`ACCESS`/`LAYOUT`) | Core `synchronization2` + `dynamic_rendering_local_read` (1.4) | Implicit per-pass sync; minimize pass splits |
| **Descriptors** | **Bindless SM 6.6** `ResourceDescriptorHeap[]` / `Sampler*` | Core `push_descriptor` (1.4) + `descriptor_indexing` / `descriptor_buffer` | Immutable `@group` layouts; pack arrays in storage buffers |
| **Depth** | Reverse-Z `[1,0]` (`D32_FLOAT`, `GREATER_EQUAL`) | Reverse-Z `[1,0]` (`GREATER_OR_EQUAL`, `0..1` clip) | Reverse-Z `[1,0]` (`depth32float`, `greater-equal`) |
| **Indirect / Prof** | `ExecuteIndirect` / **Work Graphs**; PIX / Nsight | `vkCmdDrawIndexedIndirectCount` / `MeshTasksIndirectEXT`; RenderDoc | `drawIndexedIndirect` + `renderBundle` + `timestamp-query` |

## 2. GPU-Driven Geometry, Mesh Shaders, Work Graphs & Visibility Buffer
1. **2-Phase Hi-Z Occlusion Culling**:
   - *Phase 1*: Cull instances/meshlets against frustum + **previous-frame** Hi-Z (min-Z for Reverse-Z) -> indirect draw visible set -> build **current-frame** Hi-Z.
   - *Phase 2*: Re-test occluded candidates against current Hi-Z -> indirect draw newly disoccluded set -> zero 1-frame popping.
2. **Meshlet & Amplification/Task Shader Contracts**:
   - Pack meshes into spatial meshlets of **`<= 64 vertices` and `<= 124-126 triangles`** (matches 32/64-lane waves with zero primitive-buffer waste).
   - Reject backfacing clusters via bounding sphere + **normal cone** (`dot(coneAxis, normalize(center - camPos)) >= cutoff`) in Amplification/Task shaders before spawning Mesh groups.
3. **DX12 Work Graphs (SM 6.8)**:
   - Use `[Shader("node")]` with `NodeLaunch("broadcasting" | "coalescing" | "thread")` for GPU-autonomous producer->consumer dispatch (tile material classification, procedural amplification, clustered lighting) without worst-case intermediate VRAM buffers or `ExecuteIndirect` round-trips. Keep node payloads `<= 64 B` and coalesce divergent tiles to preserve wave occupancy.
4. **Visibility Buffer (VisBuffer) vs. Fat G-Buffer**:

| Metric | Fat Deferred G-Buffer (MRT) | Visibility Buffer (VisBuffer + Deferred Compute) |
| :--- | :--- | :--- |
| **RT Footprint** | `24-40 B/px` (`BW = B/px * W * H * FPS`; `48 B/px @ 4K60 = 23.9 GB/s` write alone -> pack Octahedral `4 B` normals!) | **`8 B/px`** (`uint64`: `instanceID`+`primID`+`meshletID`) + `4 B` Depth |
| **Quad Efficiency** | Heavy `2x2` helper-lane waste on sub-pixel triangles | Near-zero raster shading waste; full `8x8` compute shading waves |
| **UV Derivatives** | Hardware `ddx/ddy` in pixel shader | **Analytic screen-space barycentric derivatives** (`dBary/dx,y` -> `SampleGrad`) |
| **Best Fit** | Moderate polycounts, WebGL2, legacy pipelines | `> 1M` visible tris, Nanite-class geometry, 1440p/4K BW-bound |

## 3. Many-Light Sampling (ReSTIR DI / GI / PT) & Denoiser Contracts
- **Clustered Light Culling & Froxel Volumetrics**: Partition frustum into logarithmic froxels (`16x9x24` or `16x16x32`, `z(k)=near*(far/near)^(k/N)`); cull analytical lights in compute for forward/translucent passes. For Froxel volumetric fog, reproject `90-95%` + blue-noise jitter on ambient fog (drop `<=50%` on fast light shafts) and **clamp peak extinction `sigma_t * dz <= 0.5-1.0`** per slice to block Nyquist flicker/banding.
- **Temporal Jitter & Mip-Bias Contract**: Use Halton(2,3) (`phases >= ceil(8*(out/in)^2)`) or R2 (`±0.5/renderRes`) on `proj[2][0..1]`; **un-jitter before velocity** (`currNDC_unjit - prevNDC_unjit`) and bias anisotropic texture mips by `log2(renderRes/outputRes) - 0.5` (`-1.08` @ 67%, `-1.50` @ 50%).
- **ReSTIR DI / GI / PT Invariants**:
  - **WRS Reservoir**: Candidate weight `w_i = p_hat(x_i) / p(x_i)`; store unbiased contribution **`W = (1 / max(p_hat(y), 1e-6)) * (w_sum / M)`**.
  - **Temporal Cap (P0)**: Clamp history count **`M_prev <= 20..30`** (`<= 20 * M_curr`). Unbounded `M` causes lag, dark-bias energy loss, and ghost trails on motion.
  - **Spatial Reuse & Visibility**: Sample `3-5` neighbors within `15-30 px` (reject depth delta `> 10%` or `dot(N_curr, N_nbr) < 0.90`); use **pairwise MIS** (never naive `1/M` averaging, which darkens crevices). Trace a visibility ray on the temporal winner before history write.
  - **ReSTIR GI / PT Jacobian Guard**: Scale shifted secondary-vertex target PDF by **`|J_{q->r}| = (|cos(theta_r)| / |cos(theta_q)|) * (||x_2 - q||^2 / ||x_2 - r||^2)`**; reject shifts where `|J| > 10.0` or `< 0.1` to block caustic fireflies.
- **SVGF / NRD (ReBLUR / ReLAX / SIGMA) Contract**:
  - Mandatory inputs: pixel-center `MotionVectors`, `LinearViewZ`, `WorldNormal`+`Roughness`, **Hit Distance** (contact-hardening specular), and **Disocclusion/Reactive Mask** (`1.0` on sheer/emissives).
  - Demodulate albedo BEFORE filtering, remodulate AFTER; denoise **Diffuse** and **Specular** strictly separately.

## 4. 60 FPS (`16.67 ms` @ 1440p->4K) Budget & Torture-Case Hardening
| Stage (1440p -> 4K Upscale) | Target (`ms`) | Hard Fail (`ms`) | Bottleneck Signature |
| :--- | :--- | :--- | :--- |
| **Depth / VisBuffer / BasePass** | `2.5 - 3.8` | `> 4.5` | Sub-pixel quad overdraw, vertex fetch, MRT BW |
| **Shadows (CSM / VSM / RT)** | `1.5 - 2.5` | `> 3.2` | Dynamic cache invalidation, unculled casters |
| **GI & Reflections (ReSTIR/RT)** | `2.5 - 3.5` | `> 4.5` | Divergent RT rays, unbounded bounces |
| **Direct Lights (Clustered)** | `1.0 - 1.8` | `> 2.5` | Overlapping unattenuated light bounds |
| **Translucency, Hair & OIT** | `1.0 - 1.8` | `> 2.5` | `> 4x` fullscreen overdraw, per-pixel sorting |
| **Denoise + Post + Upscale** | `1.8 - 2.4` | `> 3.0` | Heavy bloom chain, unoptimized TAA/TSR |
| **GPU Sync / Barrier Idle** | `< 0.6` | `> 1.3` (`> 8%`) | Barrier bubbles, CPU draw starvation |

### Torture-Case Hardening (Micro-Weave, Hair & Sheer Multi-Layer Cloth)
1. **Micro-Weave Specular Aliasing**: Pre-filter normal maps with **Toksvig / LEAN / vMF variance mipmaps** (`alpha_mip = sqrt(alpha^2 + var_N)`) + `16x` anisotropic filtering so sub-pixel threads converge cleanly without breaking SVGF/ReSTIR.
2. **Layered Sheer Cloth & Hair OIT**: Weighted Blended OIT fails on ordered garment stacks (sheer stocking over skin + lace trim). Use **K-Buffer / Per-Pixel Linked Lists (`k = 4-8`)** for exact front-to-back order, or **Dithered Alpha-to-Coverage / Stochastic Transparency** + Reactive Mask & `>= 4x` MSAA/TAA supersampling.
3. **Thin-Shell (`< 1.5 mm`) Shadow Leaks**: Replace constant depth bias (causes peter-panning) with **normal-offset bias** scaled by shadow texel size and `(1 - NdotL)` + slope-scaled depth bias.
