# Cosmos, Astrophysics, Quantum & Pre-Cosmic Visual Reference

Load for planetary/stellar/nebular/relativistic space scenes, sub-atomic/quantum visualizations, non-Euclidean/pre-cosmic phenomena ("before the universe"), and sci-fi/fantasy energy entities.
**Visual Law**: Anchor every asset in a real physical/mathematical mechanism first, then apply **explicit bounded Art-Direction Knobs**—never fall into ungrounded neon rainbow slop.

---

## 1. Cross-40-Order-of-Magnitude Precision & LWC Discipline (`10^-35 m` -> `10^26 m`)
Standard `float32` collapses past `~2–5 km` from world origin (vertex jitter, normal banding, depth-buffer Z-fighting). Never build a `12,742 km` planet and a `2 m` astronaut in one naive float32 scene:
1. **Normalized Scene-Space Authoring (`0.01–1,000 BU`)**:
   - Author sub-millimeter quantum/micro assets (`10^-15–10^-4 m`) AND cosmic assets (`10^6–10^26 m`) inside a clean **`0.1–500 BU`** working envelope, recording real physical scale in scene/USD metadata (`customData.physicalScaleMeters`).
   - Adjust camera clip planes tightly (`near/far ratio <= 10^4` in float32 viewports; reversed-Z float32 depth buffer in UE5).
2. **UE 5.5–5.8 LWC & Multi-Frustum Compositing**:
   - Enable **LWC (Large World Coordinates, double precision)** + **Camera-Relative Rendering** for planetary/orbital gameplay; pair with UE5 `SkyAtmosphere` (`TransformMode = PlanetCenterAtComponentTransform`) for seamless ground-to-orbit transitions.
   - For mixed hero-ship + planet/black-hole shots in Blender/VFX/cinematics, render via **Multi-Frustum / Depth-Layer Compositing** (near hero frustum `0.1–1,000 m` composited over scaled cosmic backdrop dome sharing the EXACT same sun/key vector, color temperature, and ACES 2.0 exposure).

---

## 2. Planetary, Stellar, Nebular & Relativistic Astrophysics
| Cosmic Domain | Hard Physical Anchor | Bounded Art-Direction Knobs (Cinematic 3A) | Failure Anti-Pattern |
|---|---|---|---|
| **Orbital Planets & Moons** | Thin Rayleigh/Mie atmosphere shell (`~1.5%` Earth radius); crisp `0.53-deg` solar key; **zero ambient space fill** (night side near black, lit only by weak moon/planetshine); cloud deck elevated above surface | Atmosphere scale-height **`1.5–3.0x`** for dramatic limb glow; subtle `0.005–0.015` cool starlight bounce on dark limb; crisp city night-lights masked strictly to `NdotL < -0.05` (with warm `2200–3500 K` sodium/LED cluster breakup) | Thick hazy soup halo; bright uniform space ambient; city lights glowing in daytime; flat cloud texture glued with zero shadow offset onto oceans |
| **Planetary Rings** | Billions of ice/rock particulates (`IOR 1.31`); strong forward/backward Henyey-Greenstein phase scatter + sharp **planetary umbra shadow** cutting completely dark across ring plane | Slightly boost radial optical-depth band contrast (`Cassini`-like gaps) and subtle micro-sparkle near opposition surge | Solid opaque plastic disc with no planet shadow cut across the back side |
| **Stars & Coronae** | **Blackbody Kelvin Spectrum** (`O` blue-white `30,000 K`, `A` white `9,500 K`, `G` solar `5,800 K`, `K` amber `4,200 K`, `M` crimson `3,000 K`); **Limb Darkening** (edges cooler/darker than core); convection granulation cells | Compress dynamic range via **ACES 2.0** so bright photosphere desaturates cleanly to pure white while coronal plasma loops (`3–15x` HDR nits) glow saturated along magnetic arcs | Flat uniformly colored glowing orange sphere with harsh radial gradient halo |
| **Nebulae & Galaxies** | Three distinct optical mechanisms in **OpenVDB Volumes**: (1) **Emission** (`H-alpha` 656 nm crimson, `O-III` 501 nm teal, `S-II` 672 nm), (2) **Reflection** (blue Mie/Rayleigh dust scatter near hot O/B stars), (3) **Dark Absorption Dust** (dense opaque pillars occluding background stars!) | **Hubble Narrowband Palette Remapping** (gold/cyan/amber contrast) + elevated emission luminance (`10^4x` brighter than naked-eye reality) while preserving **3D dark foreground dust occlusion** for monumental parallax | Flat additive translucent sprites with zero dark absorption dust (looks like cheap wallpaper!) |
| **Black Holes & Accretion Disks** | Schwarzschild event horizon shadow + razor-bright **Photon Ring (`1.5 r_s`)** + gravitational lensing warping back side of disk over top & bottom poles; **Relativistic Doppler Beaming** (approaching side brighter & blue-shifted, receding side dimmer & red-shifted) | Clamp Doppler brightness asymmetry to **`4:1–12:1`** under ACES 2.0 (true physics can exceed `100:1` and blow out one side); pair hot inner plasma (`12,000 K`) -> turbulent outer amber (`3,000 K`) filaments | Symmetrical flat orange Saturn ring with zero top/bottom lensed arch or Doppler asymmetry |

