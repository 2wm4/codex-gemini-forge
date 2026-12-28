# Physically Based Material & Fabric Optics Reference (Anti-Plastic Guide)

Load this reference when authoring PBR materials, cloth/fabric shaders, skin/hair/eyes, glass/translucency, or metals across Blender Cycles/EEVEE, UE5 (Lumen/SM6), and Three.js/WebGPU.

## 1. Universal Anti-Plastic PBR Laws (Apply to EVERY Material)
1. **Strict Dielectric Albedo Bounds**:
   - Real-world dielectrics are NEVER pitch black (`0.0`) or pure white (`1.0`). Darkest charcoal/black silk sits at **linear `0.015–0.035`** (sRGB `~0.14–0.21`); brightest snow/plaster sits at **linear `0.75–0.85`** (sRGB `~0.88–0.93`).
   - Violating these bounds kills GI bounce (crushing dark fabrics into plastic silhouettes) or blows out highlights.
2. **Binary Metalness & Achromatic Dielectric Specular**:
   - `Metallic` is strictly `0.0` (dielectric) or `1.0` (conductor), with intermediate values ONLY at micro-transition masks (dust/paint-chip/oxidation edges).
   - Dielectrics reflect uncolored white light (`Specular Tint ≈ 0` unless iridescent); colored reflections come from metallic `BaseColor` or subsurface/sheen scatter.
3. **Mandatory Micro-Roughness Breakup**:
   - Zero real surfaces have a flat scalar roughness. Modulate roughness by `±0.03–0.08` using multi-scale noise/weave/wear maps so highlights breathe organically instead of looking like injection-molded plastic.
4. **Never Confuse "Low Roughness + Dark Base" With Luxury Fabric**:
   - Combining `Roughness < 0.35` + near-black albedo + narrow strip lights is the **optical fingerprint of black PVC / latex / car paint**, NOT silk, wool, or velvet!

## 2. Textile & Fabric BRDF Calibration Table (Blender 5.x <-> UE 5.5 `MSM_CLOTH`)
> **UE 5.5 `MSM_CLOTH` Linear Fuzz Trap (P0)**: UE5 `MP_SUBSURFACE_COLOR` (`FuzzColor`) is an additive **Linear-space** hemisphere grazing term. Passing `0.20` linear equals `0.48` sRGB (mid-light gray), washing midnight-black silk into dusty gray! Always convert dark-fabric Fuzz into **linear `0.018–0.032`** (`~0.15–0.19` sRGB soft rim sheen).

| Fabric Family | Linear BaseColor (Dark / Mid) | Roughness | Specular IOR Level (`IOR`) | Blender `Sheen Weight` / `Rough` | UE 5.5 `MSM_CLOTH` Linear `FuzzColor` / `Cloth` | Micro-Weave Scale & Normal Strength |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Heavy Silk Satin (30 mm)** | `0.016–0.028` (midnight) | **`0.42–0.55`** | **`0.18–0.22`** (`1.36`) | **`0.75–0.88` / `0.42–0.50`** | **`0.018–0.032`** / `0.65–0.80` | High-freq `16×16` fine weave, **low normal `0.10–0.18`** (coarse `0.45` reads as embossed plastic!) |
| **Silk Organza / Sheer Tulle** | `0.015–0.035` | `0.45–0.60` | `0.20–0.28` (`1.38`) | `0.55–0.75` / `0.45–0.55` | Translucent (`TLM_SURFACE_PER_PIXEL_LIGHTING`) + Fresnel opacity thickening | Fine mesh alpha + **edge hem opacity boost** + high air damping (`~4.0–5.0`) in Cloth sim |
| **Velvet / Suede** | `0.012–0.025` (deep core) | `0.65–0.85` | `0.10–0.16` (`1.30`) | `0.90–1.00` / `0.25–0.38` | `0.025–0.045` (tinted) / `0.85–1.0` | Micro-pile scatter dominates; very low core specular |
| **Belgian Linen / Matte Cotton** | `0.25–0.55` (raw) | `0.72–0.88` | `0.18–0.25` (`1.35`) | `0.35–0.55` / `0.55–0.70` | `0.04–0.08` / `0.35–0.55` | Visible orthogonal slub weave (`0.25–0.40` normal) + subtle fiber height AO |
| **Fine Tailored Wool** | `0.02–0.08` | `0.68–0.82` | `0.15–0.22` (`1.35`) | `0.60–0.80` / `0.45–0.60` | `0.025–0.040` / `0.55–0.75` | Twill diagonal weave (`0.20–0.32` normal) |
| **Sheer Nylon / Stocking Knit** | `0.012–0.030` | `0.38–0.52` | `0.25–0.35` (`1.45`) | `0.50–0.75` / `0.35–0.48` | Grazing Fresnel opacity ramp (`0.25` face-on -> `0.88` grazing) + anisotropic weft sheen | View-dependent denier transmission over underlying skin albedo |

