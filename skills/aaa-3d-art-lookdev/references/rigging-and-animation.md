# 3D Rigging, Deformation, Animation, Cloth Simulation & Retargeting Reference

Load for Stage 5 of `aaa-3d-art-lookdev` (rigging, skinning, pose assets, animation, retargeting, or cloth/physics across Blender 5.x, DAZ, and UE 5.5–5.8). Cross-ref `./character-groom-and-facial.md` for FACS/Mutable and `3d-graphics-rigor/references/realtime-shaders-and-solvers.md` for XPBD/Chaos math.

## 1. Unit-Scale Law, Skeleton & Deformation Topology
- **Unit-Scale Law (Prevents `100×` Cloth & `10,000×` Light Breakdown)**:
  - **Default (`scale_length = 1.0`, `1 BU = 1 m`)**: Mandatory for ALL Blender Cloth (`BKE_cloth.cc`), Force Field, Soft-Body, and Cycles radiometry scenes. Convert to UE5 cm on export: FBX `apply_unit_scale=True, global_scale=1.0`; Alembic `global_scale=100.0`.
  - **Legacy CM-Locked Exception (`scale_length = 0.01`, `1 BU = 1 cm`)**: Use ONLY when directly matching a cm-locked external skeletal contract (e.g., raw DAZ G9 `SKEL_UE5_F` rig import); never run raw `BKE_cloth` at `0.01`, and multiply Cycles light watts `×10,000`.
- **Deformation Topology Gate (Pre-Skinning)**:
  - Place **3-loop joint topology** (center crease + 2 close support loops, diamond/fan collapse on inner bend) at elbows, knees, shoulders, wrists, ankles, and knuckles so `90°–135°` bends hold volume without drinking-straw collapse.
  - Place **concentric edge loops** around eyes, eyelids, nasolabial folds, and mouth (`orbicularis oculi / oris`) for clean FACS deformation.
- **Skeleton-Agnostic Contract (`SKEL_UE5_F` / MetaHuman / DAZ G9)**:
  - Lock target skeleton naming (`root` at `(0,0,0)`, `pelvis`, `spine_01..05`, `neck_01..02`, `head`, `clavicle/upperarm/lowerarm/hand_l/r`, `thigh_l/r`, `thigh_twist_01/02_l/r`, `calf_l/r`, `calf_twist_01/02_l/r`, `foot_l/r`, `ball_l/r`, optional `breast_l/r`), applied transforms (`scale=(1,1,1)`), and mirrored L/R bone rolls so IK never flips knees/elbows.
  - Normalize weights (`sum == 1.0`), clamp max influences (`<= 4` standard / `<= 8` Ultra UE5), verify zero unweighted vertices, and smoothly grade `0->100%` twist-bone falloff (no candy-wrapper collapse).
  - **Barefoot Body & High-Heel Contract**: Keep base body bare, watertight, complete 5-toe topology (zero merged underwear/stockings/shoes). Bind footwear to the exact character skeleton with paired `PoseAsset` (`foot_l/r` plantarflexion + `ball_l/r` toe-leveling) and calibrated `ShoesHeightOffsetCM`, verifying `z == 0` floor contact (`< 0.5 mm` hover/clip).
  - **Non-Destructive Morphs & JCMs**: Never warp an approved Stage-2 `Basis` silhouette; isolate corrective shapes/JCMs and fit offsets into reversible Shape Keys / Morph Targets (`52/52` non-zero ARKit FACS morphs + eye/jaw pivots for faces).

## 2. Animation Craft Principles & Technical Curve Hygiene
- **Physical Animation Craft (Anti-"Robotic CG" Laws)**:
  - **Weight & Center of Mass (CoM)**: Project CoM cleanly over support polygon during static/slow stances; shift hips laterally before lifting a foot (anticipation + weight transfer).
  - **Arcs & Timing/Spacing**: Move limbs along smooth spatial arcs using ease-in/ease-out Bezier handles (never flat linear interpolation except mechanical pistons).
  - **Follow-Through & Overlap**: Drive secondary elements (hair, ribbons, skirts, breast/soft-tissue, wrists) with `2–6` frames of inertial lag behind pelvis/chest motion.
  - **Contact Lock**: Planted feet/hands must hold **`< 2 mm` floor-slide drift** during stance phase with **`z >= 0`** zero ground penetration.
