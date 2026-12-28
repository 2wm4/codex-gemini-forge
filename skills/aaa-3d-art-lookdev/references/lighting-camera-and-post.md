# Dual-Track Shading Exchange, Lighting, MegaLights, Color & Runtime QA

Load for Stage 4–6 lookdev parity, OpenUSD/MaterialX export, UE 5.5–5.8 Substrate/MegaLights setup, Blender 5.x ACES 2.0/AgX rendering, or real-time PIE performance QA. Cross-ref [visual_asset_preflight.py](../scripts/visual_asset_preflight.py) for VRAM/texture sign-off.

## 1. Dual-Track Shading & Cross-DCC Exchange Matrix
Maintain one physical truth across **Blender 5.0–5.3** (5.2 LTS / 5.3 Vulkan), **OpenUSD + MaterialX/OpenPBR**, **UE 5.7+ Substrate (Production-Ready)**, and **UE 5.5–5.6 Legacy PBR (`MSM_*`)**:

| Material Class | Blender 5.0–5.3 | OpenUSD / MaterialX (`OpenPBR`) | UE 5.7+ Substrate (Prod) | UE 5.5–5.6 Legacy (`MSM_*`) |
| :--- | :--- | :--- | :--- | :--- |
| **Dielectric / Metal** | `BaseColor`, `Metallic(0/1)`, `Roughness`, `IOR 1.45–1.55`, `Aniso` | `open_pbr_surface` (`base_color`, `base_metalness`, `specular_roughness`) | `Substrate Slab BSDF` (`DiffuseAlbedo`, `F0/F90`, `Roughness`, `Aniso`) | `MSM_DEFAULT_LIT` (`BaseColor`, `Metallic`, `Roughness`, `Specular`) |
| **Silk / Velvet / Cloth** | `Rough 0.42–0.85`, `Coat=0`, `Sheen 0.6–1.0`, `SheenRough 0.25–0.50` | `fuzz_weight`, linear `fuzz_color`, `fuzz_roughness` | `Substrate Slab` (`FuzzAmount`, linear `FuzzColor`, `TwoSided`) | `MSM_CLOTH` (**P0 Trap**: `FuzzColor` is Linear! Dark silk = **`0.018–0.032`**, never `0.20`!) |
| **Human Skin (SSS)** | Multi-bounce Random-Walk SSS (`[1,0.35,0.2] × 1.2–2.5 mm`), pore breakup | `subsurface_weight`, `subsurface_radius_scale` | `Substrate Slab` (SSS `MeanFreePath` cm + **Dual-Lobe `SecondRoughness`**) | `MSM_SUBSURFACE_PROFILE` (Burley cm profile + micro detail normal) |
| **Lacquer / Thin-Film** | `Coat 0.8–1.0`, `CoatRough 0.04–0.12`; Blender 5.0+ **Thin-Film IOR/nm** | `coat_weight/roughness`, `thin_film_weight/thickness` | `Substrate Vertical Layer` (Coat over Base) or Slab `ThinFilm` | `MSM_CLEAR_COAT` (`ClearCoat/Roughness`; `MP_CustomData0/1` hidden in Py) |
| **Hair (Groom/Cards)** | `Principled Hair BSDF` (Melanin + R/TT/TRT lobes) | `hair_bsdf` / Marschner | `Substrate Hair BSDF` | `MSM_HAIR` (`Scatter`, `Roughness`, `Backlit`, Tangent Flow) |
| **Glass / Organza** | Solid mesh IOR (`1.33–1.70`) + Beer-Lambert volume OR Thin-Walled | `transmission_weight/depth`, `geometry_thin_walled` | `Substrate Slab` (`Transmittance` / `Thin Translucent`); **Nanite OFF** | `BLEND_TRANSLUCENT` + `TLM_SURFACE_PER_PIXEL_LIGHTING`; **Nanite OFF** |

- **Substrate Byte Budget (UE 5.7+)**: Keep real-time game materials to `1–2` blended slabs (`<= 64–96 B/px` via `r.Substrate.BytesPerPixel`); reserve `> 96 B` multi-layer stacks strictly for cinematics/lookdev.
- **OpenUSD + MaterialX Contract**: Pin stage metadata `metersPerUnit = 1.0`, `upAxis = "Z"`; author lookdev in **MaterialX (`mtlx`/OpenPBR)** with relative POSIX paths (`./textures/...`) and explicit colorspace tags (`srgb_texture` vs `lin_rec709`/`raw`), keeping `UsdPreviewSurface` as lightweight viewport fallback. In UE 5.5+, check `Interchange.FeatureFlags.Import.FBX` before expecting legacy `FbxImportUI` flags to execute.

## 2. Studio/World Lighting, MegaLights & Radiometric Parity
1. **Emitter Size = Highlight Width & Penumbra**:
   - **Large Soft Emitters (`2.5–3.5 m` softboxes, overcast sky)**: Mandatory for silk, velvet, wool, skin, and portraits (broad creamy wraps).
   - **Narrow/Hard Emitters (`0.3–0.8 m` strips, `0.53 deg` sun)**: Strictly for lacquer, patent leather, cars, chrome, and jewelry—NEVER primary key on matte/silk fabrics!
