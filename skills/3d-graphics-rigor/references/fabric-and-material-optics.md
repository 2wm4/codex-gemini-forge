# Physically Based Material, Fabric & Substrate Optics Reference (Anti-Plastic Guide)

Load when authoring PBR materials, textiles, skin/hair/eyes, glass, metals, UE 5.5–5.8 `MSM_CLOTH` / **Substrate** shaders, or MaterialX/OpenPBR mappings across Blender Cycles/EEVEE, UE5, and Three.js/WebGPU. Cross-ref `realtime-shaders-and-solvers.md` for shader math & `aaa-3d-art-lookdev/references/character-groom-and-facial.md` for facial micro-zoning.

## 1. Universal Anti-Plastic PBR Laws (Apply to EVERY Material)
1. **Strict Dielectric Albedo Bounds**: Real dielectrics are NEVER pitch black (`0.0`) or pure white (`1.0`). Darkest charcoal/black silk sits at **linear `0.015–0.035`** (sRGB `~0.14–0.21`); brightest snow/plaster sits at **linear `0.75–0.85`** (sRGB `~0.88–0.93`). Violations kill GI bounce or clip highlights.
2. **Binary Metalness & Achromatic Dielectric Specular**: Keep `Metallic` strictly `0.0` (dielectric) or `1.0` (conductor), using intermediate values ONLY across micro-transition masks (dust/oxidation edges). Dielectrics reflect uncolored light (`Specular Tint ≈ 0` unless iridescent); colored reflections come from conductor `BaseColor` or subsurface/sheen scatter.
3. **Mandatory Micro-Roughness Breakup**: Modulate roughness by `±0.03–0.08` via multi-scale weave/pore/wear maps so highlights breathe organically instead of looking like molded plastic.
4. **Anti-PVC Rule**: Combining `Roughness < 0.35` + near-black albedo + narrow strip lights is the optical fingerprint of **black PVC / latex / car paint**, NEVER silk, wool, or velvet!

## 2. Textile & Fabric BRDF Calibration Table (Blender 5.x <-> UE 5.5/5.6)
> **UE5 `MSM_CLOTH` Linear `FuzzColor` Trap (P0)**: UE5 `MP_SUBSURFACE_COLOR` (`FuzzColor`) is an additive **Linear-space** hemisphere grazing term. Passing `0.20` linear equals `0.48` sRGB (mid-light gray), washing midnight-black silk into dusty gray! Lock dark-fabric Fuzz to **linear `0.018–0.032`** (`~0.15–0.19` sRGB soft rim sheen).

| Fabric Family | Linear BaseColor (Dark / Mid) | Roughness | Specular IOR Level (`IOR`) | Blender `Sheen Weight` / `Rough` | UE5 `MSM_CLOTH` Linear `FuzzColor` / `Cloth` | Micro-Weave Scale & Normal Strength |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Heavy Silk Satin (30 mm)** | `0.016–0.028` (midnight) | **`0.42–0.55`** | **`0.18–0.22`** (`1.36`) | **`0.75–0.88` / `0.42–0.50`** | **`0.018–0.032`** / `0.65–0.80` | Fine `16×16` weave, **low normal `0.10–0.18`** (`0.45` reads as embossed plastic!) |
| **Silk Organza / Sheer Tulle** | `0.015–0.035` | `0.45–0.60` | `0.20–0.28` (`1.38`) | `0.55–0.75` / `0.45–0.55` | Translucent (`TLM_SURFACE_PER_PIXEL_LIGHTING`) + Fresnel opacity thickening | Fine alpha + **edge hem opacity boost** + high air damping (`4.0–5.0`) in Cloth sim |
| **Velvet / Suede** | `0.012–0.025` (deep core) | `0.65–0.85` | `0.10–0.16` (`1.30`) | `0.90–1.00` / `0.25–0.38` | `0.025–0.045` (tinted) / `0.85–1.0` | Micro-pile scatter dominates; very low core specular |
| **Belgian Linen / Cotton** | `0.25–0.55` (raw) | `0.72–0.88` | `0.18–0.25` (`1.35`) | `0.35–0.55` / `0.55–0.70` | `0.04–0.08` / `0.35–0.55` | Orthogonal slub weave (`0.25–0.40` normal) + fiber height AO |
| **Fine Tailored Wool** | `0.02–0.08` | `0.68–0.82` | `0.15–0.22` (`1.35`) | `0.60–0.80` / `0.45–0.60` | `0.025–0.040` / `0.55–0.75` | Diagonal twill weave (`0.20–0.32` normal) |
| **Sheer Nylon / Stocking** | `0.012–0.030` | `0.38–0.52` | `0.25–0.35` (`1.45`) | `0.50–0.75` / `0.35–0.48` | Grazing Fresnel opacity ramp (`0.25` face-on -> `0.88` grazing) + anisotropic weft sheen | View-dependent denier transmission over underlying skin albedo |

