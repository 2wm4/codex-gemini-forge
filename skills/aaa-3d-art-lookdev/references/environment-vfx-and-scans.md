# Open-World Environment, Nanite Foliage, Real-Time VFX & Reality Capture

Load for open-world architecture, modular kits, vegetation, real-time VFX (art & runtime budgets), photogrammetry/LiDAR scans, OpenUSD/MaterialX, or 3DGS assets. Defer HLSL/Niagara physics math to `3d-graphics-rigor`.

## 1. Open-World Modular Kits, Trim Sheets & Virtual Texturing
1. **Metric Grid, Lumen Thickness & Pivot Discipline**:
   - Snap modular walls/floors/facades to strict grids (`10/25/50/100/200/400 cm` footprints; ceilings `300–400 cm`, doors `100–120 × 210–240 cm`). Keep architectural walls **`>= 20–30 cm` thick** so UE5 software/HWRT Lumen GI never leaks light.
   - Place pivots at bottom-corner grid intersections `(0,0,0)` for `0.0 mm` `90-deg` snap alignment; interlock junctions with `5–15 mm` overlap trim skirts.
2. **Trim Sheet + Mesh Decal + Height-Lerp Triad**:
   - Never unique-bake 4K maps per modular wall. Author **world-scale tileables** (`2×2 m` or `4×4 m` at `5.12–10.24 px/cm`) + **1–2 4K Trim Sheets** (moldings/bevels/vents/panels) + **Deferred `DBuffer` Mesh Decals** (floating `1–3 mm` over base geo for cracks, rivets, grunge, signage).
   - Blend `2–4` tileables via **Height-Lerp Vertex Blending** (crisp heightmap contrast, never soft linear mush) + **45-deg Face-Weighted Normals** on `5–15 mm` chamfers.
3. **RVT, SVT, World Partition, PCG & HLOD Budgets**:
   - **RVT (Runtime Virtual Texture)**: Blend ground-contact props/rocks into terrain albedo/roughness/normal (`15–40 cm` world-Z height fade) to kill sharp ground seams.
   - **SVT (Streaming Virtual Texture)**: Required for large UDIM hero props or `>= 4K` world atlases (`<= 1,500–2,500 MB` scene streaming pool at 1440p/4K).
   - **World Partition, PCG & HLOD0–3**: Partition cells (`128–256 m`, loading range `256–512 m`) with clean HLOD tiers (Instanced -> Merged -> Simplified -> Impostor); pair **UE 5.6+ Fast Geometry Streaming** + **UE 5.7+ Production-Ready GPU PCG**; keep non-Nanite opaque draws `<= 2,500–4,000` and consolidate Master Material count to keep Nanite material bins tight.

## 2. Nanite, UE 5.7–5.8 Nanite Foliage & Masked Vegetation
| Asset Type | Nanite Policy | Material / Alpha / Overdraw Contract | Violation Failure Mode |
| :--- | :--- | :--- | :--- |
| **Opaque Arch / Rocks / Scans** | **ENABLE Nanite** (Fallback Rel Error `1.0–2.0`) | Consolidate Master Materials; cap WPO via `WorldPositionOffsetDisableDistance` (`30–60 m`); bound Nanite Displacement | Material-bin bloat; WPO breaks cluster caching |
| **Translucent Meshes** (glass, water, organza, decals) | **DISABLE Nanite** (`nanite_settings.enabled = False`) | Separate translucent slots onto non-Nanite meshes or disable Nanite | Silent invisibility or broken depth sorting |
| **UE 5.7–5.8 Nanite Foliage & PVE** (hero trees, dense forests) | **ENABLE Nanite Foliage** (near-field full 3D leaf tris + **voxelized far/mid-field**) | Author 3D leaf geometry / Procedural Vegetation Editor (avoid giant alpha cards); set `WPO Disable Distance` (`30–60 m`) + `Two-Sided Foliage` SSS | Huge masked alpha cards inflate programmable rasterizer `3–6×` |
| **Legacy / Cross-Engine Foliage** (UE 5.5–5.6 / Unity) | Non-Nanite LOD0–3 + Billboard LOD4 | `Masked` (`Alpha Clip 0.35–0.50`, NEVER translucent); trim cards tightly (`<= 25%` empty alpha); **Mip-Alpha Preservation**; per-instance hue/roughness (`0.35–0.65`) + dome vertex normals | Harsh dark backfaces, vanishing distant trees, severe overdraw |

