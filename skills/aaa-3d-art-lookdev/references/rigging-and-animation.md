# 3D Rigging, Retargeting, Animation & Physics Reference

Load this pack when executing Stage 5 of `aaa-3d-art-lookdev` (character/prop rigging, skeletal binding, pose assets, animation sequences, motion retargeting, or cloth/physics verification across Blender, DAZ, and UE5).

## 1. Skeleton, Bind-Pose & Weight Invariants (Blender -> UE5 / DAZ)
- **Contract & Units Lock**: Verify target skeleton naming conventions (e.g., UE5 `SKEL_UE5_F` / Manny / Quinn: `root`, `pelvis`, `spine_01..05`, `thigh_l/r`, `thigh_twist_01/02_l/r`, `calf_l/r`, `foot_l/r`, `ball_l/r`), consistent units (`scale_length = 0.01`, `1 BU = 1 cm` for UE5), applied transforms (`location=(0,0,0)`, `rotation=(0,0,0)`, `scale=(1,1,1)`), and Z-up forward axis (`-Y` or `+Y` matching engine contract).
- **Bone Roll & Symmetry**: Inspect local bone axes and bone rolls before skinning or retargeting; mirrored L/R chains must maintain consistent bend-axis polarity so procedural poses and IK solvers never invert knees, elbows, or ankles.
- **Weight Integrity**: Normalize all vertex weights (`sum == 1.0`), clamp maximum influences per vertex (`<= 4` standard / `<= 8` high-tier UE5 skeletal meshes), verify zero unweighted stray vertices, and keep twist bones (`thigh_twist_*`, `calf_twist_*`, `upperarm_twist_*`, `lowerarm_twist_*`) smoothly distributed to prevent candy-wrapper collapse.
- **Non-Destructive Morphs & JCMs**: Never inflate or warp an approved Stage-2 `Basis` silhouette to hide collision or fit issues. Isolate corrective shapes and fit offsets into reversible Shape Keys / Morph Targets (zero `Basis` drift), and verify `52/52` non-zero ARKit FACS morphs + eye/jaw pivots for facial rigs.

## 2. Animation Curves, Constraints & Root Motion (Blender)
- **Rotation Continuity**: Prefer `QUATERNION` rotation mode for 3-DOF limbs/hips/head to prevent Euler gimbal lock and 180° quaternion-sign flips (`make_compatible` / shortest-arc dot check across adjacent keyframes). If Euler is required by an exporter, enforce explicit rotation order and run discontinuity filtering (`bpy.ops.graph.euler_filter`).
- **Constraint & NLA Baking**: Before FBX export, bake constrained/IK rigs cleanly (`visual_keying=True`, explicit frame step `1`, `clear_constraints=True` on export copy), verify exact start/end frame bounds and target FPS (`30` or `60`), and verify Root Motion (`root` bone stays projected cleanly on floor plane with continuous velocity—no single-frame teleportation or residual pelvic offset).

## 3. High-Heel Poses, Footwear & UE5 `IKRig` / `ControlRig`
- **PoseAsset & Grounding Parity**: Pair rigged footwear/props bound to the exact character skeleton with matching `PoseAsset` records (e.g., `foot_l/r` plantarflexion + `ball_l/r` toe-leveling angles) and calibrated vertical offset (`ShoesHeightOffsetCM`), ensuring floor contact (`z == 0`) with zero heel hover and zero sole clipping.
- **UE5 `IKRig` / `IKRetargeter` / `ControlRig`**: Verify source/target retarget chains, pelvis height scaling, foot-lock IK goals, and `AnimSequence` bone-track compression settings after import; check against local UE5 headers (`doc-sniffer` `probe-local.js ue5`) before scripting `IKRig` / `ControlRig` / `AnimNext` Python/C++ APIs.

## 4. Dynamic Cloth / Physics & Anti-Stuck-Frame Verification Gate
- **Physical Cloth / Soft-Body Stability**: Verify solver substeps, rest-length equilibrium, collision thickness/margin, and pinned vertex groups under both gentle idle sway and extreme articulation (`90°–135°` knee/hip/ankle/shoulder bends). Reject tunneling, jittering, or unbounded stretch.
- **Anti-Stuck-Frame Hash Gate (Mandatory)**:
  - Never treat a single static A-Pose/T-Pose or unverified screenshot burst as dynamic animation sign-off.
  - Capture a multi-keyframe verification strip spanning distinct motion phases (rest -> contact/loading -> extreme bend -> recovery).
  - Compute SHA-256 / MD5 hashes of captured frames (or pixel diffs between consecutive frames): **immediately FAIL** if consecutive expected-motion frames produce identical hashes (catches frozen PIE/sequencer ticks such as stuck frame `[2]`).
  - Visually inspect the multi-frame contact sheet via `read_file` for foot sliding, ankle/wrist flips, interpenetration, and silhouette preservation.