- **Lighting & Contrast Lock for Dark Fabrics**: Light dark textiles with **giant softboxes (`2.5–3.5 m`)**, **AgX `Base` / `Medium Low Contrast`**, and **`Coat Weight = 0.0`**. Narrow strips (`< 0.8 m`) + `Medium High Contrast` belong strictly to lacquer, patent leather, cars, and polished metal!

## 3. UE 5.5–5.8 Substrate (Prod-Ready 5.7+) & OpenPBR / MaterialX Cross-Mapping
When targeting **UE 5.5–5.8 Substrate** (Beta 5.5–5.6 -> **Production-Ready 5.7+**, multi-slab per-pixel BSDF) or **OpenPBR / MaterialX** handoffs:
- **Substrate Slab Architecture**: Replace fixed legacy `MSM_*` shading models with composable `Substrate Slab BSDF` nodes combined via `Substrate Vertical Layer` (physically attenuates base slab by top-layer transmittance—ideal for **wet skin**, **sheer stockings/lace over skin**, **clearcoat over anisotropic silk/carbon**, and **car paint**) or `Substrate Horizontal Blend` (spatial surface mixes). Cap active slabs at **`<= 2` per pixel** in 60 FPS gameplay.
- **Substrate Fuzz vs. Legacy `MSM_CLOTH`**: Substrate `FuzzAmount` / `FuzzColor` / `FuzzRoughness` integrates energy-conserving sheen attenuation automatically; still enforce linear dark-fabric `FuzzColor` (`0.018–0.045`) so dark cloth stays rich.
- **Cross-Standard Parameter Mapping**:
  | Physical Term | Blender 5.x `Principled BSDF` | OpenPBR / MaterialX (`OpenPBR Surface`) | UE 5.5/5.6 Legacy / Substrate |
  | :--- | :--- | :--- | :--- |
  | **Diffuse / Conductor F0** | `Base Color` | `base_color` | `BaseColor` / Slab `DiffuseAlbedo` + `F0` |
  | **Dielectric Specular** | `Specular IOR Level` + `IOR` | `specular_weight` + `specular_ior` | `Specular` (`0.5` ≈ IOR `1.5`) / Slab `F0` |
  | **Microfiber Sheen** | `Sheen Weight` / `Roughness` / `Tint` | `fuzz_weight` / `fuzz_roughness` / `fuzz_color` | `MSM_CLOTH` (`Cloth`/`FuzzColor`) / Slab `Fuzz*` |
  | **Clear Coat** | `Coat Weight` / `Roughness` / `IOR` | `coat_weight` / `coat_roughness` / `coat_ior` | `MSM_CLEAR_COAT` / `Substrate Vertical Layer` |
  | **Subsurface Scatter** | `Subsurface Weight` / `Radius` / `Scale` | `subsurface_weight` / `radius` / `radius_scale` | `SubsurfaceProfile` / Slab `MFP` (Mean Free Path) |

## 4. Five Other Real-World Material Families (Quick Calibration)
1. **Human Skin, Eyes & Hair**:
   - **Skin**: Random-Walk SSS in real meters (`R > G > B`, `[1.0, 0.35, 0.20] × 1.5–3.0 mm`); dual-lobe specular (`Roughness 0.28–0.48` zoned by facial region, `Specular IOR Level 0.35–0.48`, never uniform waxy `SSS > 5 mm`).
   - **Eyes**: Separate transparent cornea shell (`IOR 1.376`, `Roughness 0.02–0.05`) over recessed concave iris + wet tear-line meniscus (`IOR 1.333`, `Roughness 0.03–0.06`).
   - **Hair**: Marschner / Principled Hair BSDF (melanin + roughness + dual R primary / TRT tinted secondary lobes + radial roughness)—never plain diffuse tubes.
2. **Glass, Liquids & Crystals**: Real closed thickness with physical IOR (water `1.333`, crown glass `1.52`, crystal `1.70`, diamond `2.42`) vs thin-walled architectural glass; tint via **Beer-Lambert volumetric absorption**, not muddy surface diffuse. In UE5, set `TLM_SURFACE_PER_PIXEL_LIGHTING` and disable Nanite on translucent slots.
3. **Metals & Clear-Coat Lacquer / Patent Leather**: Conductors (`Metallic = 1.0`) take linear `F0` tint from `BaseColor` (Gold `[1.0, 0.76, 0.33]`, Brushed Brass `[0.88, 0.72, 0.40]`, Copper `[0.95, 0.64, 0.54]`, Chrome `[0.55–0.75]`); align anisotropic roughness (`0.3–0.7`) strictly with UV tangent. Patent leather / automotive paint uses **`Coat Weight 0.8–1.0`, `Coat Roughness 0.04–0.12`** over `0.18–0.30` pigmented base.
4. **Architecture, Stone, Wood & Plaster**: World-scale grain/vein alignment; cavity AO darkening; micro-beveled corners (`0.5–3 mm`) catching grazing light.
5. **Foliage & Botanicals**: Two-sided backlit `Subsurface / Two-Sided Foliage`, per-leaf hue/roughness breakup (`0.35–0.65`), and `Masked` cutout (or real 3D Nanite leaf clusters) over sorted translucency.
