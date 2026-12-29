# UE 5.5-5.8 Rendering Pipeline Internals: RDG, VSM, Lumen, MegaLights, TSR & Profiling

Load when writing UE5 C++ render extensions (RDG/`FSceneViewExtensionBase`), fixing VSM invalidations, tuning Lumen Surface Cache/HWRT & MegaLights budgets, curing TSR ghosting/shimmer, or profiling 60 FPS (`16.67 ms` @ 1440p->4K). Cross-ref `fabric-and-material-optics.md` (Substrate), `lighting-camera-and-post.md` (EV100/MegaLights) & `offline-pathtracing-aov-compositing.md` (MRG EXR).

## 1. Render Dependency Graph (RDG) C++ & Threading Contracts
All custom passes MUST run through `FRDGBuilder` (never raw immediate `RHICmdList` transitions outside RDG):
- **`FSceneViewExtensionBase` Hooks**:
  - `PreRenderViewFamily_RenderThread` / `PreRenderView_RenderThread`: Update per-view uniforms before scene passes.
  - `PrePostProcessPass_RenderThread(FRDGBuilder&, const FSceneView&, const FPostProcessingInputs&)`: Inject compute/fullscreen passes over `SceneColor`/`SceneDepth`/`GBuffer`/`Velocity` via `FScreenPassTexture`.
  - `SubscribeToPostProcessingPass(EPostProcessingPass::BeforeDOF | MotionBlur | Tonemap, ...)`: Hook pipeline stages without engine source edits.
- **RDG Shader Parameter Contract**:
  - Declare all resources in `BEGIN_SHADER_PARAMETER_STRUCT` (`SHADER_PARAMETER_RDG_TEXTURE_SRV/UAV`, `SHADER_PARAMETER_RDG_BUFFER_SRV`, `RENDER_TARGET_BINDING_SLOTS()`) so RDG automates barriers, transient aliasing & dead-pass culling.
  - Scope passes via `RDG_EVENT_SCOPE(GraphBuilder, "PassName")` for `ProfileGPU`/Insights/RenderDoc; enable `ERDGPassFlags::AsyncCompute` (`r.RDG.AsyncCompute`) only on ALU passes without immediate raster readback.
- **Threading P0 Red Lines**:
  - Push GameThread -> RenderThread state via `ENQUEUE_RENDER_COMMAND` capturing value copies (never unsafe raw `UObject*`).
  - **NEVER call `FlushRenderingCommands()` in `Tick()`** (`10-30 ms` Render/RHIThread sync stall). Debug RDG asserts/TDRs with `r.RDG.ImmediateMode 1` + `-d3ddebug` / `-gpucrashdebugging` (Aftermath/DRED).

## 2. Virtual Shadow Maps (VSM) & Nanite Pipeline Diagnostics
VSM renders `16k x 16k` virtual clipmaps/mips backed by a fixed physical `128x128 px` page pool:
- **Page Pool Overflow Triage**: On `Virtual Shadow Map Page Pool overflow` (flickering/missing tiles), **DO NOT blindly raise `r.Shadow.Virtual.MaxPhysicalPages` to `32768`**. Inspect `r.Shadow.Virtual.Visualize` (`CachedPage`/`Invalidations`) first to plug per-frame invalidation leaks; then raise default `4096` -> `8192-12288` only if needed for dense 4K scenes.
- **Cache Invalidation P0 Traps (WPO, Foliage, Skinned Cloth, Local Frustums)**: Active **World Position Offset (WPO)** or skinned deformation invalidates cached pages every frame (`0.8 ms` -> `6-12 ms`); in UE 5.6-5.7 local Spot/Point lights, `BoxCullFrustumPerspective` extent brushing can trigger full-frustum invalidation! Fixes: (1) Set `bWorldPositionOffsetDisableDistance` (`1500-4000 cm`); (2) Tune `r.Shadow.Virtual.Cache.WPOInvalidateDistance` + `InvalidateUseHZB 1`; (3) Keep `r.Shadow.Virtual.Cache.StaticSeparate 1` + `ShadowCacheInvalidationBehavior=Rigid` on non-deforming movers; (4) Enable **Nanite Skeletal Mesh** or route `>12-20` overlapping local shadow lights to **MegaLights**.
- **Soft Penumbra & Thin-Shell Bias**: Cap `r.Shadow.Virtual.SMRT.RayCountLocal/Directional` at `4-8`; tune `r.Shadow.Virtual.NormalBias` (not flat constant bias) so `< 1.5 mm` sheer cloth/collars avoid acne and detachment.
- **Nanite Boundaries**: Audit `r.Nanite.Visualize Overdraw`. Keep **Nanite OFF** on translucent/sheer garments and heavy masked-opacity lace; bound `MaxDisplacement` under `r.Nanite.Tessellation` to prevent culling pops.