---

## 3. Pre-Cosmic ("Before the Universe"), Quantum, Non-Euclidean & Energy Entities
Where NO conventional air, ground, or sun exists, build awe and visual legibility from **4 strict first-principles grammars**:
1. **Primordial Singularity, Cosmic Inflation & Quantum Foam (Pre-Big-Bang)**:
   - Replace conventional surface shading with **Scale-Unanchored Self-Luminous Volume Fields** (Blender 5.x GeoNodes OpenVDB/SDF + Repeat Zones): drive form strictly through **density-to-blackbody temperature gradients** (`15,000 K` incandescent filaments -> `3,500 K` cooling phase boundaries) carved by **dark void absorption cavities**.
   - Express **Space-Time Metric Warping** via refractive gravitational lensing shells (`IOR` radial gradient bending background phase grids/caustics) and topological phase-transition bubbles colliding and coalescing.
2. **Quantum & Sub-Atomic Visualization**:
   - Never model electrons as rigid billiard balls on wire orbits! Visualize **Wave-Function Probability Clouds** (spherical harmonic `s/p/d/f` volumetric density fields), **Phase Interference Ripples** (constructive/destructive caustic waves), and **Spectral Diffraction / Thin-Film Fringes** shifting coherently with viewing angle.
3. **Non-Euclidean & Higher-Dimensional Forms**:
   - Author **4D Tesseract / Hypercube stereo projections**, impossible Escher/hyperbolic tessellations, or recursive **Mandelbulb / Apollonian SDF manifolds** (Blender 5.0+ GeoNodes SDF Grids) lit by stark directional grazing rim lights + crisp micro-ambient occlusion so infinite geometric complexity stays readable.
4. **Sci-Fi / Fantasy Energy Anti-Slop Law (P0 Visual Taste Guard)**:
   - **REJECT 100%-Saturated Rainbow Neon Soup**: Lock every primordial, quantum, hologram, portal, or magic asset to a **1–2 hue temperature hierarchy** (e.g., pure white core -> electric cyan -> deep indigo void, OR white-gold -> burnt amber -> obsidian black).
   - **Negative-Space Monumentality (`>= 40–60%` Dark Anchor)**: Keep at least half the frame in deep restful value so luminous filaments and caustics read as vast and sacred rather than noisy screensavers.
   - **Physical Energy Anchors**: Give energy shields grazing **Fresnel edge intensification** + hexagonal/voronoi impact ripples; give portals true **depth-parallax interior render targets** framed by refractive heat-shimmer borders (`IOR 1.02–1.08`).

---

## 4. Profile Mapping (Zero Gate Matrix Bloat)
Map all 3 new full-scale packs cleanly onto the existing 5 profiles (see `../validation-gates-and-preflight.md`):
- **Vehicles, Machinery, Weapons, Jewelry & Creatures** -> **`P0_Hero_SubD_Char`** (strict Class-A G2 Zebra, 16-bit Normal/Disp, Groom `BasisCurves` attrs, Stage 4 high-res parity).
- **Earth Terrain, Oceans, Ice & Orbital Solid Planets** -> **`P1_Nanite_Env_Scan`** (triangulated Nanite OK, LWC/scale-bar anchor, delighting/erosion mask QA).
- **Volumetric Clouds, Storms, Nebulae, Black Hole Volumes, Quantum & Pre-Cosmic Fields** -> **`P2_Foliage_Translucent_VFX`** (Nanite OFF on translucent/volume shells, overdraw/raymarch step budget, SHA-256 anti-stuck-frame on motion).
