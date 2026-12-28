# 3D Rigging, Deformation, Animation, Cloth Simulation & Retargeting Reference

Load this pack when executing Stage 5 of `aaa-3d-art-lookdev` (character/prop rigging, skeletal binding, pose assets, animation sequences, motion retargeting, or cloth/physics verification across Blender, DAZ, and UE5).

## 1. Unit-Scale Law, Skeleton & Deformation Topology
- **Unit-Scale Law (Prevents `100×` Cloth & `10,000×` Light Breakdown)**:
  - **Default (`scale_length = 1.0`, `1 BU = 1 m`)**: Mandatory for ALL Blender Cloth (`BKE_cloth.cc`), Force Field, Soft-Body, and Cycles physical radiometry scenes. Convert cleanly to UE5 cm at export: FBX `apply_unit_scale=True, global_scale=1.0`; Alembic `global_scale=100.0`.
  - **Legacy CM-Locked Skeletal Exception (`scale_length = 0.01`, `1 BU = 1 cm`)**: Use ONLY when directly matching a cm-locked external skeletal contract (e.g., raw DAZ G9 `SKEL_UE5_F` rig import without re-scaling); never run raw `BKE_cloth` at `0.01`, and multiply Cycles light watts by `10,000`.
- **Deformation Topology Rules (Before Skinning)**:
  - Place **3-loop joint topology** (center crease loop + 2 close support loops, diamond/fan collapse on inner bend if needed) at elbows, knees, shoulders, wrists, ankles, and finger knuckles so `90°–135°` bends preserve volume instead of collapsing like a bent drinking straw.
  - Place **concentric edge loops** around eyes, eyelids, nasolabial folds, and mouth (`orbicularis oculi / oris`) for clean facial FACS deformation.
- **Skeleton, Bone Roll & Weight Integrity**:
  - Verify target skeleton naming conventions (e.g., UE5 `SKEL_UE5_F` / Manny / Quinn: `root`, `pelvis`, `spine_01..05`, `thigh_l/r`, `thigh_twist_01/02_l/r`, `calf_l/r`, `calf_twist_01/02_l/r`, `foot_l/r`, `ball_l/r`), applied transforms (`loc=(0,0,0), rot=(0,0,0), scale=(1,1,1)`), and consistent L/R bone rolls so IK/poses never invert knees/elbows.
  - Normalize vertex weights (`sum == 1.0`), clamp max influences (`<= 4` standard / `<= 8` high-tier UE5), verify zero unweighted vertices, and smoothly grade twist bones to prevent candy-wrapper collapse.
  - **Non-Destructive Morphs & JCMs**: Never warp an approved Stage-2 `Basis` silhouette; isolate corrective shapes and fit offsets into reversible Shape Keys / Morph Targets, verifying `52/52` non-zero ARKit FACS morphs + eye/jaw pivots for faces.

## 2. Animation Craft Principles & Technical Curve Hygiene
- **Physical Animation Craft (Anti-"Robotic CG" Laws)**:
  - **Weight & Center of Mass (CoM)**: Keep projected CoM over the support polygon during static/slow poses; shift hips laterally before lifting a foot (anticipation + weight transfer).
  - **Arcs & Timing/Spacing**: Limbs move in smooth spatial arcs (not straight linear shortcuts); use ease-in/ease-out Bezier handles (never default constant-velocity linear interpolation except mechanical pistons).
  - **Follow-Through & Overlap**: Drive secondary elements (hair, ribbons, skirts, breast/soft-tissue, hands/wrists) with `2–6` frames of inertial lag behind the pelvis/chest root motion.
  - **Contact Lock**: Planted feet/hands must show zero floor sliding (`< 2 mm` drift during stance phase) and zero ground penetration (`z >= 0`).
- **Curve & NLA Hygiene**:
  - Use `QUATERNION` rotation mode on 3-DOF limbs/hips/head with shortest-arc sign compatibility (`dot(q_{t-1}, q_t) >= 0`); if Euler is required, run `bpy.ops.graph.euler_filter`.
  - Bake constrained/IK rigs cleanly before FBX export (`visual_keying=True`, step `1`, `clear_constraints=True` on export copy), verifying exact frame range, FPS (`30`/`60`), and clean Root Motion on the floor plane.

## 3. High-Heel Poses & UE5 `IKRig` / `ControlRig`
- **PoseAsset & Grounding Parity**: Pair rigged footwear bound to the exact character skeleton with matching `PoseAsset` records (`foot_l/r` plantarflexion + `ball_l/r` toe-leveling) and calibrated `ShoesHeightOffsetCM`, verifying `z == 0` floor contact with zero heel hover or sole clipping.
- **UE5 Retargeting**: Verify source/target retarget chains, pelvis height scaling, foot-lock IK goals, and `AnimSequence` compression settings; check local UE5 headers (`doc-sniffer` `probe-local.js ue5`) before scripting `IKRig` / `ControlRig` / `AnimNext`.

## 4. Blender Cloth Simulation, UE5 Alembic `GeometryCache` & Anti-Stuck-Frame Gate
- **`bmesh` Pin Group Guard (P0)**: Always call **`bm.verts.index_update()`** before reading `v.index` on newly created `bmesh` vertices (otherwise `v.index == -1` and `vg.add([-1], ...)` silently drops the entire Pin group!), and assert `-1 not in pin_indices and len(pin_indices) >= N`.
- **Fast, Non-Destructive Cloth Baking**:
  - Solve in `scale_length = 1.0` meters; keep thin garments single-layer (NO `Solidify` during sim or export); remove/do not mount `Subsurf` during baking (prevents 8–10× BVH slowdown).
  - Run a **single** `ptcache.bake(bake=True)` (never loop frames AND call `bake()`), then append visual `Subsurf` AFTER baking finishes.
  - For standalone CLI `.blend` deliverables that must open with playable baked Cloth cache, save with `bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)` (unlike `libraries.write()`, which drops active window scene & point caches).
- **Blender -> UE 5.5 Automated Dynamic Cloth (`Alembic GeometryCache`)**:
  - UE 5.5 Python exposes `ClothingAssetCommon.cloth_configs` as read-only (no Python Chaos cloth factory); use **Alembic `GeometryCache`** for 100% deterministic automated playback:
    - Blender export (`scale_length=1.0`): `bpy.ops.wm.alembic_export(filepath=..., global_scale=100.0, uvs=True, normals=True, face_sets=True)`.
    - UE 5.5 import: `AbcImportSettings` + `AlembicImportType.GEOMETRY_CACHE`, `AbcConversionPreset.CUSTOM`, `rotation=(90, 0, 0)`, `scale=(1, -1, 1)`, `flip_u=False`, `flip_v=True` -> verified **`0.00 mm`** alignment with FBX static meshes!
    - Scrub frames in UE5 Python via `gc_comp.tick_at_this_time(t, True, False, True)`.
- **Anti-Stuck-Frame Hash Gate (Mandatory)**:
  - Capture a multi-keyframe verification strip spanning distinct motion phases (rest -> contact/wind -> extreme bend -> recovery).
  - Hash captured frames (SHA-256 / MD5): **immediately FAIL** if consecutive expected-motion frames produce identical hashes (catches frozen PIE/sequencer/cache ticks). Visually inspect the strip via `read_file`.
