# Creatures, Bio-Optics, Earth Geology, Oceans, Ice & Weather Reference

Load for non-human fauna/micro-life (`P0_Hero_SubD_Char`), macro planetary geology/oceans/ice (`P1_Nanite_Env_Scan`), and volumetric atmosphere/clouds/storms (`P2_Foliage_Translucent_VFX`). Anchor every effect in physical mechanisms first, then apply bounded Art-Direction Knobs.

---

## 1. Non-Human Life: Fur, Feathers, Scales, Chitin & Micro-Life
1. **Animal Fur & Pelts (Dual-Layer Groom / Cards)**:
   - Never model mammal fur as one uniform strand width! Author two coupled groups (`groom_group_id`): **Undercoat** (`60–75%` strand count, ultra-fine `0.015–0.035 mm`, kinked/curly, high diffuse scatter) + **Guard Hair** (`25–40%`, coarser `0.06–0.15 mm`, smoother Marschner primary/secondary specular lobes, carries surface coat markings via `groom_root_uv`).
   - Groom strictly along anatomical flow lines (snout -> brow -> spine -> flanks -> limbs; radial whorls around joints/belly).
   - **Wet Fur State**: Clump tips into tapered triangular tufts (`Clump 0.7–0.9`), drop surface roughness (`0.45 -> 0.14`), and darken underlying skin/hair linear albedo **`0.45–0.65x`** (water fills air gaps, increasing internal absorption).
2. **Feathers & Structural Iridescence**:
   - Structure hierarchy: tapered central **rachis** + split asymmetric **vanes** + micro-barb cutouts (Hero close-up: Groom/GeoNodes barbs; gameplay: alpha-cutout cards with anisotropic tangent flowmap angled `35–55 deg` off rachis).
   - **Iridescent Plumage** (peacock, hummingbird, crow, starling): Drive angle-dependent structural color via **Thin-Film Interference** (`Thickness 320–680 nm`, `IOR 1.55–1.80` in Blender 5.0+ / UE 5.7+ Substrate ThinFilm) rather than painted flat rainbow albedo.
3. **Scales, Chitin, Shells & Wet Amphibians**:
   - **Reptile / Fish Scales**: Bake directional overlapping height/normal/cavity AO; align scale rows along body flow and compress/flex smaller scales smoothly across neck/limb bend zones so deformation never stretches rigid plates into rubber.
   - **Insect Chitin & Nacre**: Hard dielectric/metallic cuticle (`Coat 0.8–1.0`, `CoatRough 0.04–0.15` + Thin-Film angle shift for scarab/beetle metallic green-violet); add sparse `0.02–0.05 mm` sensory bristles (setae) at leg joints for instant micro-scale realism.
   - **Amphibians / Marine / Deep-Sea**: Layer clear wet **mucus coat** (`Coat 0.9–1.0`, `CoatRough 0.02–0.08`, `IOR 1.35`) over high-scatter skin (`SSS 2–5 mm`); for translucent jellyfish/cephalopods/larvae, combine high forward SSS (`g = 0.60–0.85`), grazing Fresnel edge thickening, and **Bioluminescence** (localized internal emissive organs illuminating surrounding tissue scatter—never flat glowing outlines).
4. **Macro / Micro / SEM Scale Cues**:
   - Real macro optics (`1:1` to `10:1` magnification) exhibit razor-thin depth of field (`f/8–f/16` physical aperture with soft diffraction blur), pervasive microscopic imperfections (pollen grains, dust filaments, cellular ridges), and strong edge translucency.

---

## 2. Earth Macro Geology, Erosion & Volcanic Phenomena
1. **Stratification & Erosion-Driven Distribution (Reject Random Perlin Blobs)**:
   - Align sedimentary cliff layers to geological dip/strike planes; drive material masks from **Hydraulic & Thermal Erosion Flow Maps** (Gaea / Houdini / World Machine): exposed bedrock on steep faces (`> 42 deg`), angular talus scree on mid slopes (`25–42 deg`), fine wet silt/vegetation strictly inside concave drainage gullies.
   - Enforce world-scale macro-micro detail layering (blending `50 m` macro coloration + `4 m` medium rock fractures + `0.2 m` close-up mineral grain so terrain holds up from `1 km` orbit to `0.5 m` boot level).