- **Curve & NLA Hygiene**:
  - Use `QUATERNION` rotation on 3-DOF limbs/hips/head with shortest-arc continuity (`dot(q_{t-1}, q_t) >= 0`); if Euler is forced, run `bpy.ops.graph.euler_filter`.
  - Bake constrained/IK rigs on an export copy before FBX (`visual_keying=True`, step `1`, `clear_constraints=True`), confirming exact frame range, FPS (`30`/`60`), and clean floor-plane Root Motion.

## 3. UE 5.5–5.8 Engine-First Rigging & Animation Ecosystem
- **Skeletal Editor (Production-Ready 5.5+)**: Direct in-engine weight painting, bone editing, and skin correction without mandatory DCC round-tripping.
- **Modular Control Rig & Sequencer**: Assemble biped/quadruped/vehicle rigs from reusable rig modules; combine with **5.6+ Sequencer non-destructive animation layers & Motion Trails** for in-engine polish.
- **AnimNext (UAF) & Motion Matching**: Check project graph target—legacy `AnimBlueprint` vs **AnimNext** (UE 5.5–5.8 native animation evaluation/rigging framework); verify `IKRig`/`IKRetargeter` chains, pelvis scaling, and foot-lock IK goals against local headers (`doc-sniffer` `probe-local.js ue5`).
- **Mutable**: Automate hidden-body clipping masks under layered clothing and runtime skeletal mesh section merging.

## 4. Cloth Simulation, Chaos vs. Alembic `GeometryCache` & Anti-Stuck-Frame Gate
| Cloth Delivery Path | Best Use Case | Hard Constraint / Verified Settings |
| :--- | :--- | :--- |
| **Blender Cloth -> UE5 Alembic `GeometryCache`** | 100% deterministic automated cinematics, couture showcases, Python-driven UE5 QA | UE 5.5+ Python exposes `ClothingAssetCommon.cloth_configs` as read-only (no Python Chaos factory). Use `scale_length=1.0` -> `alembic_export(global_scale=100.0, uvs=True, normals=True, face_sets=True)` -> UE5 `AbcImportSettings` + `AlembicImportType.GEOMETRY_CACHE`, `AbcConversionPreset.CUSTOM`, `rotation=(90,0,0), scale=(1,-1,1), flip_u=False, flip_v=True` -> **`0.00 mm`** alignment! |
| **UE5 Chaos Cloth / Panel Cloth Editor** | Interactive real-time gameplay capes, skirts, jackets responding to player locomotion | Author via UE5 `ChaosClothAsset` dataflow graph (skin-normal offset `+1.5–2.0 mm`, low-res proxy sim mesh driving high-res render mesh via proxy deformer; avoid per-pixel self-collision on >5k sim tris) |

- **Blender Cloth Critical Guards (P0)**:
  - **`bmesh` Pin Group Trap**: ALWAYS call **`bm.verts.index_update()`** before reading `v.index` on newly created `bmesh` vertices (otherwise `v.index == -1` and `vg.add([-1], ...)` silently drops the Pin group!), and assert `-1 not in pin_indices and len(pin_indices) >= N`.
  - **Fast Non-Destructive Baking**: Solve at `scale_length = 1.0` meters; keep thin garments single-layer (NO `Solidify` during sim or export); remove/do not mount `Subsurf` during baking (prevents `8–10×` BVH slowdown); run a **single** `ptcache.bake(bake=True)` (never frame-loop AND call `bake()`), then append visual `Subsurf` AFTER baking finishes.
  - **Cache Persistence**: Standalone CLI `.blend` deliverables that must reopen with playable baked Cloth caches MUST save via `bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)` (`libraries.write()` drops active window scene & point caches).
- **Anti-Stuck-Frame Hash Gate (Mandatory)**:
  - Scrub UE5 GeometryCache frames via `gc_comp.tick_at_this_time(t, True, False, True)` and capture a multi-keyframe verification strip spanning distinct motion phases (rest -> contact/wind -> extreme bend -> recovery).
  - Run `visual_asset_preflight.py --frames-dir <dir>` (SHA-256 consecutive frame check): **immediately FAIL** if consecutive expected-motion frames share an identical hash (catches frozen PIE/Sequencer/cache ticks). Visually inspect the `2×2` strip via `read_file`.
