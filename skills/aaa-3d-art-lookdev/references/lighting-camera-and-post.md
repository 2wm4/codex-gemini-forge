# Studio Lighting, Cinematography, Color Management, Post & Real-Time QA Reference

Load this pack when executing Stage 6 of `aaa-3d-art-lookdev` (lighting setup, camera framing, OCIO/AgX color grading, compositing/post-processing, or real-time UE5/WebGL performance QA).

## 1. Real-World Lighting Craft (Decides 50% of Visual Realism)
1. **Light Source Size = Highlight Softness & Shadow Penumbra**:
   - Large emitters (`2.5–3.5 m` softboxes, overcast skies) produce broad, creamy, wrap-around gradients essential for **silk, textiles, skin, and portraits**.
   - Small/narrow emitters (`0.3–0.8 m` strip lights, pinpoint practicals, sun disc `0.53°`) produce crisp specular ribbons and hard shadows suited for **patent leather, automotive paint, polished metal, and jewelry**—NEVER use narrow strip lights as the primary key on matte/silk fabrics!
2. **Motivated 3-Point + Environment Hierarchy (Never Flat Uniform Ambient)**:
   - **Key Light**: Establishes primary direction (`30°–55°` off-camera, elevated `20°–45°`), form modeling, and temperature anchor.
   - **Fill / Bounce**: Controlled key-to-fill ratio (`2:1` bright editorial, `4:1` luxury couture/studio, `8:1` dramatic chiaroscuro); use subtle opposing temperature (e.g., warm `3200–4500 K` key + cool `6500–8000 K` fill/sky) to separate planes naturally.
   - **Rim / Kicker**: Separates dark hair, black garments, or dark silhouettes from the background without washing out front form.
   - **Negative Fill**: For glass, chrome, or overly bright white cycloramas, place dark non-emitting absorber cards off-camera to carve crisp dark reflections and contrast!
3. **Radiometric Exposure & Unit Parity**:
   - **Blender Cycles**: Prefer `scale_length = 1.0` (meters) so physical watts/lumens behave natively. If a legacy scene uses `scale_length = 0.01` (`1 BU = 1 cm`), multiply Area/Spot/Point light wattage by **`10,000×`** (inverse-square on raw BU) and divide back by `10,000` when exporting Lumens to UE5.
   - **UE 5.5 Physical Exposure (`EV100`)**: With `r.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange=True`, `min/max_brightness` are in physical **EV100**: indoor studio/showroom (`250–450 lux`) = **`EV100 6.8–7.6`** (outdoor overcast `~11–12`, sunny daylight `~14–15`). NEVER leave `min/max_brightness = 1.0` indoors (that is night exposure -> +5.8 stops solid white!). Calibrate emissives in physical nits (`120–180` for warm indoor LEDs under Lumen).

## 2. Cinematography, Camera Optics & Composition
- **Match Focal Length to Subject (Wrong Lens Ruins Proportions!)**:
  - `24–35 mm` (full-frame `36 mm` sensor): architectural interiors, environments, establishing shots (keep camera level horizontally/vertically—avoid tilted verticals unless intentional).
  - `50–85 mm`: characters, garments, hero props, footwear (natural perspective without wide-angle nose/toe distortion).
  - `100–135 mm`: macro weave/stitching/jewelry close-ups and orthographic-like compression.
- **Realistic Depth of Field (DOF)**: Use physically grounded apertures (`f/2.8–f/5.6` for hero portraits/fashion, `f/8–f/11` for architecture/full-body inspection). Reject fake extreme `f/0.5` blur that turns full-sized scenes into miniature toys.
- **Framing & Readability**: Apply Rule of Thirds / Golden Ratio, leave `8–15%` breathing headroom/margin around hero silhouettes (never awkwardly crop toes, heels, or crown of head), and check the **Squint / Value-Thumbnail Test** (does the hero separate cleanly from the background in grayscale?).

## 3. Color Management (OCIO / AgX / ACES) & Compositing Restraint
- **Never Render Modern PBR Under Clipping `Standard` sRGB**:
  - Use **Blender `AgX`** (`Base Contrast` / `Medium Low` for silk, skin, organic subtlety; `Medium High` only for punchy hard-surface/jewelry) or **UE5 ACES Filmic** so bright highlights smoothly desaturate instead of skewing into neon yellow/magenta.
- **Restrained Post-Processing**:
  - **Bloom / Glare**: Subtle physical thresholded halo only on true high-luminance emitters/specular glints—never low-threshold "milk fog" blooming the whole frame.
  - **Denoising Discipline**: Use sufficient SPP (`>= 64–128` Cycles, or Lumen Hit Lighting convergence frames) before OptiX/OpenImageDenoise so fine silk weaves, stitching, and pores aren't smeared into watercolor mush.
  - **Chromatic Aberration / Vignette / Film Grain**: Keep subtle (`vignette <= 0.25`, `CA <= 0.1–0.2`, faint fine grain) or `0.0` for technical lookdev turntables.
- **Cross-Engine Calibration Stage**: Share one JSON studio light rig + upright `6×4` Macbeth ColorChecker + `Left 18% Grey / Right Chrome` calibration spheres across Blender Cycles and UE5 to prove neutral white balance and exposure parity.

## 4. Real-Time Delivery & Performance QA (UE 5.5 / Unity / WebGL)
Always verify real-time runtime metrics separately from offline Beauty/MRQ renders:
- **Unthrottled Capture**: In UE5 Windows editor automation, run `Slate.bAllowThrottling 0` and `t.MaxFPS 120` before capturing FPS (background Windows editor throttles to `8.0 FPS / 125 ms`).
- **Memory & Texture Compression Budgets**:
  - Enforce power-of-two textures with mipmaps; match compression (`BC7` sRGB albedo, `BC5` Tangent Normal, `BC4`/`TC_MASKS` + `SAMPLERTYPE_MASKS` for Roughness/AO/Metallic packed ORM).
  - Track total character/scene texture VRAM budget and draw-call count; generate clean LOD1–LOD3 (or enable Nanite strictly on **opaque non-deforming** static meshes—disable Nanite on translucent-slot meshes!).
- **Overdraw & Temporal Artifacts**: Audit stacked translucent layers (organza ribbons, hair cards, glass, foliage) for shader overdraw spikes, and inspect motion under TSR/DLSS for ghosting or specular shimmering.