2. **Desert Sand & Volcanic Lava**:
   - **Sand Dunes**: Windward shallow slope (`8–15 deg`) + leeward slip face at physical angle of repose (**`32–34 deg`**); add asymmetric wind ripples perpendicular to prevailing wind and view-dependent **anisotropic silica sparkle glints** (`Rough 0.55–0.75` + micro-normal flecks).
   - **Active Lava**: Dark fractured cooled basalt crust plates (`Linear 0.02–0.04`, `Rough 0.70–0.88`, high displacement) splitting open to expose **Blackbody Kelvin fissures** (`850–1,050 K` dark crimson -> `1,250–1,450 K` bright orange-yellow HDR emission + rising heat haze distortion).

---

## 3. Oceans, Flowing Water, Snow, Ice & Atmospheric Weather
1. **Oceans, Rivers & Wet Shorelines**:
   - **Wave Spectrum**: Author open-ocean displacement with **3–4 non-harmonic FFT / JONSWAP cascades** (e.g., `250 m / 60 m / 14 m / 3 m` patch lengths) to eradicate visible grid tiling; drive whitecap foam from crest **Jacobian folding masks** + decaying trail persistence.
   - **Optical Depth & Caustics**: Keep water surface diffuse `0.0` (`IOR 1.333`, `Rough 0.01–0.06` wind-rippled); compute color strictly via **Beer-Lambert Depth Absorption** (red absorbs within `~2–4 m`, green `~15 m`, blue `> 30 m` -> turquoise shallows transitioning cleanly to deep Prussian blue) + underwater refracted **Caustics** attenuated by depth.
   - **Wet Shoreline Band**: Porous rock, sand, concrete, and wood darken linearly by **`0.40–0.60x`** and drop roughness to **`0.04–0.12`** within the splash/capillary zone above waterline.
2. **Snow, Glaciers & Frost**:
   - **Fresh Snow**: Cap linear albedo strictly at **`0.75–0.85`** (NEVER `1.0`, which clips highlights and kills GI shading!), enable **cool-blue long-range SSS (`5–20 mm`)** (`R < G < B` scatter in deep shadows), and add sparse grazing **ice-crystal micro-glints** (`Rough 0.35–0.55` base + pinpoint `0.02` facets).
   - **Glacial Ice**: `IOR 1.309`, deep cyan-blue volumetric absorption, layered internal parallax cracks and trapped micro-bubbles (`Rough 0.08–0.28` wind-scoured vs `0.02` wet meltwater).
3. **Atmosphere, Volumetric Clouds & Storms**:
   - **Coupled Rayleigh + Mie Sky**: Rayleigh (`1/lambda^4`) drives azure zenith and golden-red horizon; Mie (`g = 0.72–0.85` forward scatter) drives crisp solar aureole and aerial distance haze. *(Art Knob: boost Mie horizon turbidity `1.2–2.0x` for cinematic atmospheric depth without turning shadows milky.)*
   - **Volumetric Clouds (OpenVDB / UE5 VolumetricCloud)**: Combine flat condensation base with billowy convective tops (multi-octave Worley/Curl erosion); MUST enable **Multi-Scattering + Powder Effect** (`1 - exp(-2*d)`) so bright silver-lining edges pop against dense dark interiors (reject flat gray single-scatter cotton!).
   - **Rain & Storms**: Mask ground **puddles** strictly into terrain concavity (`Rough 0.01–0.04`, planar normal) with animated expanding **concentric rain-ripple normals**; keep falling rain streaks subtle (`opacity 0.08–0.22`, camera-motion blurred) backlit by practical lights.
