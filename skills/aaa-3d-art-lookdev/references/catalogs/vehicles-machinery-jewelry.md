# Vehicles, Heavy Machinery, Weapons, Jewelry & Mineral Crystals Reference

Load alongside `../modeling-and-lookdev.md` (Profile `P0_Hero_SubD_Char`) for automotive/aerospace Class-A bodywork, industrial/mecha assemblies, firearms/blades, haute jewelry, gemstones, and mineral crystals.

---

## 1. Automotive, Aerospace & Class-A Hard-Surface Craft
1. **Class-A Curvature Continuity (G2/G3 Zebra Gate)**:
   - Author hero body panels (hoods, fenders, aircraft fuselages, helmets) on minimal-span SubD/NURBS cages (`0` poles on main reflection arcs).
   - Verify **Reflection Sine/Wave Zebra** across `3/4`, side, top, and grazing angles: reflection bands MUST flow smoothly across adjacent doors/fenders without kinks, waviness, or pinched highlight collapses.
2. **Real Panel Gaps & Recessed Flanges (NEVER Painted Black Lines)**:
   - Model physical **`2.0–4.0 mm` panel gaps** (`0.5–1.5 mm` on precision electronics/helmets) with rounded `1.5–3.0 mm` inward-turned lip radii and a recessed dark chassis/gasket backing plane behind every gap so grazing light catches true panel edge thickness without leaking light.
3. **3-Layer Automotive Metallic / Pearlescent Paint Optics**:
   - **Layer 1 — Pigmented Metallic Base**: Deep linear base albedo + high-frequency **Micro-Metallic Flake Normal/Roughness** (`20–60 um` Voronoi sparkle facets, metallic `0.6–0.9`, `Rough 0.20–0.32`).
   - **Layer 2 — Clear Coat Lacquer**: `Coat Weight = 1.0`, `Coat Roughness = 0.02–0.06`, `Coat IOR = 1.50–1.55` (UE 5.7+ `Substrate Vertical Layer` Clear-Coat Slab over Base Slab; UE 5.5–5.6 `MSM_CLEAR_COAT`).
   - **Layer 3 — Subtle Orange-Peel Micro-Wave**: Low-frequency bump (`5–15 mm` wavelength, ultra-low normal strength `0.02–0.05`) on `Coat Normal` so reflected studio strips look physically lacquered instead of mathematically sterile CGI glass.
4. **Headlamps, Carbon Fiber & Tires**:
   - **Headlamps**: Multi-part assembly—chrome parabolic reflector + internal bulb/LED projector + molded Fresnel inner lens + outer clear polycarbonate shell (`IOR 1.58`, `Rough 0.02`, Nanite OFF on translucent outer cover).
   - **Carbon Fiber**: Anisotropic `2x2` twill weave (orthogonal alternating `90-deg` tangent orientation per tow) under `Coat 1.0, CoatRough 0.04`.
   - **Tires**: Matte vulcanized rubber (`Linear 0.018–0.028`, `Rough 0.65–0.85`), raised molded sidewall typography, and radial wear/dust gradient concentrated in tread grooves and shoulder contact patches.

---

## 2. Heavy Industry, Mecha & Weapons (Functional Wear & Kinematics)
1. **Functional Mechanical Grounding (Anti-"Greeble Soup" Rule)**:
   - Every piston, hydraulic ram, suspension arm, hinge pin, and armor plate MUST obey physical clearance and single-axis kinematics (verify stroke travel at extremes without rods clipping cylinders; route hoses/cables with physical bend radii `>= 4x` cable diameter).
   - Add real fabrication craft: `0.5–3.0 mm` edge chamfers, continuous **weld-bead strips** along structural steel seams, countersunk bolts/rivets aligned to plate margins, and cast-iron orange-peel pitting vs CNC machined tool-path marks.
