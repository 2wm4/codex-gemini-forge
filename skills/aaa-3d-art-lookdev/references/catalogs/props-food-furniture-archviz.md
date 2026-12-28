# Food, Furniture, Interior ArchViz & Everyday Hero Props Reference

Load alongside `../modeling-and-lookdev.md` for culinary/food assets, furniture/upholstery, high-precision interior architecture (ArchViz), or everyday hero objects (liquid vessels, electronics, books/packaging).

---

## 1. Food & Culinary Lookdev / Micro-Structure (Anti-Wax Law)
Food reads as plastic immediately if roughness is uniform or SSS is flat skin-like. Author **multi-zone layered SSS** + **high-contrast matte-vs-wet-glaze masks**:

| Food Class | SSS Mean Free Path (mm) & Direction | Base vs. Wet-Glaze Coat Recipe | Micro-Geometry / Surface Tell |
|---|---|---|---|
| **Juicy Fruit / Grapes / Jelly** | Long `5-15 mm` forward-anisotropic (`g=0.4-0.7`, saturated tint) | Skin `Rough 0.25-0.42` + bloom dust (`Sheen 0.3-0.5` grapes) OR wet pulp (`Coat 0.8-1.0`, `CoatRough 0.03-0.08`) | Translucent flesh edge gradient; bruised/speckled color breakup |
| **Raw Fish / Sashimi** | Layered `3-6 mm` SSS + opaque white fat striations (`0.5 mm`) | Lean flesh `Rough 0.28-0.38` + localized moisture oil coat (`IOR 1.46`, `CoatRough 0.04-0.10`) | Anisotropic muscle-fiber directional micro-normal along cut plane |
| **Seared Meat / Steak** | Dual-zone: charred crust `0.3-0.5 mm` vs interior myoglobin `2-4 mm` | Porous seared crust (`Rough 0.55-0.78`) vs pooled oil/jus crevices (`Coat 0.8-1.0`, `CoatRough 0.03-0.10`, **`IOR 1.47`**) | Never coat uniformly—mask wet oil strictly to fat pockets & grooves |
| **Bread / Pastry / Cake** | Crust `0.5-1.0 mm`; open crumb `1.0-2.5 mm` | Matte flour/crumb (`Rough 0.72-0.90`, `Coat 0.0`) vs egg-wash/sugar glaze (`Coat 0.7-0.9`, `CoatRough 0.08-0.18`, `IOR 1.48`) | Open-cell Voronoi crumb pores (displacement + cavity AO); flour sheen |
| **Cheese / Butter / Sauces** | Soft isotropic `2-5 mm` warm yellow-orange scatter | Soft fat sheen (`Rough 0.30-0.50`) + melted pool low-roughness transitions (`0.08-0.18`) | Micro knife-scrape streaks, trapped air pockets, softened `1-3 mm` edges |

- **Micro-Crystals, Condensation & Steam**:
  - **Salt/Sugar**: Scatter faceted GeoNodes crystals (`0.2-1.2 mm`, `IOR 1.54`, `Rough 0.05`) or sharp micro-sparkle normals—never flat white dots.
  - **Cold Condensation**: Instance varied droplets (`0.3-2.5 mm`) via GeoNodes with physical **contact angles (`60-110 deg`)** + vertical gravity drip streaks wiping clear low-roughness paths through frost/mist.
  - **Hot Steam**: Slow curl-noise wisps (`0.15-0.45 m/s`, opacity `0.06-0.18`)—reject thick opaque cartoon smoke.

---

## 2. Furniture, Upholstery & Cabinetry Craft (Ergonomics + Joinery)
A `5 cm` ergonomic error or cross-grain UV breaks realism immediately in gameplay and ArchViz:

### 2.1 Non-Negotiable Ergonomic Dimension Lock (cm)
| Item | Real Dimensions (`cm`) | Critical Functional Clearances |
|---|---|---|
| **Dining / Task Chair** | Seat H `44-46`, depth `42-48`, backrest `80-95` | `26-30 cm` knee clearance under table apron |
| **Sofa / Lounge** | Seat H `40-44`, depth `85-100`, armrest `60-68` | Cushion depth `55-65 cm`; back pitch `100-110 deg` |
| **Dining / Work Desk** | Top H `72-76`, slab thickness `2.0-4.5` | Min `60 cm` width per seated person |
| **Coffee / Side Table** | H `38-45` (coffee) / `50-60` (side) | `40-45 cm` walkway gap from sofa edge |
| **Kitchen Counter / Bar** | Counter H `85-90`, depth `60-65`; bar `105-110` | Upper cabinet bottom `45-55 cm` above counter |
| **Bed / Wardrobe** | Mattress top `45-55`, `150x200` / `180x200`; wardrobe D `60` | Base toe-kick `8-10 cm` H x `5-8 cm` D |