## 3. Real-Time VFX Art Craft & Performance Budgets (Niagara / Shaders)
*(Solver/HLSL math -> `3d-graphics-rigor`; art timing, flipbooks & runtime budgets live here.)*
1. **Silhouette & Timing Readability**:
   - Enforce **3-stage evolution**: crisp **Ignition** (`2–5` frames) -> high-contrast **Peak Body** (bright core vs dark smoke silhouette) -> soft **Dissipation** with temperature shift (white-yellow -> orange -> cool charcoal).
   - Never rely on bloom alone; pair `10–80` nit emissive core spikes (ACES/AgX) with opaque/dark smoke framing and subtle local light flicker.
2. **Flipbooks, Optical-Flow Motion Vectors & 6-Way Lightmaps**:
   - Pack fluid/fire/smoke flipbooks (`6×6` or `8×8`, `1K–2K` atlas, `BC7` or channel-packed `R=Alpha, G=Temp/Emissive, B=Depth/AO`) + **`RG` 2D Optical-Flow Motion Vector map** + optional **6-Way Lightmap** (directional smoke self-shadowing) for smooth sub-frame UV blending at 120 Hz or slow-mo.
3. **Hard Runtime VFX Budgets**:
   - **Quad Overdraw Ceiling**: Cap stacked translucent particles at **`<= 3–4` overlapping layers** (`Quad Overdraw` view green-yellow; zero white/magenta spikes over `>15%` viewport).
   - **Sub-UV Cutout Geometry**: Use 6–8 vertex Niagara cutout meshes instead of 4-vert quads to cut `30–60%` empty transparent pixel fill-rate.
   - **GPU vs CPU Emitters**: Run high-count ambient FX (`500–50,000` sparks/rain/ash) on **Niagara GPU Sim** with **`Fixed Bounds`**; reserve CPU sim strictly for low-count collision bursts (`<= 100–300` particles).
   - **Depth-Fade & Sorting**: Apply `DepthFade` (`10–40 cm`) on ground-intersecting smoke/mist/foam; set explicit `TranslucencySortPriority` for concentric bursts (core -> shockwave -> smoke).

## 4. Reality Capture, Photogrammetry / LiDAR, OpenUSD & 3DGS Boundary
1. **Cross-Polarized Capture & Delighting**:
   - Shoot under flat overcast OR **Cross-Polarized Strobe/Ring** (`90-deg` orthogonal polarizer on light vs lens) with Macbeth ColorChecker + physical scale bar.
   - **Delighting Gate**: Strip directional cast shadows, sky-blue cavity tint, and residual specular glare via baked AO + Bent Normal + multi-angle delighting. Delighted albedo MUST sit within linear **`0.02–0.80`** with even luminance across opposing faces.
   - **Reconstruction & OpenUSD/Interchange**: Align LiDAR metric mesh + photogrammetry textures -> watertight **Nanite scan** (`P1_Nanite_Env_Scan`) OR retopo LP + **`16-bit` Normal/Disp/AO + `8-bit` sRGB Delighted BaseColor + Roughness**. Export OpenUSD with explicit `metersPerUnit = 1.0`, `upAxis = "Z"`, MaterialX (`open_pbr_surface`), and check `Interchange.FeatureFlags.Import.FBX` in UE 5.5+.
2. **3D Gaussian Splatting (3DGS) Controlled Production Boundary (STRICT)**:
   - **PERMITTED**: (a) Distant static vistas / skybox domes / out-of-bounds backdrops (`> 50 m`), (b) Stage-0 lookdev/location reference proxies, (c) Surface reconstruction source via **2DGS / SuGaR / GOF mesh extraction -> standard PBR retopo + delighting**.
   - **FORBIDDEN (P0 BLOCK)**: NEVER ship raw 3DGS as relightable Hero characters, interactive/deforming props, or dynamic MegaLights/Lumen foreground meshes. Raw 3DGS bakes view-dependent spherical-harmonics lighting, breaks dynamic shadow casting/reception, lacks physical roughness/SSS/BRDF response, pops on close alpha-sorting, and burns `50–300 MB` VRAM per dense splat asset.