- **Lighting & Contrast Lock for Dark Fabrics**: Light dark textiles with **large wrap-around softboxes (`2.5–3.5 m`)** and neutral/soft tone contrast (**AgX `Base` / `Medium Low Contrast`**), `Coat Weight = 0.0`. Narrow strip lights (`< 0.8 m`) + `Medium High Contrast` are strictly for lacquer, patent leather, cars, and polished metal!

## 3. Five Other Real-World Material Families (Quick Calibration)
1. **Human Skin, Eyes & Hair**:
   - **Skin**: Random-Walk SSS in real meters (RGB scatter radius ratio `R > G > B`, e.g. `[1.0, 0.35, 0.20] × 1.5–3.0 mm`); dual-lobe specular (`Roughness 0.32–0.45` oil sheen + micro-pore breakup, `Specular IOR Level ≈ 0.35–0.45`, never waxy `SSS > 5 mm` everywhere).
   - **Eyes**: Separate transparent cornea shell (`IOR 1.376`, `Roughness 0.02–0.05`) over recessed concave iris + wet tear-line meniscus mesh catching a crisp specular highlight.
   - **Hair**: Marschner / Principled Hair BSDF (melanin + roughness + dual specular lobes R primary / TRT tinted secondary + subtle radial roughness)—never plain diffuse tubes.
2. **Glass, Liquids & Crystals**:
   - Real thickness (solid closed mesh with IOR: water `1.333`, crown glass `1.52`, crystal `1.70`, diamond `2.42`) vs thin-walled architectural glass (`Thin Walled` / single-sheet alpha). Tint glass via **Beer-Lambert volumetric absorption**, not muddy surface diffuse albedo. In UE5, set `TLM_SURFACE_PER_PIXEL_LIGHTING` and disable Nanite on translucent slots.
3. **Metals & Clear-Coat Lacquer / Patent Leather**:
   - Conductors (`Metallic = 1.0`) take their tint from linear `F0` `BaseColor` (Gold `[1.0, 0.76, 0.33]`, Brushed Brass `[0.88, 0.72, 0.40]`, Copper `[0.95, 0.64, 0.54]`, Chrome `[0.55–0.75]`). Align anisotropic roughness (`0.3–0.7`) strictly along UV tangent direction for brushed metal.
   - Patent leather / automotive paint uses dual-layer **`Coat Weight = 0.8–1.0`, `Coat Roughness = 0.04–0.12`** over a slightly rougher pigmented base (`0.18–0.30`).
4. **Architecture, Stone, Wood & Plaster**:
   - World-scale grain/vein alignment (never stretched micro-noise); subtle ambient occlusion darkening in moldings/crevices; micro-beveled corners (`0.5–3 mm`) so grazing studio light reveals solid form instead of razor-flat CG edges.
5. **Foliage & Botanicals**:
   - Two-sided thin-leaf shading with backlit subsurface transmission (`Subsurface / Two-Sided Foliage`), per-leaf hue/roughness variation (`0.35–0.65`), and alpha-cutout (`Masked`) rather than full translucent sorting whenever possible.
