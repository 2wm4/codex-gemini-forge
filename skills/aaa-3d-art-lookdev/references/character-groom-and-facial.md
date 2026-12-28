# AAA Character Groom, Hair Cards & Next-Gen Facial Craft Reference

Load for hero hair (Strand Groom + Hair Cards LOD), facial FACS rigs, multi-layer skin SSS, 4-part eyes/tear-line/lashes/oral cavity, or UE 5.5–5.8 modular characters (`Mutable` / MetaHuman). Cross-ref `3d-graphics-rigor/references/fabric-and-material-optics.md` for skin/hair BRDF constants and `./rigging-and-animation.md` for skeleton/cloth.

## 1. Strand Groom vs. Hair Cards Hybrid LOD Pipeline
Pair **Hero Strand Groom (LOD0–1)** with **Baked Hair Cards / Cap (LOD1–3)** sharing one scalp UV/binding contract.

### Alembic / OpenUSD `BasisCurves` Groom Contract (Blender 5.x / Houdini -> UE 5.5–5.8)
Author in `1.0 m` (`global_scale=100.0` cm on UE5 Alembic export; preview volume in Blender 5.0+ **Hair Curves `Cylinder` mode**):

| Attribute | Scope / Type | Hard Production Range | Failure If Missing |
| :--- | :--- | :--- | :--- |
| `groom_width` | Point `float` | `0.04–0.09 mm` scalp, `0.02–0.04 mm` fuzz, tapered `1.0 -> 0.2` tip | Uniform spaghetti strands |
| `groom_root_uv` | Curve `float2` | Scalp UV `[0,1]` driving root melanin/dye & scalp AO blend | Flat dye; hard hairline seam |
| `groom_group_id` | Curve `int` | `0=Main, 1=Bangs/Flyaways, 2=Brows, 3=Lashes, 4=Beard/Fuzz` | Cannot tune per-group LOD/sim |
| `groom_guides` | Curve `int` (`0/1`) | `5–10%` sim guide curves (`500–2,500` guides; `< 1.0 mm` from scalp) | Simulating 100k strands stalls GPU |
| `groom_closest_guides` + `groom_guide_weights` | Curve `int3` + `float3` | Deterministic render-strand skinning to sim guides | Strands jitter/detach on fast turns |
| `groom_color` (opt) | Point `float3` | Linear `+/- 8–15%` melanin tint breakup | Synthetic monochrome wig look |

### Hybrid Groom / Cards LOD Ladder & Card Invariants
| LOD | Type | Budget | Shader / Alpha / Binding Rules |
| :--- | :--- | :--- | :--- |
| **LOD0 (`< 2.5 m`)** | Strand Groom | `40k–120k` strands (`8–16` CVs; lashes `200–400`, brows `800–1,800`) | Marschner / Principled Hair (`Melanin 0.05–0.95`, `Rough 0.28–0.42`, `Radial 0.35–0.55`); UE 5.7+ **Substrate Hair** or Legacy `MSM_HAIR` |
| **LOD1 (`1.5–4 m`)** | Decimated Strands OR High Cards | `15k–45k` strands (`1.4×` width comp) OR `25k–50k` tris cards | Bind via `GroomBindingAsset` (exact scalp topo match; `Use Cards` fallback per `ScreenSize` `1.0/0.45/0.20`) |
| **LOD2–3 (`> 4 m`/R6)** | Hair Cards + Cap | `8k–25k` tris (`LOD2`) -> `2k–6k` (`LOD3`) | **Masked + Dithered TAA** (NEVER full sorted translucent!); `<= 4` stacked alpha layers; PDO clamped `0.5–1.5 cm`; `Two-Sided` + dome normals |

- **Card UV & Maps**: Orient EVERY card UV strictly **`V = 0.0` (Root) -> `V = 1.0` (Tip)** across 4 passes (`HairCap`, opaque base, silhouette clumps, sparse flyaways). Bake 5 maps: `Alpha` (linear), `Depth/Height` (PDO), `Root-to-Tip`, `Strand ID`, `16-bit Tangent Flow`. Disable Nanite on hair cards.

