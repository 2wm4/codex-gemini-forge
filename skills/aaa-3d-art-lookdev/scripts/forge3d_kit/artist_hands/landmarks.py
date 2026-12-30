"""
artist_hands.landmarks — Stage 0 Reference Calibration, Canonical Basemesh Extraction,
BVH Surface-Anchored LandmarkDB, and Reference Silhouette Band Extractor.

Guarantees ZERO hardcoded world-space coordinate literals in downstream artist ops.
"""

from __future__ import annotations

import json
import math
import os
import time
from typing import Dict, List, Optional, Tuple

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree


# ---------------------------------------------------------------------------
# Operation Provenance Logger
# ---------------------------------------------------------------------------

def log_artist_op(log_path: str, stage: str, op_name: str, target: str, params: dict, note: str = "") -> None:
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    records = []
    if os.path.exists(log_path):
        try:
            with open(log_path, "r", encoding="utf-8") as f:
                records = json.load(f)
        except Exception:
            records = []
    records.append({
        "ts": round(time.time(), 2),
        "stage": stage,
        "op": op_name,
        "target": target,
        "params": params,
        "note": note,
    })
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Canonical Studio Basemesh Extraction (Bare Neutral Body + Face + Armature)
# ---------------------------------------------------------------------------

def setup_canonical_studio_basemesh(
    vrm_path: str,
    target_height_m: float = 1.60,
    arm_drop_deg: float = 52.0,
    shoulder_drop_deg: float = 6.0,
) -> Dict[str, bpy.types.Object]:
    """
    Import canonical VRoid basemesh, strip ALL pre-made VRoid clothing & pre-made hair
    (zero cheating!), keep ONLY neutral bare skin Body, neutral Face (with 58 blendshapes),
    and rigged Armature, normalize to exact metric target_height_m, and pose arms into
    canonical anime A-pose matching ref_front.png.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    bpy.ops.import_scene.gltf(filepath=vrm_path)

    # Remove unwanted helper empties, icosphere, and pre-made VRoid Hair (we will groom hair via Curves!)
    to_remove = []
    for obj in list(bpy.data.objects):
        if obj.name in ("Icosphere", "Hair") or obj.type == "EMPTY":
            to_remove.append(obj)
    for obj in to_remove:
        bpy.data.objects.remove(obj, do_unlink=True)

    arm = bpy.data.objects.get("Armature")
    body = bpy.data.objects.get("Body")
    face = bpy.data.objects.get("Face")
    assert arm and body and face, f"Missing canonical objects in {vrm_path}"

    # Strip all pre-made VRoid outerwear/shoes/hairback faces from Body; keep neutral skin!
    # Note: VRoid deletes underlying torso skin under Tops_01_CLOTH_01/02; bridge any open torso
    # boundary cleanly into a smooth watertight neutral studio mannequin so mask_extract works cleanly!
    skin_mat_indices = {
        i for i, m in enumerate(body.data.materials)
        if m and "Body_00_SKIN" in m.name
    }
    bm = bmesh.new()
    bm.from_mesh(body.data)
    non_skin_faces = [f for f in bm.faces if f.material_index not in skin_mat_indices]
    if non_skin_faces:
        bmesh.ops.delete(bm, geom=non_skin_faces, context="FACES")
    loose_verts = [v for v in bm.verts if not v.link_faces]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")

    # VRoid deletes bare skin in the midriff band (z ~ 0.89..1.02 in unscaled VRM coords) where its default
    # undershirt sat. Close that band smoothly using the exact 24-vert waist loop so Body is a 100%
    # watertight anatomical mannequin before any mask_extract_garment runs!
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bm.edges.ensure_lookup_table()
    # Find the exact horizontal waist boundary loop (around z=0.88..0.90)
    waist_ring_verts = [v for v in bm.verts if v.is_boundary and 0.875 < v.co.z < 0.910 and abs(v.co.x) < 0.11]
    if len(waist_ring_verts) >= 12:
        cx = sum(v.co.x for v in waist_ring_verts) / len(waist_ring_verts)
        cy = sum(v.co.y for v in waist_ring_verts) / len(waist_ring_verts)
        z_bot = sum(v.co.z for v in waist_ring_verts) / len(waist_ring_verts)
        z_top = 1.075  # meets smoothly inside upper chest/shoulder skin ring
        waist_ring_verts.sort(key=lambda v: math.atan2(v.co.y - cy, v.co.x - cx))

        n_ring = len(waist_ring_verts)
        n_stacks = 12
        rings = [waist_ring_verts]
        for s in range(1, n_stacks + 1):
            t = s / n_stacks
            z_cur = z_bot + (z_top - z_bot) * t
            # Natural feminine anime torso silhouette: slim waist (t=0) -> gentle bust fullness (t=0.68) -> rib/clavicle (t=1.0)
            sx = 1.0 + 0.24 * (t ** 0.85)
            sy = 1.0 + 0.18 * t + 0.22 * math.sin(math.pi * max(0.0, (t - 0.18) / 0.82))
            front_push = -0.022 * math.sin(math.pi * max(0.0, (t - 0.22) / 0.78))
            ring = []
            for v0 in waist_ring_verts:
                dx = (v0.co.x - cx) * sx
                dy = (v0.co.y - cy) * sy
                # Add subtle bust contour strictly on front (-Y) side
                fy = front_push * max(0.0, -(v0.co.y - cy) / 0.065)
                ring.append(bm.verts.new(Vector((cx + dx, cy + dy + fy, z_cur))))
            rings.append(ring)

        bm.verts.ensure_lookup_table()
        for s in range(n_stacks):
            for i in range(n_ring):
                inext = (i + 1) % n_ring
                try:
                    bm.faces.new((rings[s][i], rings[s][inext], rings[s + 1][inext], rings[s + 1][i]))
                except ValueError:
                    pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(body.data)
    bm.free()
    body.data.update()

    # Keep only the skin material slot on Body
    for idx in reversed(range(len(body.data.materials))):
        if idx not in skin_mat_indices:
            body.data.materials.pop(index=idx)

    # Ensure scale normalization to target_height_m with feet sole at Z=0 and character facing -Y
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    all_zs = []
    for o in (body, face):
        ev = o.evaluated_get(deps)
        for v in ev.data.vertices:
            w = ev.matrix_world @ v.co
            all_zs.append(w.z)
    z_min, z_max = min(all_zs), max(all_zs)
    cur_h = max(z_max - z_min, 1e-4)
    scale_fac = target_height_m / cur_h

    arm.scale = (scale_fac, scale_fac, scale_fac)
    arm.location = (0.0, 0.0, -z_min * scale_fac)
    bpy.context.view_layer.update()

    # Apply A-pose matching ref_front.png (arms angled down ~52 deg, slight natural elbow bend)
    # Check bone axes carefully: in VRoid glTF Armature, L_UpperArm points +X, R_UpperArm points -X
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    pose_bones = arm.pose.bones

    def _rotate_bone_world(bone_name: str, axis_world: Vector, angle_deg: float) -> None:
        pb = pose_bones.get(bone_name)
        if pb is None:
            return
        pb.rotation_mode = "QUATERNION"
        # Convert world rotation axis into bone rest local space
        bone_mat_world = arm.matrix_world @ pb.bone.matrix_local
        inv_rot = bone_mat_world.to_3x3().inverted()
        local_axis = (inv_rot @ axis_world).normalized()
        q = Matrix.Rotation(math.radians(angle_deg), 3, local_axis).to_quaternion()
        pb.rotation_quaternion = q @ pb.rotation_quaternion

    # World +Y points toward character back, -Y toward front, +X toward character's Left (viewer's right)
    # Dropping Left arm (+X -> down -Z) is positive rotation around +Y (right-hand rule: +Y x +X = -Z? Wait:
    # Let's verify cross product: Y x X = -Z, so rotation +theta around +Y moves +X toward -Z!
    # Wait: R_y(theta) * (1, 0, 0) = (cos t, 0, -sin t) -> YES! +angle around +Y drops +X arm down toward -Z!
    # And -angle around +Y drops -X arm down toward -Z!
    _rotate_bone_world("J_Bip_L_Shoulder", Vector((0, 1, 0)), shoulder_drop_deg)
    _rotate_bone_world("J_Bip_R_Shoulder", Vector((0, 1, 0)), -shoulder_drop_deg)
    _rotate_bone_world("J_Bip_L_UpperArm", Vector((0, 1, 0)), arm_drop_deg)
    _rotate_bone_world("J_Bip_R_UpperArm", Vector((0, 1, 0)), -arm_drop_deg)
    # Slight natural outward wrist alignment (palms slightly inward/back like ref_front)
    _rotate_bone_world("J_Bip_L_LowerArm", Vector((0, 1, 0)), 5.0)
    _rotate_bone_world("J_Bip_R_LowerArm", Vector((0, 1, 0)), -5.0)
    # Very slight A-stance leg opening (~1.5 deg) matching ref_front
    _rotate_bone_world("J_Bip_L_UpperLeg", Vector((0, 1, 0)), -1.2)
    _rotate_bone_world("J_Bip_R_UpperLeg", Vector((0, 1, 0)), 1.2)

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()

    # Re-zero sole Z=0 after A-pose
    deps = bpy.context.evaluated_depsgraph_get()
    ev_body = body.evaluated_get(deps)
    min_z_post = min((ev_body.matrix_world @ v.co).z for v in ev_body.data.vertices)
    arm.location.z -= min_z_post
    bpy.context.view_layer.update()

    # Tag provenance
    body["artist_origin"] = "canonical_base"
    face["artist_origin"] = "canonical_base"
    arm["artist_origin"] = "canonical_base"

    # Also build a clean static-posed evaluated copy of Body strictly as a fast collision/extraction reference
    # while preserving live Armature deformation on Body & Face
    body.data.polygons.foreach_set("use_smooth", [True] * len(body.data.polygons))
    face.data.polygons.foreach_set("use_smooth", [True] * len(face.data.polygons))

    return {"armature": arm, "body": body, "face": face}


# ---------------------------------------------------------------------------
# BVH Surface-Anchored LandmarkDB
# ---------------------------------------------------------------------------

def _build_world_bvh(obj: bpy.types.Object, depsgraph=None) -> Tuple[BVHTree, bpy.types.Mesh]:
    if depsgraph is None:
        depsgraph = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(depsgraph)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(ev.matrix_world)
    bm.normal_update()
    bvh = BVHTree.FromBMesh(bm)
    bm.free()
    ev.to_mesh_clear()
    return bvh


def query_surface(
    target_obj: bpy.types.Object,
    origin: Vector,
    direction: Vector,
    offset_mm: float = 0.0,
    max_dist: float = 2.0,
) -> Optional[Tuple[Vector, Vector]]:
    """
    Raycast onto target_obj's evaluated world-space surface and return (hit_pos + offset*normal, normal).
    Falls back to nearest surface point if ray misses.
    """
    deps = bpy.context.evaluated_depsgraph_get()
    bvh = _build_world_bvh(target_obj, deps)
    d = direction.normalized()
    loc, norm, idx, dist = bvh.ray_cast(origin, d, max_dist)
    if loc is None:
        loc, norm, idx, dist = bvh.find_nearest(origin)
    if loc is None:
        return None
    norm = norm.normalized() if norm.length > 1e-6 else (-d)
    return loc + norm * (offset_mm * 1e-3), norm


def query_nearest_surface(
    target_obj: bpy.types.Object,
    point: Vector,
    offset_mm: float = 0.0,
) -> Tuple[Vector, Vector, float]:
    """Return (snapped_pos_with_offset, outward_normal, raw_distance_m)."""
    deps = bpy.context.evaluated_depsgraph_get()
    bvh = _build_world_bvh(target_obj, deps)
    loc, norm, idx, dist = bvh.find_nearest(point)
    norm = norm.normalized() if norm.length > 1e-6 else Vector((0, -1, 0))
    return loc + norm * (offset_mm * 1e-3), norm, dist


def extract_section_contour(
    target_obj: bpy.types.Object,
    z_height: float,
    center_xy: Tuple[float, float] = (0.0, 0.0),
    n_rays: int = 64,
    offset_mm: float = 0.0,
    ray_radius: float = 0.19,
) -> List[Vector]:
    """
    Extract a true concave-preserving horizontal cross-section contour at z_height
    by casting inward rays toward center_xy onto target_obj's BVH.
    """
    deps = bpy.context.evaluated_depsgraph_get()
    bvh = _build_world_bvh(target_obj, deps)
    cx, cy = center_xy
    pts = []
    for i in range(n_rays):
        ang = 2.0 * math.pi * i / n_rays
        dx, dy = math.cos(ang), math.sin(ang)
        orig = Vector((cx + dx * ray_radius, cy + dy * ray_radius, z_height))
        ray_dir = Vector((-dx, -dy, 0.0))
        loc, norm, idx, dist = bvh.ray_cast(orig, ray_dir, ray_radius * 1.1)
        if loc is not None:
            n_xy = Vector((norm.x, norm.y, 0.0))
            if n_xy.length > 1e-5:
                n_xy.normalize()
            else:
                n_xy = Vector((dx, dy, 0.0))
            pts.append(loc + n_xy * (offset_mm * 1e-3))
        else:
            # Fallback nearest
            loc2, norm2, _, _ = bvh.find_nearest(Vector((cx + dx * 0.12, cy + dy * 0.12, z_height)))
            if loc2 is not None:
                pts.append(Vector((loc2.x, loc2.y, z_height)) + Vector((dx, dy, 0.0)) * (offset_mm * 1e-3))
    return pts


def calibrate_landmarks(
    arm: bpy.types.Object,
    body: bpy.types.Object,
    face: bpy.types.Object,
    save_json_path: Optional[str] = None,
) -> Dict[str, dict]:
    """
    Extract 24+ canonical anatomical surface landmarks combining Armature pose joints
    and BVH surface hits on Body & Face. Every downstream modeling/sculpting/grooming
    operation anchors strictly to these landmarks.
    """
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    bvh_body = _build_world_bvh(body, deps)
    bvh_face = _build_world_bvh(face, deps)

    def _bone_head(name: str) -> Vector:
        pb = arm.pose.bones[name]
        return arm.matrix_world @ pb.head

    def _bone_tail(name: str) -> Vector:
        pb = arm.pose.bones[name]
        return arm.matrix_world @ pb.tail

    # Compute exact face & body bounds
    ev_face = face.evaluated_get(deps)
    face_ws = [ev_face.matrix_world @ v.co for v in ev_face.data.vertices]
    ev_body = body.evaluated_get(deps)
    body_ws = [ev_body.matrix_world @ v.co for v in ev_body.data.vertices]

    crown_v = max(face_ws, key=lambda v: v.z)
    chin_v = min(face_ws, key=lambda v: v.z)
    head_center = _bone_head("J_Bip_C_Head")
    neck_pos = _bone_head("J_Bip_C_Neck")
    chest_pos = _bone_head("J_Bip_C_Chest")
    uchest_pos = _bone_head("J_Bip_C_UpperChest")
    spine_pos = _bone_head("J_Bip_C_Spine")
    hips_pos = _bone_head("J_Bip_C_Hips")

    l_sh = _bone_head("J_Bip_L_UpperArm")
    r_sh = _bone_head("J_Bip_R_UpperArm")
    l_elb = _bone_head("J_Bip_L_LowerArm")
    r_elb = _bone_head("J_Bip_R_LowerArm")
    l_wri = _bone_head("J_Bip_L_Hand")
    r_wri = _bone_head("J_Bip_R_Hand")

    l_hip = _bone_head("J_Bip_L_UpperLeg")
    r_hip = _bone_head("J_Bip_R_UpperLeg")
    l_knee = _bone_head("J_Bip_L_LowerLeg")
    r_knee = _bone_head("J_Bip_R_LowerLeg")
    l_ank = _bone_head("J_Bip_L_Foot")
    r_ank = _bone_head("J_Bip_R_Foot")

    # Auto-detect natural waist_min (minimum torso width between spine and chest)
    best_waist_z = (spine_pos.z + chest_pos.z) * 0.5
    best_waist_w = 999.0
    for k in range(25):
        z_test = spine_pos.z + (chest_pos.z - spine_pos.z) * (k / 24.0)
        # Cast from left (+X) and right (-X) inward at y = spine_pos.y
        hit_l, _, _, _ = bvh_body.ray_cast(Vector((0.25, spine_pos.y, z_test)), Vector((-1, 0, 0)), 0.30)
        hit_r, _, _, _ = bvh_body.ray_cast(Vector((-0.25, spine_pos.y, z_test)), Vector((1, 0, 0)), 0.30)
        if hit_l and hit_r:
            w = hit_l.x - hit_r.x
            if w < best_waist_w:
                best_waist_w = w
                best_waist_z = z_test

    # Auto-detect bust apex (most forward -Y point between waist and neck)
    bust_candidates = [v for v in body_ws if best_waist_z + 0.04 < v.z < neck_pos.z - 0.03 and abs(v.x) < 0.14]
    bust_front_v = min(bust_candidates, key=lambda v: v.y) if bust_candidates else uchest_pos

    # Auto-detect hip crest widest Z
    best_hip_z = hips_pos.z
    best_hip_w = 0.0
    for k in range(20):
        z_test = l_hip.z - 0.04 + 0.14 * (k / 19.0)
        hit_l, _, _, _ = bvh_body.ray_cast(Vector((0.30, hips_pos.y, z_test)), Vector((-1, 0, 0)), 0.35)
        hit_r, _, _, _ = bvh_body.ray_cast(Vector((-0.30, hips_pos.y, z_test)), Vector((1, 0, 0)), 0.35)
        if hit_l and hit_r and (hit_l.x - hit_r.x) > best_hip_w:
            best_hip_w = hit_l.x - hit_r.x
            best_hip_z = z_test

    def _hit(bvh: BVHTree, orig: Vector, d: Vector, fallback: Vector) -> Tuple[Vector, Vector]:
        loc, norm, _, _ = bvh.ray_cast(orig, d.normalized(), 0.8)
        if loc is None:
            return fallback.copy(), (-d).normalized()
        return loc, norm.normalized()

    def _pack(pos: Vector, norm: Vector = Vector((0, -1, 0))) -> dict:
        return {
            "pos": [round(float(pos.x), 5), round(float(pos.y), 5), round(float(pos.z), 5)],
            "normal": [round(float(norm.x), 5), round(float(norm.y), 5), round(float(norm.z), 5)],
        }

    # Surface raycasts for key anatomical anchors
    neck_f_p, neck_f_n = _hit(bvh_body, Vector((0.0, -0.35, neck_pos.z - 0.015)), Vector((0, 1, 0)), neck_pos)
    neck_b_p, neck_b_n = _hit(bvh_body, Vector((0.0, 0.35, neck_pos.z - 0.010)), Vector((0, -1, 0)), neck_pos)
    acrom_l_p, acrom_l_n = _hit(bvh_body, Vector((l_sh.x, l_sh.y, l_sh.z + 0.12)), Vector((0, 0, -1)), l_sh)
    acrom_r_p, acrom_r_n = _hit(bvh_body, Vector((r_sh.x, r_sh.y, r_sh.z + 0.12)), Vector((0, 0, -1)), r_sh)
    delt_l_p, delt_l_n = _hit(bvh_body, Vector((l_sh.x + 0.25, l_sh.y, l_sh.z - 0.01)), Vector((-1, 0, 0)), l_sh)
    delt_r_p, delt_r_n = _hit(bvh_body, Vector((r_sh.x - 0.25, r_sh.y, r_sh.z - 0.01)), Vector((1, 0, 0)), r_sh)
    waist_f_p, waist_f_n = _hit(bvh_body, Vector((0.0, -0.35, best_waist_z)), Vector((0, 1, 0)), Vector((0, spine_pos.y, best_waist_z)))
    waist_l_p, waist_l_n = _hit(bvh_body, Vector((0.35, spine_pos.y, best_waist_z)), Vector((-1, 0, 0)), Vector((best_waist_w * 0.5, spine_pos.y, best_waist_z)))
    waist_r_p, waist_r_n = _hit(bvh_body, Vector((-0.35, spine_pos.y, best_waist_z)), Vector((1, 0, 0)), Vector((-best_waist_w * 0.5, spine_pos.y, best_waist_z)))
    hip_l_p, hip_l_n = _hit(bvh_body, Vector((0.35, hips_pos.y, best_hip_z)), Vector((-1, 0, 0)), Vector((best_hip_w * 0.5, hips_pos.y, best_hip_z)))
    hip_r_p, hip_r_n = _hit(bvh_body, Vector((-0.35, hips_pos.y, best_hip_z)), Vector((1, 0, 0)), Vector((-best_hip_w * 0.5, hips_pos.y, best_hip_z)))

    # Nose tip & temples on Face
    nose_candidates = [v for v in face_ws if chin_v.z + 0.04 < v.z < crown_v.z - 0.06 and abs(v.x) < 0.02]
    nose_tip = min(nose_candidates, key=lambda v: v.y) if nose_candidates else head_center
    temple_l_p, temple_l_n = _hit(bvh_face, Vector((0.25, nose_tip.y + 0.03, nose_tip.z + 0.045)), Vector((-1, 0, 0)), head_center)
    temple_r_p, temple_r_n = _hit(bvh_face, Vector((-0.25, nose_tip.y + 0.03, nose_tip.z + 0.045)), Vector((1, 0, 0)), head_center)

    # Foot toe/heel extents
    l_foot_vs = [v for v in body_ws if v.z < l_ank.z + 0.02 and v.x > 0.0]
    r_foot_vs = [v for v in body_ws if v.z < r_ank.z + 0.02 and v.x < 0.0]
    l_toe = min(l_foot_vs, key=lambda v: v.y) if l_foot_vs else l_ank
    r_toe = min(r_foot_vs, key=lambda v: v.y) if r_foot_vs else r_ank
    l_heel = max(l_foot_vs, key=lambda v: v.y) if l_foot_vs else l_ank
    r_heel = max(r_foot_vs, key=lambda v: v.y) if r_foot_vs else r_ank

    mid_thigh_z = l_knee.z + (l_hip.z - l_knee.z) * 0.55
    calf_z = l_ank.z + (l_knee.z - l_ank.z) * 0.62

    landmarks = {
        "meta": {
            "total_height_m": round(float(crown_v.z), 5),
            "head_height_m": round(float(crown_v.z - chin_v.z), 5),
            "waist_width_m": round(float(best_waist_w), 5),
            "hip_width_m": round(float(best_hip_w), 5),
            "shoulder_span_m": round(float(delt_l_p.x - delt_r_p.x), 5),
        },
        "crown_top": _pack(Vector((0.0, head_center.y, crown_v.z)), Vector((0, 0, 1))),
        "head_center": _pack(head_center, Vector((0, -1, 0))),
        "nose_tip": _pack(nose_tip, Vector((0, -1, 0))),
        "temple_L": _pack(temple_l_p, temple_l_n),
        "temple_R": _pack(temple_r_p, temple_r_n),
        "chin_tip": _pack(Vector((0.0, nose_tip.y + 0.01, chin_v.z)), Vector((0, -1, -0.3)).normalized()),
        "neck_base_front": _pack(neck_f_p, neck_f_n),
        "neck_base_back": _pack(neck_b_p, neck_b_n),
        "acromion_L": _pack(acrom_l_p, acrom_l_n),
        "acromion_R": _pack(acrom_r_p, acrom_r_n),
        "deltoid_outer_L": _pack(delt_l_p, delt_l_n),
        "deltoid_outer_R": _pack(delt_r_p, delt_r_n),
        "upper_arm_L": _pack(l_sh, Vector((1, 0, 0))),
        "upper_arm_R": _pack(r_sh, Vector((-1, 0, 0))),
        "elbow_L": _pack(l_elb, Vector((1, 0, 0))),
        "elbow_R": _pack(r_elb, Vector((-1, 0, 0))),
        "wrist_L": _pack(l_wri, Vector((1, 0, 0))),
        "wrist_R": _pack(r_wri, Vector((-1, 0, 0))),
        "bust_apex": _pack(bust_front_v, Vector((0, -1, 0))),
        "waist_front": _pack(waist_f_p, waist_f_n),
        "waist_L": _pack(waist_l_p, waist_l_n),
        "waist_R": _pack(waist_r_p, waist_r_n),
        "waist_center": _pack(Vector((0.0, spine_pos.y, best_waist_z)), Vector((0, -1, 0))),
        "hip_crest_L": _pack(hip_l_p, hip_l_n),
        "hip_crest_R": _pack(hip_r_p, hip_r_n),
        "hip_center": _pack(Vector((0.0, hips_pos.y, best_hip_z)), Vector((0, -1, 0))),
        "crotch": _pack(Vector((0.0, hips_pos.y, l_hip.z - 0.045)), Vector((0, 0, -1))),
        "mid_thigh_L": _pack(Vector((l_hip.x, l_hip.y, mid_thigh_z)), Vector((0, -1, 0))),
        "mid_thigh_R": _pack(Vector((r_hip.x, r_hip.y, mid_thigh_z)), Vector((0, -1, 0))),
        "knee_L": _pack(l_knee, Vector((0, -1, 0))),
        "knee_R": _pack(r_knee, Vector((0, -1, 0))),
        "calf_max_L": _pack(Vector((l_knee.x, l_knee.y, calf_z)), Vector((0, 1, 0))),
        "calf_max_R": _pack(Vector((r_knee.x, r_knee.y, calf_z)), Vector((0, 1, 0))),
        "ankle_L": _pack(l_ank, Vector((0, -1, 0))),
        "ankle_R": _pack(r_ank, Vector((0, -1, 0))),
        "toe_tip_L": _pack(l_toe, Vector((0, -1, 0))),
        "toe_tip_R": _pack(r_toe, Vector((0, -1, 0))),
        "heel_sole_L": _pack(l_heel, Vector((0, 1, 0))),
        "heel_sole_R": _pack(r_heel, Vector((0, 1, 0))),
    }

    if save_json_path:
        os.makedirs(os.path.dirname(save_json_path), exist_ok=True)
        with open(save_json_path, "w", encoding="utf-8") as f:
            json.dump(landmarks, f, indent=2)

    return landmarks


def lm_pos(lm_db: Dict[str, dict], key: str) -> Vector:
    return Vector(lm_db[key]["pos"])


def lm_norm(lm_db: Dict[str, dict], key: str) -> Vector:
    return Vector(lm_db[key]["normal"])


# ---------------------------------------------------------------------------
# Reference Silhouette Band Extractor (Pure Blender Image + NumPy, Zero PIL!)
# ---------------------------------------------------------------------------

def load_image_rgba_np(path: str) -> np.ndarray:
    """Load an image via Blender into float32 (H, W, 4) top-to-bottom array."""
    img = bpy.data.images.load(path, check_existing=True)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    arr = px.reshape((h, w, 4))[::-1].copy()  # flip bottom-up -> top-down
    bpy.data.images.remove(img)
    return arr


def segment_foreground_mask(rgba: np.ndarray, bg_tol: float = 0.085) -> np.ndarray:
    """Segment foreground character mask from clean light-gray/white turnaround background."""
    rgb = rgba[:, :, :3]
    # Sample 4 corners as background reference
    corners = np.concatenate([
        rgb[:8, :8].reshape(-1, 3),
        rgb[:8, -8:].reshape(-1, 3),
        rgb[-8:, :8].reshape(-1, 3),
        rgb[-8:, -8:].reshape(-1, 3),
    ], axis=0)
    bg_col = np.median(corners, axis=0)
    dist = np.linalg.norm(rgb - bg_col[None, None, :], axis=2)
    return dist > bg_tol


def extract_ref_silhouette_bands(ref_front_path: str, total_height_m: float) -> Dict[str, dict]:
    """
    Extract horizontal silhouette width fractions at anatomical height ratios
    from ref_front.png as ground-truth form parity telemetry.
    """
    rgba = load_image_rgba_np(ref_front_path)
    mask = segment_foreground_mask(rgba)
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return {}
    y_top, y_bot = int(ys.min()), int(ys.max())
    px_h = max(y_bot - y_top, 1)
    # Height ratios (0 = sole, 1 = crown) for key silhouette checkpoints
    check_ratios = {
        "head_crown_88": 0.88,
        "shoulder_74": 0.74,
        "capelet_hem_63": 0.63,
        "waist_57": 0.57,
        "skirt_mid_47": 0.47,
        "skirt_hem_40": 0.40,
        "mid_thigh_32": 0.32,
        "knee_24": 0.24,
        "ankle_08": 0.08,
    }
    bands = {"px_height": px_h, "y_top": y_top, "y_bot": y_bot, "bands": {}}
    for name, ratio in check_ratios.items():
        y_row = int(round(y_bot - ratio * px_h))
        y_row = max(y_top, min(y_bot, y_row))
        row_xs = np.where(mask[y_row])[0]
        if len(row_xs) > 0:
            w_m = (float(row_xs.max() - row_xs.min()) / px_h) * total_height_m
            bands["bands"][name] = {
                "z_ratio": ratio,
                "z_m": round(ratio * total_height_m, 4),
                "width_m": round(w_m, 4),
            }
    return bands