## 3. Lumen GI / Reflections & MegaLights Budget Coupling
- **Trace Cascade**: Screen Traces -> **Software RT** (Mesh/Global SDF) OR **Hardware RT** (`r.Lumen.HardwareRayTracing 1`, mandatory for thin garments, foliage & sharp reflections).
- **Surface Cache Diagnostics**: Check `Lumen Scene` / `Surface Cache` views: **Pink** = missing/invalid cards (giant non-modular meshes `> 15 m` or unclosed thin planes -> split modular walls `< 10-15 m`); **Black** = backface/zero-albedo error. Tune `r.LumenScene.SurfaceCache.CardCaptureRefreshFraction` & `r.Lumen.ScreenProbeGather.DownsampleFactor 16`.
- **Hit Lighting vs. Surface Cache**: Set `r.Lumen.HardwareRayTracing.LightingMode 2` (**Hit Lighting for Reflections**) for mirrors/chrome/jewelry while keeping diffuse GI on Surface Cache at 60 FPS; cap reflection tracing via `r.Lumen.Reflections.MaxRoughnessToTrace 0.40-0.50`.
- **MegaLights (5.5 Exp -> 5.6-5.8 Prod) Coupling**: Fixed-budget stochastic direct-light ray sampling + denoiser (`r.MegaLights.Enable 1`, `r.MegaLights.HardwareRayTracing 1`, `r.MegaLights.DownsampleFactor 2`). Disable VSM on MegaLights-handled local lights so ray budgets are never paid twice (`r.LightCulling.*` shared grid).
- **Hair/Silk Denoiser Escape Hatch**: If half-res MegaLights denoising boils fine hair strands or `< 0.15` glossy silk/chrome, set `bUseMegaLights = False` on **only the hero key** (clean VSM/RT shadow) while secondary lights stay on MegaLights.

## 4. TSR Temporal Pipeline, Motion Vectors & Torture-Case Hardening
- **Mandatory Velocity Contract**: Every custom WPO, wind shader, or morph-driven cloth MUST wire **`PreviousFrameSwitch`** in Material Graph (or write `Velocity` in RDG) + enable `r.Velocity.EnableVertexDeformation 1`—missing previous-frame offsets produce zero velocity and severe TSR ghosting!
- **Micro-Weave & Specular Anti-Shimmer CVars (60 FPS)**:
  - `r.TSR.History.ScreenPercentage 200` (2x supersampled history resolves sub-pixel stocking/silk weave).
  - `r.TSR.ShadingRejection.Flickering 1` + `r.TSR.ShadingRejection.SampleCount 2` (kills grazing highlight flicker).
  - `r.TSR.Velocity.Extrapolation 1` (reduces fast-limb/hair disocclusion halos).
- **Torture-Case Hardening (Sheer Cloth, Hair Strands, Substrate)**:
  - **Sheer Stockings / Cloth**: Render in **`Before DOF`** with **`Output Velocity = True`** (`bOutputVelocity`) so TSR tracks leg motion without smearing (`After DOF` skips velocity & DOF!). Cap stacked overdraw `<= 3-4x`.
  - **Groom Hair Strands**: Cap `r.HairStrands.Visibility.MSAA.SamplePerPixel 4` at 60 FPS; enable `r.HairStrands.DeepShadow 1` for soft self-shadowing; monitor `r.HairStrands.Voxelization` VRAM with `> 2` hero grooms.
  - **Substrate Ceiling (UE 5.7+ Prod)**: Lock `r.Substrate.BytesPerPixel <= 64-96` (`<= 2` slabs/px) in 60 FPS gameplay—`> 96 B/px` thrash L2 and bloat BasePass BW.

## 5. GPU Profiling & Bottleneck Triage (`16.67 ms` Target)
1. **Unthrottled Capture**: Profile Standalone/Packaged or run `Slate.bAllowThrottling 0; t.MaxFPS 0` (unfocused editor throttles to `8 FPS / 125 ms`).
2. **Escalation Ladder**: `stat unit` -> `stat gpu` -> `ProfileGPU` (`Ctrl+Shift+,`) -> **Unreal Insights** (`-trace=gpu,cpu,frame,rhimemory,counters`) -> **RenderDoc / PIX / Nsight** (occupancy, VGPR spills, barrier stalls).

| Bottleneck Symptom | Primary Root Cause | First-Order Fix |
| :--- | :--- | :--- |
| `Game > 16 ms`, `GPU < 12 ms` | Tick bloat, Chaos sim on GameThread, `FlushRenderingCommands()` | Async physics tick, remove RT flushes, Insights CPU flamegraph |
| `Draw / RHI > 14 ms` | Un-instanced non-Nanite draws, PSO hitches | Nanite/HISM, pre-warm PSO (`r.ShaderPipelineCache`), `stat scenerendering` |
| `VirtualShadowMaps > 3.2 ms` | WPO/skinned cache invalidation or page pool overflow | `r.Shadow.Virtual.Visualize Invalidations`, cap WPO dist, `StaticSeparate 1` |
| `BasePass > 4.5 ms` | Substrate `> 96 B/px`, masked overdraw, unbaked shader math | Cut Substrate `<= 2` slabs, reduce overdraw, inspect `Shader Complexity` |
| `Lumen* > 4.5 ms` | Global Hit Lighting, excessive card updates, dense HWRT proxies | Hit Lighting reflections only, raise `MaxRoughnessToTrace`, simplify proxy |
| `Translucency > 2.5 ms` | Stacked sheer/hair/particle overdraw (`> 4x`) + Lumen translucency | Cap layers, convert bg foliage to Masked/Nanite, trim translucency grid |
| `TSR / Post > 3.0 ms` | Heavy bloom/DOF kernel or `200%` history on low-BW GPU | Split TSR vs DOF timing; lower `History.ScreenPercentage` to `150`/`100` |