## 2. Facial Topology, FACS 52+ & Dual-Track Multi-Layer Skin SSS
- **Topology & FACS Contract**: Concentric loops around `orbicularis oculi` (`>= 4–6` rings), `orbicularis oris` (`>= 5–6` rings), nasolabial fold, and brow (`Head` `25k–55k` tris SubD1, zero poles on lid/lip creases). Never deform approved Stage-2 `Basis`; isolate JCMs/expressions into reversible Shape Keys. Deliver **`52/52` non-zero ARKit FACS** (or MetaHuman RigLogic `100+`) + **3 dynamic wrinkle masks** (`Neutral/Compress/Stretch` for brow, crow's feet, nasolabial). Assert combined extremes (`jawOpen=1 + mouthSmile=1`, `eyeBlink=1 + browDown=1`) show **zero lid-through-cornea clip** and centered eyeball (`+/- 0.1 mm`)/TMJ jaw pivots.
- **Dual-Track Skin SSS & Thickness Mask**: Separate Epidermal (melanin), Dermal (hemoglobin blush), and Subdermal (deep warm scatter + subtle blue-violet lid veins). Keep delighted albedo linear `0.12–0.65` (zero baked specular/crease AO).
  - *Blender 5.x*: **Multi-Bounce Random-Walk SSS** (`[1.0, 0.35, 0.20] × 1.2–2.5 mm` real meters).
  - *UE 5.7+ Substrate (Prod)*: Substrate SSS Slab (cm Mean Free Path + `DualSpecular` `0.15–0.25`, `<= 64–96 B/px`).
  - *UE 5.5–5.6 Legacy*: `MSM_SUBSURFACE_PROFILE` (Burley cm profile) + tiled pore detail normal (`8–12 px/mm`).
  - **Linear Thickness/SSS Mask**: Ears/nostrils/lids/lips/finger webs `0.75–1.00`; cheeks/chin/neck `0.45–0.65`; bony forehead/nose bridge/zygoma/jaw **`0.18–0.35`** (kills candle-head glow!); sclera/teeth/hairline `0.00–0.05`.

### Facial Micro-Roughness & Pore Normal Zoning Table (Anti-Wax Law)
| Facial Zone | Roughness | Specular (`IOR Level`) | Pore / Micro-Normal Detail | Optical Rule |
| :--- | :--- | :--- | :--- | :--- |
| **T-Zone (Forehead, Nose)** | **`0.28–0.36`** (wet lobe `0.18–0.28`) | `0.45–0.55` (dual-lobe oil) | Open alar pores (`0.12–0.20 mm`) | Crisp oily specular catchlight; never flat scalar |
| **Cheeks & Jawline** | **`0.38–0.46`** | `0.35–0.42` | Medium pores (`0.18–0.28 mm`) | Add backlit vellus peach-fuzz (`Sheen 0.15–0.30`) |
| **Vermilion Lips** | **`0.18–0.32`** (moist) / `0.42` | `0.42–0.55` | Vertical micro-fissures (`0.25–0.40`) | High hemoglobin SSS (`0.75–0.90`); soft lip feather |
| **Eyelids & Under-Eye** | **`0.30–0.40`** | `0.38–0.48` | Fine horizontal creases (`0.08–0.14 mm`) | Faint cool vascular tint; subtle lid-margin wetness |
| **Neck, Ears & Clavicle** | **`0.42–0.52`** | `0.32–0.40` | Soft horizontal grain; low pore depth | High ear-cartilage backlight SSS; seamless neck UV |

## 3. 4-Layer Eye Assembly, Lashes & Oral Cavity (Uncanny-Valley Killers)
1. **4-Part Eye Assembly (Reject Single-Sphere Eyes)**:
   - **L1 Sclera + Concave Iris**: Recessed concave iris (`0.8–1.2 mm` behind limbus), dark limbal ring, radial stroma normal (`EyeRefraction` parallax in UE5), off-white sclera linear **`0.55–0.68`** (NEVER `1.0` glow-white!) with faint peripheral capillaries.
   - **L2 Cornea Shell**: Transparent convex dome (`~1.0–1.5 mm` bulge), **`IOR 1.376`**, **`Roughness 0.015–0.04`**, zero diffuse; **disable Nanite** on translucent cornea slot.
   - **L3 Tear-Line Meniscus & Caruncle**: Slim curved liquid bridge along lower lid margin + pink inner caruncle (`IOR 1.333`, `Roughness 0.02–0.06`). Missing tear-line glint reads immediately as "dead CG".
   - **L4 Eye-Socket AO Shell**: Soft translucent occlusion gradient tucked under upper lid casting shadow onto sclera (kills dead "doll eyes").
2. **Eyelashes & Brows**: Root `2–3` staggered curved upper lash rows inside tarsal margin; bind cleanly to blink morphs (`0` gap/clip at `0.5/1.0`); tapered alpha cards or Groom strands.
3. **Oral Cavity**: Dark interior mouth sock (`linear 0.02–0.04`) kills lip light-leaks. **Teeth**: warm ivory linear **`0.52–0.68`** (never `#FFFFFF`), `Roughness 0.12–0.22`, incisal translucency + gum-line AO. **Gums/Tongue**: wet pink gingiva (`Roughness 0.14–0.24`, high SSS) + papillated tongue (`0.22–0.36`).

## 4. UE 5.5–5.8 Modularity & Close-Up Sign-Off
- **UE 5.5–5.8**: Use **`Mutable`** for under-garment face culling (zero Z-fighting) & mesh/texture merging; enable **Nanite Skeletal Mesh** on opaque body/armor ONLY (never cornea/tear-line/lashes/hair cards); maintain **UE 5.6+ native MetaHuman Creator** parity when authoring engine-first heads.
- **Mandatory Sign-Off (`85–105 mm`, `MediaResolution: "high"`)**: Verify (1) dual eye catchlights + wet tear-line glint, (2) nose/ear red SSS vs bony forehead separation, (3) T-zone vs cheek micro-roughness gradient, (4) clean `eyeBlink`/`jawOpen`/`mouthSmile` zero-clip, (5) seamless neck UV/normal/albedo parity.
