# Offline Path Tracing, Multi-Pass OpenEXR, LPE AOVs & Linear Compositing

Load when configuring film/VFX Path Tracing (Blender 5.x Cycles, Karma XPU, Arnold, UE5 MRG Path Tracer), Multi-Layer OpenEXR AOV pipelines, Beauty energy conservation gates, Cryptomatte / Deep EXR holdouts, or Nuke / Fusion / Blender 5.x linear compositing. Cross-ref `lighting-camera-and-post.md` (ACES 2.0/AgX display transforms) & `fabric-and-material-optics.md` (material bounds).

## 1. Path Tracing Sampling, OpenPGL Guiding & Bounce Budgeting
- **MIS & Light Tree**: Keep MIS enabled on area lights/HDRIs. Enable **Light Tree** (many-lights BVH) whenever scenes have `>= 4` lights (`O(N)` -> `O(log N)` light-selection variance). Use **Light/Shadow Linking** for hero rim/eye-catchlights without polluting scene GI.
- **OpenPGL Path Guiding (ASWF — Blender 5.x Cycles)**:
  - Learns spatial-directional radiance distributions (SD-Tree / parallax-aware vMF) to steer diffuse/glossy paths into indirect portals & caustics (`2-4x` variance drop).
  - **Hardware P0 Trap**: Mainline Cycles OpenPGL is **CPU-only** (not mainline OptiX/HIP GPU). Use CPU+OpenPGL for enclosed interiors, small portals & indirect caustics; stay on GPU OptiX/HIP + Light Tree + Shadow Caustics for open exteriors, fast-moving volumes, or studio rigs where raw GPU SPP wins.
- **Clamping & Adaptive Sampling P0 Traps**:
  - **`Sample Clamp Direct = 0.0` (OFF)**: Clamping direct kills HDR specular highlights, chrome reflections & physical bloom energy.
  - **`Sample Clamp Indirect = 5.0-10.0`**: Mild indirect cap ONLY for multi-bounce caustic fireflies (`< 2.0` visibly darkens interiors & silk bounce).
  - **Adaptive Floor**: Lock `Min Samples >= 32-64` (never `0`/auto-low) with `Noise Threshold = 0.01-0.015` (draft `0.03`); low floors halt noisy hair/weave pixels early into denoiser blotches.

| Bounce Channel | Standard Arch/Prop | Hero Hair / Sheer Cloth / Glass | Failure Mode When Too Low |
| :--- | :--- | :--- | :--- |
| **Max Total** | `12` | `24 - 32` | Premature termination darkens crevices & glass |
| **Diffuse / Glossy** | `4 / 4` | `4-6 / 6-8` | Flat dark folds; dull multi-bounce chrome/silk |
| **Transmission** | `8` | `12 - 16` | Black internal reflections in thick crystal/eyes |
| **Volume** | `0 - 2` | `2 - 4` | Missing multi-scatter glow in fog/SSS volumes |
| **Transparent (Alpha)** | `8` | **`24 - 48`** | **P0 Trap**: Stacked hair cards, sheer organza & lace clip to **solid black**! |

## 2. Multi-Pass AOV Equations, LPE Grammar & Energy Conservation
- **Cycles Albedo-Demodulated Equation** (**NEVER add `Ambient Occlusion`**—`AO` is a utility pass; adding it breaks energy conservation!):
  ```text
  Beauty == (DiffDir + DiffInd) * DiffCol + (GlossDir + GlossInd) * GlossCol
          + (TransDir + TransInd) * TransCol + VolDir + VolInd + Emit + Env
  ```
- **Production Standard — Additive Light Groups & LPEs**: Dividing out `DiffCol`/`GlossCol` causes colored edge fringing on anti-aliased hair, motion-blurred sheer fabric, thin-film iridescence & SSS (Principled Random-Walk SSS/Sheen fold into Diffuse; Coat folds into Glossy).
  - **Additive Light Groups** (`Combined_Key + Combined_Fill + Combined_Rim + Combined_Env == Beauty`): zero albedo-edge fringing + instant relighting without re-render.
  - **Standard LPEs (OSL/Karma/Arnold/MaterialX/UE5 PT)**: `C<RD>L` (DiffDir), `C<RD>[DSV]+L` (DiffInd), `C<RS>L` (GlossDir/Coat), `C<RS>[DSV]+L` (GlossInd), `C<TD>.*L` (SSS), `C<TS>.*L` (Transmission), `CV.*L` (Volume), `C[LO]` (Emit/Env).
- **Energy Gate**: Assert `max(|Beauty - Reconstructed|) <= 1e-3` linear & relative L2 error `< 0.1%` (`render_pipeline_audit.py --mode offline`). Non-zero residual exposes missing lobes (Coat/Sheen/Emit/Trans), double-counted Env, or mismatched clamps.