2. **Causal Functional Wear Mapping (Reject Uniform Procedural Dirt)**:
   - **Multi-Layer Edge Chipping**: Paint chips occur strictly on convex exposed edges, latches, steps, and grips—exposing a thin intermediate **zinc/oxide primer ring** (`Linear 0.18–0.35`, matte) around bright bare steel (`Metallic 1.0`, `Rough 0.18–0.30`).
   - **Gravity & Fluid Trails**: Streak hydraulic oil/grease (`Rough 0.06–0.18`, dark glossy stain) strictly **downward along gravity** from seals, joints, and weep holes; accumulate matte dry dust/mud (`Rough 0.85–0.95`) inside concave recessed cavities and lower skirts.
   - **Heat-Tint Thermal Oxidation (Barrels, Exhausts, Turbines)**: Drive thin-film interference (`200–600 nm` oxide thickness via Blender 5.0+ Thin-Film / UE 5.7+ Substrate ThinFilm or LUT ramp) along temperature gradients: bare steel -> pale straw (`220 C`) -> bronze -> violet (`280 C`) -> deep cobalt blue (`310 C`) -> matte scorched carbon soot at muzzle/tip.
3. **Weapon & Tactical Surface Finishes**:
   - **Blued Steel**: `Metallic 1.0`, dark cool-slate linear `F0 [0.18, 0.21, 0.26]`, `Rough 0.22–0.35` with directional polish streaks.
   - **Parkerized / Phosphate Steel**: Matte micro-crystalline dark grey (`Metallic 0.85–0.95`, `Rough 0.45–0.62`), brightens sharply to raw steel on sliding bolt/rail friction tracks.
   - **Polymer / Wood Grips**: Sharp functional diamond knurling/stippling (baked 16-bit normal + height AO), matte polymer (`Rough 0.45–0.60`), oiled walnut grain aligned along stock length.

---

## 3. Haute Jewelry, Gemstones & Mineral Crystals
Never fake faceted diamonds with a plain chrome/glass ball—real gemstones are governed by **Total Internal Reflection (TIR)** and **Spectral Dispersion (Fire)**:

| Gem / Mineral | Refractive Index (`IOR`) | Abbe / Dispersion | Optical Craft & Cut Parameters |
|---|---|---|---|
| **Diamond (Brilliant Cut)** | **`2.417`** | `55.3` / `0.044` (High Fire) | Ideal pavilion angle **`40.75 deg`** (critical angle `24.4 deg` locks TIR light return); `0.01–0.02` micro-bevel on facet edges (`0.0 mm` looks synthetic); RGB chromatic dispersion (`n_R 2.407, n_G 2.417, n_B 2.451`) |
| **Ruby / Sapphire (Corundum)** | `1.762–1.778` | `72.2` / `0.018` | Rich Beer-Lambert volumetric absorption (never muddy diffuse tint!); subtle silk rutile micro-inclusions for authentic glow |
| **Emerald (Beryl)** | `1.576–1.582` | `~60` / `0.014` | Step/emerald cut + internal microscopic **jardin fractures/inclusions** (perfectly clear emerald reads as green glass!) |
| **Quartz / Amethyst / Crystal** | `1.544–1.553` | `~70` / `0.013` | Hexagonal prism striations on natural crystal faces; internal growth zoning + frosty translucent root base |
| **Pearl / Opal (Iridescent)** | `1.53–1.68` | Thin-film / diffraction | Nacre orient via **Thin-Film IOR/Thickness** (`350–650 nm`) + soft subsurface sheen (`SSS 0.5–1.5 mm`, `Rough 0.12–0.22`) |

- **Precious Metal Linear `F0` Anchors (`Metallic = 1.0`, `Rough 0.03–0.12` mirror / `0.22–0.38` satin brushed)**:
  - `24K Gold`: `[1.00, 0.77, 0.34]` | `18K Yellow Gold`: `[0.96, 0.78, 0.44]` | `18K Rose Gold`: `[0.97, 0.71, 0.57]` | `Platinum`: `[0.67, 0.64, 0.59]` | `Silver`: `[0.97, 0.96, 0.91]` | `Rhodium`: `[0.78, 0.77, 0.74]`.
- **Setting Geometry & Studio Lighting**: Physically seat **`0.4–0.8 mm` rounded prongs/bezels** tightly onto the gemstone girdle with carved seats (zero floating stones or interpenetrating pavilion facets). Light jewelry strictly with **crisp narrow strip softboxes + dark negative-fill cards** (carving high-contrast black/white reflection bands across metal curves and triggering prismatic facet fire).