### 2.2 Upholstery, Wood Grain UV Lock & Joinery Laws
- **Soft-Goods Gravity & Tailoring**: Replace box cushions with gentle crown (`10-25 mm`) + subtle lived-in center seat sag (`5-12 mm`), radial star-folds around recessed tufting buttons, real **piping/welting tubes (`4-8 mm` dia)**, and **`0.8-1.5 mm` topstitching grooves + thread relief**.
- **Leather & Fabric Wear**: Polish contact zones (seat center, armrest tops) to `Rough 0.25-0.38` vs matte dry crevices `0.50-0.68` + fine grain micro-normal.
- **Wood Grain Long-Axis UV Lock (P0 Craft Rule)**: Orient UV islands on EVERY leg, rail, stile, miter frame, and plank so wood grain runs strictly along the **longest structural member**; vary plank-to-plank UV offset + `+/- 6%` linear tint/roughness.
- **Physical Joinery Shadow Gaps**: Separate doors, drawers, slats, and frame-to-fabric junctions with real **`0.5-1.5 mm` beveled gaps** (never weld carpentry into airtight solid blocks).

---

## 3. High-Precision Interior Architecture & ArchViz
Complement `../environment-vfx-and-scans.md` (open-world kits) with close-range interior rigor:
1. **Trim & Reveal Gaps**: Model real **baseboards (`80-150 mm`)**, ceiling shadow channels, door/window jamb rebates, **`2-5 mm` architectural Reveal Gaps** between wall panels/ceilings/frames, and `3-6 mm` door/hinge clearances.
2. **Double-Glazed / Low-E Windows**: Author dual panes (`4-6 mm` x 2 + `12-16 mm` air gap) with subtle **iron-green Beer-Lambert edge tint**, dark aluminum spacer bar, EPDM rubber gaskets (`Rough 0.55-0.70`), and exterior sill drip grooves.
3. **Anti-Tiling Floors, Tiles & Walls**: Stagger planks/tiles (`1/3` or random bond) with `1.5-3.0 mm` recessed grout (`Rough 0.80-0.92`); break mirror-flat CG floors via **Per-Tile UV randomization + `0.2-0.8 deg` micro-tilt normal variation**. Painted drywall needs fine roller micro-orange-peel roughness (`0.55-0.78`, normal `0.05-0.12`).
4. **Interior Daylight Hygiene**: Place **Cycles Light Portals** outside windows (`2-4x` variance cut); in UE5 Lumen disable `Cast Shadow` on thin window panes so skylight/sunlight feed GI cleanly at indoor `EV100 6.8-7.6`.

---

## 4. Everyday Hero Props (Liquid Vessels, Electronics, Paper/Books)
1. **Glass + Liquid Meniscus Overlap Law (CRITICAL Raytracing Rule)**:
   - NEVER leave an air gap (fake double total-internal-reflection dark ring) OR coplanar coincident faces (Z-fighting black noise) between liquid and inner glass wall!
   - **Correct Geometry**: Expand liquid outer shell **`+0.1-0.3 mm` INTO the glass inner wall** (glass `IOR 1.52`, liquid `IOR 1.333-1.36`) and model a **concave capillary meniscus** (`1.5-3.0 mm` rim climb) + optional micro bubbles or ice (`IOR 1.309`).
2. **Consumer Electronics & Industrial Design**: Separate **bead-blasted anodized aluminum** (`Metallic 1.0`, isotropic `Rough 0.24-0.36`, `0.2-0.6 mm` diamond chamfer) from **brushed metal** (`Aniso 0.5-0.8` UV-tangent aligned). Author silkscreen legends via **Roughness/Coat contrast** over matte polymer (`Rough 0.42-0.58`), place recessed translucent **diffuser lenses** over LEDs, and recess active display emissive layers `0.3-0.8 mm` behind anti-glare cover glass (`Rough 0.04-0.12`).
3. **Books, Paper & Packaging**: Add micro-stepped page-block ridges, spine hinge grooves (`1-2 mm`), corner wear (`0.5-1.5 mm`), gentle gravity curl, and matte uncoated fiber paper (`Rough 0.72-0.90`, `Coat 0.0`) contrasted with spot-UV gloss print (`Coat 0.7-0.9`, `CoatRough 0.08`).