## 3. OpenEXR Packaging, Compression, Cryptomatte & Deep EXR Red Lines
Deliver **Multi-Layer OpenEXR** in **Scene-Referred Linear `ACEScg`** (or explicitly tagged `Linear Rec.709/2020`)—never 8/16-bit display-baked PNG/TIFF for comp plates:

| EXR Layer Category | Mandatory Bit Depth | Allowed Compression | Forbidden / Fatal Defect |
| :--- | :--- | :--- | :--- |
| **Beauty / Light Groups / LPE** | `16-bit half-float (HALF)` | `ZIP` (Nuke optimal), `PIZ` (grainy), `DWAA/B <= 45` (archival only) | `UINT`, baked display LUT, NaN/Inf fireflies |
| **Data (`Z, P, N, Motion, UV, Pref`)** | **`32-bit float (FLOAT)`** | **Lossless ONLY** (`ZIP/ZIPS/PIZ/NONE`) | `16f` stair-stepping, **lossy `DWAA/B/PXR24`**, antialiased Z/Motion |
| **Cryptomatte (`Object/Mat/Asset`)** | **`32-bit float (FLOAT)`** | **Lossless ONLY** (`ZIP/ZIPS/PIZ`) | **`16f` or `DWAA/B` permanently corrupts 32-bit MurmurHash3 IDs!** Missing `cryptomatte/<id>/manifest` JSON |
| **Deep EXR (`DeepScanline`)** | `32f` (`Z/ZBack`) + `16f/32f` RGBA | `ZIPS` / `RLE` (lossless) | Flat 2D holdouts on volumetric fog, motion-blurred hair, or overlapping sheer cloth (fringe halos) |

- **Cryptomatte Levels**: Use `Levels = 6` (3 RGBA rank pairs `00/01/02` = 6 ID/coverage samples/px) to survive DOF + motion-blurred hair & lace.

## 4. Linear Compositing Order, Premultiply Math & Multi-AOV Denoising
Enforce **Scene-Referred Linear** + **Associated (Premultiplied) Alpha** in Nuke, Fusion & Blender 5.x Compositor:
1. **Per-AOV Denoising BEFORE Rebuild**: Run **OIDN 2.x** (`prefilter=ACCURATE`, `sRGB=False`) or **OptiX** with **`Denoising Albedo` + `Denoising Normal`** on *each* lighting/LPE pass prior to rebuild. **NEVER** denoise Data AOVs or Cryptomatte; avoid denoising raw `Beauty` before splitting lobes (smears weave/pores).
2. **Exact Comp Order**: `[1] Linear ACEScg EXR In` -> `[2] Per-AOV Denoise` -> `[3] Additive Rebuild` -> `[4] Unpremult -> Grade/CC -> Premult` -> `[5] Deep/Holdout Merge` -> `[6] Linear Optical FX (Bloom/Glare, Vector Blur, Z-Defocus)` -> `[7] Grain` -> `[8] OCIO / ACES 2.0 View Transform STRICTLY LAST`.
3. **Premultiply P0 Trap**: Never apply Lift/Gamma/Offset to premultiplied RGB (`RGB * A`)—offset lifts `A=0` backgrounds and creates glowing/dark fringes on hair/sheer cloth. Always wrap grading in **`Unpremult -> Grade -> Premult`** (pure linear Gain commutes with alpha).
4. **UE5 Movie Render Graph (MRG) Offline Delivery**:
   - Prefer **MRG** (UE 5.5-5.8 graph pipeline) over legacy MRQ for deterministic multi-pass EXR graphs.
   - **P0 AA Rule**: Set `Anti-Aliasing Override = None` (disable **TSR/TAA**!) whenever `Spatial (4-8) x Temporal (8-16)` sub-sampling is active—TSR + temporal sub-stepping corrupts motion blur and smears micro-weave!
   - Enable `Path Tracer` (`Reference Motion Blur`, `Max Bounces >= 16`) or `Deferred` with `Object ID (Cryptomatte)`, `WorldNormal`, `SceneDepth`, `MotionVectors` + **OCIO `Linear sRGB -> ACEScg`** into `Multi-Layer EXR (ZIP, 16f Beauty / 32f Data)`.

## 5. Torture-Case Hardening (Micro-Weave, Hair & Sheer Stockings)
- **Micro-Weave vs. Denoiser Wipeout**: Render `>= 128-256 SPP` (`Min Samples >= 64`, `OIDN Prefilter=Accurate`); verify `GlossyDirect` retains fabric weft at `100%` crop (blend `10-20%` raw back if OIDN plasticizes fine silk).
- **Sheer Stockings / Lace Isolation**: Separate skin, sheer stocking, and lace trim via **`CryptoMaterial`** (not `CryptoObject` alone) and use **Deep EXR** where hair crosses backlit sheer lace.
- **Firefly Hygiene**: Purge negative radiance (`< -1e-6`), `NaN`/`Inf`, and single-pixel `> 100x` spikes before FFT bloom (one `NaN` poisons an entire bloom kernel into a black box!).