2. **Motivated 3-Point + Negative Fill**:
   - **Key** (`30–55 deg` off-axis, `20–45 deg` up) + **Fill** (`2:1` editorial, `4:1` luxury couture, `8:1` chiaroscuro; warm `3500–4500 K` key vs cool `6500–8000 K` fill) + **Rim/Kicker** (separates dark hair/cloth) + **Dark Negative Fill Cards** (essential to carve crisp dark reflections on glass, chrome, white cycs).
3. **UE 5.5–5.8 MegaLights Operational Rules** *(Exp 5.5 -> Stabilized 5.6–5.8)*:
   - **DO**: Use analytical shadow-casting Rect/Spot/Point lights with finite `AttenuationRadius` and physical `SourceRadius`/`SourceWidth`—MegaLights traces a fixed per-pixel ray budget across hundreds/thousands of lights.
   - **DO NOT**: Replace analytical lights with giant high-intensity emissive mesh cards—emissives drop into noisy Lumen GI instead of MegaLights direct importance sampling.
   - **Denoiser Watch**: Audit thin hair strands, fine weave, and `Roughness < 0.15` glossy metals for denoiser boiling; increase ray quality or set hero key `bUseMegaLights = False` (VSM/RT shadow) when needed.
4. **Radiometric Exposure & Unit Parity**:
   - **Blender Cycles**: Author in `scale_length=1.0` m. Legacy `0.01` cm scenes attenuate inverse-square lights by `10,000×` (multiply Cycles watts `×10,000`, divide back for UE5 Lumens).
   - **UE5 Physical `EV100`**: With `ExtendDefaultLuminanceRange=True`, `auto_exposure_min/max_brightness` are in **EV100**: Indoor studio (`250–450 lux`) = **`EV100 6.8–7.6`**; overcast = **`11–12`**; direct sun = **`14–15`**. Leaving `1.0` indoors overexposes `+5.8 stops` to solid white! Calibrate indoor LEDs to `120–180 nits`.

## 3. Camera Optics, Blender 5.x ACES 2.0 / AgX & Post Restraint
- **Lens & Aperture (`36 mm` Full-Frame)**: `24–35 mm` architecture/environments (keep level, zero accidental keystoning); `50–85 mm` characters/garments/footwear (natural perspective); `100–135 mm` macro weave/pores/jewelry. Physical DOF `f/2.8–f/5.6` portraits/fashion, `f/8–f/11` arch/QA (reject miniature `f/0.5`). Leave `8–15%` framing headroom and pass grayscale Squint Test.
- **Color Management (Blender 5.0–5.3 & UE5)**:
  - Never render modern PBR under clipping `Standard` sRGB.
  - **Blender 5.0+ Native ACES 2.0**: Default when matching UE5 ACES Filmic, VFX plates, or mastering **HDR Rec.2100-PQ / HLG** (chromaticity-preserving roll-off without ACES 1.3 blue/red skew).
  - **Blender `AgX`**: Preferred for standalone editorial/couture lookdev (`Base`/`Medium Low` silk & skin; `Medium High` lacquer/metal/jewelry).
- **Post Restraint & Calibration Stage**: Thresholded physical bloom only (no "milk fog"); `>= 64–128 SPP` Cycles (or converged Lumen Hit Lighting) before denoising so fine pores/weaves stay crisp; technical turntables keep `Vignette/CA/Grain = 0` (cinematics `Vignette <= 0.25`, `CA <= 0.15`). Share one JSON light rig + upright `6×4` **Macbeth ColorChecker** + `18% Grey / Chrome` spheres between Blender and UE5.

## 4. Real-Time Runtime Delivery & Performance QA
Audit PIE/runtime separately from offline MRQ/Cycles Beauty:
- **Unthrottled Windows Capture**: Run `Slate.bAllowThrottling 0` and `t.MaxFPS 120` before measuring FPS (unfocused editor throttles to `8.0 FPS / 125 ms`).
- **Compression & Sampler Lock**: POT + mipmaps; `BC7` sRGB (`BaseColor`), `BC5` Linear (`Normal`), `BC4`/`TC_MASKS` + **`SAMPLERTYPE_MASKS`** (packed `ORM`/masks—wrong sampler breaks SM6 compile to checkerboard!).
- **VRAM & Temporal QA**: Enforce VRAM ceilings (`<= 450 MB` R6 runtime; `<= 900 MB` Ultra Showcase with auto LOD1 `50k–80k` tris), run [visual_asset_preflight.py](../scripts/visual_asset_preflight.py), audit stacked translucency overdraw (`<= 3–4×`), and scrub motion under **TSR/DLSS/XeSS** for ghosting or specular shimmer.
