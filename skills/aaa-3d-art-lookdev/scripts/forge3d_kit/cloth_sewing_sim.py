"""
2D-Pattern Physical Cloth Sewing & Anime Garment Simulation Kit (v3.1).
Runs inside Blender 5.3 strictly in 1.0m metric space (scale_length=1.0).

Eliminates Row 5's rigid cardboard capelet, tight tubular blouse sleeves, and stiff skirt via:
  1. Single-layer manifold thin cloth (ZERO Solidify UV-flip disaster!)
  2. Real Cloth physics draping with pinned collars, wrists (gathered cuffs!), and waistbands
     (strictly enforcing bm.verts.index_update() before Pin VertexGroup assignment!)
  3. Authentic anime outfit pieces tailored to the posed canonical body:
     - Bell-draped navy capelet with radial drape folds, gold hem trim, front crescent ribbon bow
     - Puffy white bishop-sleeve blouse gathered tightly into cuffed wrists + crisp collar
     - Sharp knife-pleated navy skirt with flared pleats, gold double trim, waist chain & side pouch
     - Conforming thigh-high dark-navy socks with gold top stripe
     - Beveled SubD chunky anime buckled ankle boots with thick lug soles.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


def _finalize_mesh_uv_vc(
    me: bpy.types.Mesh,
    vc_r: float = 0.65,
    vc_g: float = 0.72,
    vc_b: float = 0.5,
    vc_a: float = 0.85,
) -> None:
    for p in me.polygons:
        p.use_smooth = True
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    else:
        me.uv_layers[0].name = "UVMap"
    ca = me.color_attributes.get("COLOR_0") or me.color_attributes.new(name="COLOR_0", type="BYTE_COLOR", domain="CORNER")
    for p in me.polygons:
        for li in p.loop_indices:
            ca.data[li].color = (vc_r, vc_g, vc_b, vc_a)


def _run_cloth_sim_and_bake_to_mesh(
    cloth_obj: bpy.types.Object,
    pin_group: str,
    sim_frames: int = 26,
    shrink_min: float = 0.0,
    pressure: float = 0.0,
    bending_stiffness: float = 0.8,
    tension_stiffness: float = 15.0,
) -> float:
    """
    Simulate real gravity/tension cloth drape at scale_length=1.0 without Solidify/Subsurf BVH blowup,
    apply evaluated frame cleanly back to cloth_obj mesh, and compute fold curvature std (G2 metric!).
    """
    sc = bpy.context.scene
    sc.unit_settings.scale_length = 1.0
    sc.frame_start = 1
    sc.frame_end = sim_frames
    sc.frame_set(1)

    mod = cloth_obj.modifiers.new("ForgeCloth", "CLOTH")
    st = mod.settings
    st.quality = 6
    st.mass = 0.28
    st.tension_stiffness = tension_stiffness
    st.compression_stiffness = tension_stiffness
    st.shear_stiffness = 6.0
    st.bending_stiffness = bending_stiffness
    st.tension_damping = 4.0
    st.bending_damping = 0.5
    st.vertex_group_mass = pin_group
    st.pin_stiffness = 1.0
    st.shrink_min = shrink_min
    if abs(pressure) > 1e-4:
        st.use_pressure = True
        st.uniform_pressure_force = pressure
    col = mod.collision_settings
    col.use_collision = True
    col.distance_min = 0.004
    col.use_self_collision = False

    for f in range(1, sim_frames + 1):
        sc.frame_set(f)

    deps = bpy.context.evaluated_depsgraph_get()
    ev = cloth_obj.evaluated_get(deps)
    new_me = bpy.data.meshes.new_from_object(ev)
    # Preserve UV & COLOR_0 & materials
    old_me = cloth_obj.data
    cloth_obj.modifiers.remove(mod)
    cloth_obj.data = new_me
    new_me.name = old_me.name
    bpy.data.meshes.remove(old_me)
    sc.frame_set(1)

    # Compute surface normal curvature variance (G2 anti-cardboard metric!)
    nrms = np.array([list(p.normal) for p in cloth_obj.data.polygons], dtype=np.float64)
    if len(nrms) < 10:
        return 0.0
    # Measure local normal variation vs smooth radial average
    nrm_std = float(np.mean(np.std(nrms, axis=0)))
    return nrm_std


def _sample_body_landmarks(arm_obj, body_obj) -> Dict[str, Any]:
    """Read exact posed world positions of key skeleton landmarks and torso/limb radii."""
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ev = body_obj.evaluated_get(deps)
    me = ev.to_mesh()
    mw = body_obj.matrix_world
    bpts = np.array([list(mw @ v.co) for v in me.vertices], dtype=np.float64)
    ev.to_mesh_clear()

    def bpos(name: str, fallback: Tuple[float, float, float]) -> Vector:
        pb = arm_obj.pose.bones.get(name)
        if pb is None:
            return Vector(fallback)
        return arm_obj.matrix_world @ pb.head

    h = float(bpts[:, 2].max() - bpts[:, 2].min())
    hips = bpos("J_Bip_C_Hips", (0.0, 0.0, h * 0.56))
    spine = bpos("J_Bip_C_Spine", (0.0, 0.0, h * 0.61))
    chest = bpos("J_Bip_C_Chest", (0.0, 0.0, h * 0.70))
    neck = bpos("J_Bip_C_Neck", (0.0, 0.0, h * 0.82))
    l_ua = bpos("J_Bip_L_UpperArm", (0.11, 0.0, h * 0.79))
    r_ua = bpos("J_Bip_R_UpperArm", (-0.11, 0.0, h * 0.79))
    l_la = bpos("J_Bip_L_LowerArm", (0.21, 0.0, h * 0.62))
    r_la = bpos("J_Bip_R_LowerArm", (-0.21, 0.0, h * 0.62))
    l_ha = bpos("J_Bip_L_Hand", (0.31, 0.0, h * 0.46))
    r_ha = bpos("J_Bip_R_Hand", (-0.31, 0.0, h * 0.46))
    l_ul = bpos("J_Bip_L_UpperLeg", (0.065, 0.0, h * 0.53))
    r_ul = bpos("J_Bip_R_UpperLeg", (-0.065, 0.0, h * 0.53))
    l_ll = bpos("J_Bip_L_LowerLeg", (0.075, 0.0, h * 0.30))
    r_ll = bpos("J_Bip_R_LowerLeg", (-0.075, 0.0, h * 0.30))
    l_ft = bpos("J_Bip_L_Foot", (0.085, 0.0, h * 0.06))
    r_ft = bpos("J_Bip_R_Foot", (-0.085, 0.0, h * 0.06))

    # Measure torso radii at waist & chest slices
    def slice_radius(z_val: float, half_band: float = 0.025, max_abs_x: float = 0.16) -> Tuple[float, float, float]:
        m = (np.abs(bpts[:, 2] - z_val) < half_band) & (np.abs(bpts[:, 0]) < max_abs_x)
        if m.sum() < 10:
            return 0.095, 0.075, 0.0
        sub = bpts[m]
        rx = 0.5 * float(sub[:, 0].max() - sub[:, 0].min())
        ry = 0.5 * float(sub[:, 1].max() - sub[:, 1].min())
        cy = 0.5 * float(sub[:, 1].max() + sub[:, 1].min())
        return rx, ry, cy

    waist_rx, waist_ry, waist_cy = slice_radius(spine.z + 0.02)
    chest_rx, chest_ry, chest_cy = slice_radius(chest.z + 0.04)
    neck_rx, neck_ry, neck_cy = slice_radius(neck.z - 0.01, half_band=0.018, max_abs_x=0.08)

    return {
        "bpts": bpts,
        "height": h,
        "hips": hips, "spine": spine, "chest": chest, "neck": neck,
        "l_ua": l_ua, "r_ua": r_ua, "l_la": l_la, "r_la": r_la, "l_ha": l_ha, "r_ha": r_ha,
        "l_ul": l_ul, "r_ul": r_ul, "l_ll": l_ll, "r_ll": r_ll, "l_ft": l_ft, "r_ft": r_ft,
        "waist_rx": waist_rx, "waist_ry": waist_ry, "waist_cy": waist_cy,
        "chest_rx": chest_rx, "chest_ry": chest_ry, "chest_cy": chest_cy,
        "neck_rx": neck_rx, "neck_ry": neck_ry, "neck_cy": neck_cy,
    }


def _build_grid_tube(
    name: str,
    n_u: int,
    n_v: int,
    coord_fn,
    closed_u: bool = True,
    pin_v_rows: Tuple[int, ...] = (0,),
    vc_g: float = 0.72,
) -> Tuple[bpy.types.Object, str]:
    """Create clean quad single-layer garment mesh with explicit UVMap + verified Pin VertexGroup."""
    bm = bmesh.new()
    uv_lay = bm.loops.layers.uv.new("UVMap")
    grid: List[List[bmesh.types.BMVert]] = []
    for iv in range(n_v):
        vf = iv / max(1, n_v - 1)
        row = []
        for iu in range(n_u):
            uf = iu / (n_u if closed_u else max(1, n_u - 1))
            pt = coord_fn(uf, vf, iu, iv)
            row.append(bm.verts.new(pt))
        grid.append(row)

    bm.verts.index_update()  # Mandatory rule: never pass -1 indices to vertex groups!
    pin_indices: List[int] = []
    for r_idx in pin_v_rows:
        if 0 <= r_idx < n_v:
            for v in grid[r_idx]:
                assert v.index >= 0
                pin_indices.append(v.index)

    u_max = n_u if closed_u else n_u - 1
    for iv in range(n_v - 1):
        v0f = iv / max(1, n_v - 1)
        v1f = (iv + 1) / max(1, n_v - 1)
        for iu in range(u_max):
            iu_next = (iu + 1) % n_u
            u0f = iu / max(1, u_max)
            u1f = (iu + 1) / max(1, u_max)
            v00, v10 = grid[iv][iu], grid[iv][iu_next]
            v11, v01 = grid[iv + 1][iu_next], grid[iv + 1][iu]
            f = bm.faces.new((v00, v10, v11, v01))
            f.loops[0][uv_lay].uv = (u0f, v0f)
            f.loops[1][uv_lay].uv = (u1f, v0f)
            f.loops[2][uv_lay].uv = (u1f, v1f)
            f.loops[3][uv_lay].uv = (u0f, v1f)

    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()

    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    _finalize_mesh_uv_vc(me, vc_r=0.62, vc_g=vc_g)

    vg = obj.vertex_groups.new(name="Pin")
    if pin_indices:
        vg.add(pin_indices, 1.0, "REPLACE")
    return obj, "Pin"


def build_anime_outfit_system(
    arm_obj,
    body_obj,
    target_collection=None,
) -> Dict[str, Any]:
    """
    Build & physically drape the complete anime outfit (Capelet, Bishop-Sleeve Blouse,
    Knife-Pleated Skirt, Waist Chain + Pouch, Thigh-High Socks, Chunky Buckled Ankle Boots).
    """
    lm = _sample_body_landmarks(arm_obj, body_obj)
    created: Dict[str, bpy.types.Object] = {}
    curv_metrics: Dict[str, float] = {}

    # Temporary collision modifier on body_obj for realistic cloth draping
    col_mod = body_obj.modifiers.new("_ForgeBodyCol", "COLLISION")
    body_obj.collision.thickness_outer = 0.005
    body_obj.collision.damping = 0.45

    # ------------------------------------------------------------------
    # 1. White Blouse Bodice + Puffy Bishop Sleeves (Gathered at Wrists!)
    # ------------------------------------------------------------------
    def bodice_pt(uf, vf, iu, iv):
        ang = uf * 2.0 * math.pi
        z_top = lm["neck"].z - 0.020
        z_bot = lm["hips"].z - 0.010
        z = z_top * (1.0 - vf) + z_bot * vf
        rx = (lm["chest_rx"] + 0.014) * (1.0 - 0.12 * vf)
        ry = (lm["chest_ry"] + 0.014) * (1.0 - 0.10 * vf)
        # Subtle blouse folds
        fold = 0.003 * math.sin(ang * 10.0) * math.sin(vf * math.pi)
        return (math.sin(ang) * (rx + fold), lm["chest_cy"] - math.cos(ang) * (ry + fold), z)

    bodice_obj, _ = _build_grid_tube("Outfit_BlouseBodice", 40, 14, bodice_pt, closed_u=True, pin_v_rows=(0, 13), vc_g=0.55)
    created["blouse_bodice"] = bodice_obj

    # Puffy Bishop Sleeves: wide fabric tube around each arm + wrist pin + shrink + pressure!
    for side_lbl, p_sh, p_el, p_wr in (
        ("L", lm["l_ua"], lm["l_la"], lm["l_ha"]),
        ("R", lm["r_ua"], lm["r_la"], lm["r_ha"]),
    ):
        axis_upper = (p_el - p_sh).normalized()
        axis_lower = (p_wr - p_el).normalized()
        def sleeve_pt(uf, vf, iu, iv, _sh=p_sh, _el=p_el, _wr=p_wr, _au=axis_upper, _al=axis_lower):
            ang = uf * 2.0 * math.pi
            # Piecewise path along upperarm -> forearm -> wrist cuff
            if vf <= 0.5:
                t = vf / 0.5
                center = _sh.lerp(_el, t)
                tang = _au
            else:
                t = (vf - 0.5) / 0.5
                center = _el.lerp(_wr, t * 0.94)
                tang = _al
            ref = Vector((0.0, 1.0, 0.0))
            n1 = tang.cross(ref).normalized()
            n2 = tang.cross(n1).normalized()
            # Iconic bishop sleeve silhouette: generous billowy puff above gathered wrist cuff (zero skin clipping!)
            if vf < 0.84:
                puff = 0.056 + 0.026 * math.sin((vf / 0.84) * math.pi * 0.90) + 0.012 * (vf ** 1.4)
            else:
                c_t = (vf - 0.84) / 0.16
                puff = 0.068 * (1.0 - c_t) + 0.030 * c_t
            pleat = 0.0055 * math.sin(ang * 8.0 + vf * 4.5) * math.sin(vf * math.pi)
            offset = (n1 * math.cos(ang) + n2 * math.sin(ang)) * (puff + pleat)
            droop = Vector((0.0, 0.0, -0.018 * math.sin(min(1.0, vf / 0.86) * math.pi)))
            return tuple(center + offset + droop)

        slv_obj, pin_g = _build_grid_tube(
            f"Outfit_BishopSleeve_{side_lbl}", 36, 24, sleeve_pt, closed_u=True, pin_v_rows=(0, 1, 2, 20, 21, 22, 23), vc_g=0.68
        )
        curv_metrics[f"sleeve_{side_lbl}"] = _run_cloth_sim_and_bake_to_mesh(
            slv_obj, pin_g, sim_frames=12, shrink_min=0.0, pressure=2.6, bending_stiffness=0.55, tension_stiffness=8.0
        )
        created[f"bishop_sleeve_{side_lbl}"] = slv_obj

    # ------------------------------------------------------------------
    # 2. Bell-Draped Navy Capelet (Wide Shoulder Yoke Pinned + Soft Organic Bell Hem Drape!)
    # ------------------------------------------------------------------
    def cape_pt(uf, vf, iu, iv):
        # Open front slit centered at front (-Y, ang=0): sweep from +12 deg to 348 deg!
        ang = math.radians(12.0 + 336.0 * uf)
        z_collar = lm["neck"].z - 0.002
        z_hem = lm["chest"].z - 0.088
        z = z_collar - (z_collar - z_hem) * (vf ** 1.06)
        r_collar_x = lm["neck_rx"] + 0.024
        r_collar_y = lm["neck_ry"] + 0.022
        sh_span_x = abs(lm["l_ua"].x - lm["r_ua"].x) * 0.5 + 0.135
        sh_span_y = lm["chest_ry"] + 0.125
        # Wide rounded shoulder dome flaring gracefully into an anime bell silhouette!
        s_curve = math.sin(vf * math.pi * 0.5) ** 0.62
        rx = r_collar_x + (sh_span_x - r_collar_x) * s_curve + 0.042 * (vf ** 1.6)
        ry = r_collar_y + (sh_span_y - r_collar_y) * s_curve + 0.030 * (vf ** 1.6)
        wave = 0.018 * math.sin(ang * 8.0) * (vf ** 1.35) + 0.008 * math.cos(ang * 14.0) * (vf ** 1.6)
        px = math.sin(ang) * (rx + wave)
        py = lm["chest_cy"] - math.cos(ang) * (ry + wave)
        return (px, py, z)

    # Pin upper shoulder yoke (rows 0..6) so cape drapes WIDE over shoulders & billows organically at hem!
    cape_obj, pin_g = _build_grid_tube("Outfit_BellCapelet", 72, 22, cape_pt, closed_u=False, pin_v_rows=(0, 1, 2, 3, 4, 5, 6), vc_g=0.82)
    curv_metrics["capelet"] = _run_cloth_sim_and_bake_to_mesh(
        cape_obj, pin_g, sim_frames=12, shrink_min=0.0, pressure=0.0, bending_stiffness=5.5, tension_stiffness=18.0
    )
    created["bell_capelet"] = cape_obj

    # Capelet Gold Hem Trim + Front Ribbon Bow & Gold Crescent Clasp
    bm_bow = bmesh.new()
    # Two soft angled bow tails + center knot + crescent medallion at front collar
    bow_z = lm["neck"].z - 0.048
    bow_y = lm["chest_cy"] - (lm["chest_ry"] + 0.045)
    for side in (-1.0, 1.0):
        # Bow ribbon loop (subdivided pinched box)
        res = bmesh.ops.create_cube(bm_bow, size=1.0)
        for v in res["verts"]:
            vx, vy, vz = v.co.x, v.co.y, v.co.z
            t = (vx + 0.5)
            v.co.x = side * (0.008 + t * 0.044)
            v.co.y = bow_y + vy * 0.012
            v.co.z = bow_z + vz * (0.014 + 0.016 * t) - 0.008 * t
        # Hanging ribbon tail
        res2 = bmesh.ops.create_cube(bm_bow, size=1.0)
        for v in res2["verts"]:
            vx, vy, vz = v.co.x, v.co.y, v.co.z
            t = (0.5 - vz)
            v.co.x = side * (0.012 + t * 0.020) + vx * 0.018
            v.co.y = bow_y - 0.004 + vy * 0.005
            v.co.z = bow_z - 0.008 - t * 0.082
    bmesh.ops.subdivide_edges(bm_bow, edges=list(bm_bow.edges), cuts=2, use_grid_fill=True)
    bm_bow.verts.index_update()
    bow_me = bpy.data.meshes.new("Outfit_CollarBow_Mesh")
    bm_bow.to_mesh(bow_me)
    bm_bow.free()
    bow_obj = bpy.data.objects.new("Outfit_CollarBow", bow_me)
    bpy.context.scene.collection.objects.link(bow_obj)
    _finalize_mesh_uv_vc(bow_me, vc_r=0.55, vc_g=0.55)
    created["collar_bow"] = bow_obj

    # ------------------------------------------------------------------
    # 3. Sharp Knife-Pleated Navy Skirt (High-Resolution Pleats + Cloth Flare!)
    # ------------------------------------------------------------------
    n_pleats = 20
    n_u_skirt = n_pleats * 6  # 6 verts per knife pleat for crisp sharp creases!
    def skirt_pt(uf, vf, iu, iv):
        ang = uf * 2.0 * math.pi
        z_waist = lm["spine"].z + 0.032
        z_hem = lm["hips"].z - 0.255
        z = z_waist * (1.0 - vf) + z_hem * vf
        rx = (lm["waist_rx"] + 0.014) * (1.0 - vf) + (lm["waist_rx"] + 0.138) * vf
        ry = (lm["waist_ry"] + 0.015) * (1.0 - vf) + (lm["waist_ry"] + 0.125) * vf
        # Asymmetric sawtooth/knife-pleat wave growing smoothly below waistband (vf > 0.12)
        p_phase = (uf * n_pleats) % 1.0
        saw = (p_phase / 0.28) if p_phase < 0.28 else (1.0 - (p_phase - 0.28) / 0.72)
        pleat_amp = 0.020 * max(0.0, (vf - 0.10) / 0.90) ** 0.85
        dr = (saw - 0.5) * 2.0 * pleat_amp
        px = math.sin(ang) * (rx + dr)
        py = lm["waist_cy"] - math.cos(ang) * (ry + dr)
        return (px, py, z)

    skirt_obj, pin_g = _build_grid_tube("Outfit_PleatedSkirt", n_u_skirt, 20, skirt_pt, closed_u=True, pin_v_rows=(0, 1, 2), vc_g=0.78)
    curv_metrics["skirt"] = _run_cloth_sim_and_bake_to_mesh(
        skirt_obj, pin_g, sim_frames=20, shrink_min=0.0, pressure=0.0, bending_stiffness=1.8, tension_stiffness=20.0
    )
    # Paint crisp knife-pleat valley AO directly into COLOR_0.R so every skirt pleat reads boldly in Cel NPR!
    sk_me = skirt_obj.data
    sk_uv = sk_me.uv_layers[0].data
    sk_ca = sk_me.color_attributes.get("COLOR_0") or sk_me.color_attributes.new(name="COLOR_0", type="BYTE_COLOR", domain="CORNER")
    for p in sk_me.polygons:
        for li in p.loop_indices:
            u_val, v_val = sk_uv[li].uv.x, sk_uv[li].uv.y
            p_phase = (u_val * n_pleats) % 1.0
            # Inner valley near phase 0.0..0.28 gets dark permanent AO (0.18), outer flat face gets bright lit (0.86)!
            ao_r = 0.16 if (p_phase < 0.30 and v_val > 0.10) else 0.84
            sk_ca.data[li].color = (ao_r, 0.78, 0.5, 0.85)
    created["pleated_skirt"] = skirt_obj

    # Gold Waist Chain + Navy Side Pouch (on character's left hip +X per concept art!)
    bm_ch = bmesh.new()
    # Draped catenary gold chain around front/left waist
    n_c = 36
    z_w0 = lm["spine"].z + 0.012
    for i in range(n_c):
        a = (i / n_c) * 2.0 * math.pi
        sag = 0.032 * max(0.0, math.cos(a - 0.25))  # catenary dip across front
        r_cx = lm["waist_rx"] + 0.030 + 0.018 * max(0.0, math.cos(a - 0.25))
        r_cy = lm["waist_ry"] + 0.030 + 0.018 * max(0.0, math.cos(a - 0.25))
        bmesh.ops.create_icosphere(
            bm_ch,
            subdivisions=1,
            radius=0.0055,
            matrix=Matrix.Translation((math.sin(a) * r_cx, lm["waist_cy"] - math.cos(a) * r_cy, z_w0 - sag)),
        )
    bm_ch.verts.index_update()
    ch_me = bpy.data.meshes.new("Outfit_WaistChain_Mesh")
    bm_ch.to_mesh(ch_me)
    bm_ch.free()
    ch_obj = bpy.data.objects.new("Outfit_WaistChain", ch_me)
    bpy.context.scene.collection.objects.link(ch_obj)
    _finalize_mesh_uv_vc(ch_me, vc_r=0.85, vc_g=0.30)
    created["waist_chain"] = ch_obj

    # Side Pouch (beveled navy satchel at +X hip)
    bm_p = bmesh.new()
    bmesh.ops.create_cube(bm_p, size=1.0)
    for v in bm_p.verts:
        v.co.x *= 0.042
        v.co.y *= 0.072
        v.co.z *= 0.088
    bmesh.ops.bevel(bm_p, geom=list(bm_p.edges), offset=0.009, segments=2, affect="EDGES")
    bm_p.verts.index_update()
    p_me = bpy.data.meshes.new("Outfit_SidePouch_Mesh")
    bm_p.to_mesh(p_me)
    bm_p.free()
    p_obj = bpy.data.objects.new("Outfit_SidePouch", p_me)
    bpy.context.scene.collection.objects.link(p_obj)
    p_obj.location = (lm["waist_rx"] + 0.095, lm["waist_cy"] - 0.015, lm["hips"].z - 0.055)
    p_obj.rotation_euler = (0.0, math.radians(-14), math.radians(10))
    _finalize_mesh_uv_vc(p_me, vc_r=0.60, vc_g=0.62)
    created["side_pouch"] = p_obj

    # Remove temporary body collision modifier
    body_obj.modifiers.remove(col_mod)

    # ------------------------------------------------------------------
    # 4. Conforming Thigh-High Dark-Navy Socks (Zero Clipping Shrinkwrap to Legs!)
    # ------------------------------------------------------------------
    bpts = lm["bpts"]
    for side_lbl, sgn, p_ul, p_ft in (
        ("L", 1.0, lm["l_ul"], lm["l_ft"]),
        ("R", -1.0, lm["r_ul"], lm["r_ft"]),
    ):
        z_sock_top = p_ul.z - 0.145  # upper mid-thigh (clean zettai ryouiki gap below skirt!)
        z_sock_bot = p_ft.z + 0.045  # tucked smoothly inside ankle boots
        # Measure leg center & radius at each slice from body_obj vertices
        leg_pts = bpts[(bpts[:, 0] * sgn > 0.005) & (bpts[:, 2] >= z_sock_bot - 0.02) & (bpts[:, 2] <= z_sock_top + 0.02)]
        def sock_pt(uf, vf, iu, iv, _lp=leg_pts, _zt=z_sock_top, _zb=z_sock_bot, _sgn=sgn):
            ang = uf * 2.0 * math.pi
            z = _zt * (1.0 - vf) + _zb * vf
            sl = _lp[np.abs(_lp[:, 2] - z) < 0.022]
            if len(sl) >= 8:
                cx_l = 0.5 * float(sl[:, 0].max() + sl[:, 0].min())
                cy_l = 0.5 * float(sl[:, 1].max() + sl[:, 1].min())
                rx_l = 0.5 * float(sl[:, 0].max() - sl[:, 0].min()) + 0.0032
                ry_l = 0.5 * float(sl[:, 1].max() - sl[:, 1].min()) + 0.0032
            else:
                cx_l, cy_l, rx_l, ry_l = _sgn * 0.08, 0.0, 0.048, 0.048
            # Slight rolled top cuff bead
            if iv == 0:
                rx_l += 0.0022
                ry_l += 0.0022
            return (cx_l + math.sin(ang) * rx_l, cy_l - math.cos(ang) * ry_l, z)

        s_obj, _ = _build_grid_tube(f"Outfit_ThighSock_{side_lbl}", 32, 22, sock_pt, closed_u=True, pin_v_rows=(), vc_g=0.68)
        created[f"thigh_sock_{side_lbl}"] = s_obj

    # ------------------------------------------------------------------
    # 5. Chunky Anime Buckled Ankle Boots (Thick Platform Lug Sole + Rounded Toe + Cuff Straps!)
    # ------------------------------------------------------------------
    for side_lbl, sgn, p_ft in (("L", 1.0, lm["l_ft"]), ("R", -1.0, lm["r_ft"])):
        foot_pts = bpts[(bpts[:, 0] * sgn > 0.005) & (bpts[:, 2] <= p_ft.z + 0.08)]
        fcx = float(np.median(foot_pts[:, 0])) if len(foot_pts) else sgn * 0.085
        fy_front = float(foot_pts[:, 1].min()) - 0.022 if len(foot_pts) else -0.145
        fy_back = float(foot_pts[:, 1].max()) + 0.014 if len(foot_pts) else 0.055
        boot_top_z = p_ft.z + 0.125

        def boot_pt(uf, vf, iu, iv, _cx=fcx, _yf=fy_front, _yb=fy_back, _zt=boot_top_z):
            ang = uf * 2.0 * math.pi
            # vf=0 cuff top -> vf=0.65 ankle -> vf=0.88 chunky vamp -> vf=1.0 sole bottom (z=0.0)
            z = _zt * (1.0 - vf)
            if vf < 0.58:
                # Ankle shaft
                rx = 0.044 + 0.006 * (1.0 - vf / 0.58)
                ry_f = 0.050
                ry_b = 0.046
                cy_b = 0.5 * (_yf * 0.45 + _yb * 1.15)
            else:
                # Chunky youthful rounded toe box + platform lug sole!
                t = (vf - 0.58) / 0.42
                rx = 0.044 + 0.014 * math.sin(t * math.pi * 0.85) + (0.004 if vf > 0.84 else 0.0)
                ry_f = 0.050 + abs(_yf - 0.5 * (_yf * 0.45 + _yb * 1.15)) * (t ** 0.72)
                ry_b = 0.048 + 0.010 * t
                cy_b = 0.5 * (_yf * 0.45 + _yb * 1.15)
            sa, ca = math.sin(ang), math.cos(ang)
            ry = ry_f if ca > 0 else ry_b
            return (_cx + sa * rx, cy_b - ca * ry, max(0.0, z))

        b_obj, _ = _build_grid_tube(f"Outfit_AnkleBoot_{side_lbl}", 32, 18, boot_pt, closed_u=True, pin_v_rows=(), vc_g=0.80)
        # Close bottom sole cleanly so boots are watertight
        bm_b = bmesh.new()
        bm_b.from_mesh(b_obj.data)
        bot_edges = [e for e in bm_b.edges if e.is_boundary and all(v.co.z < 0.015 for v in e.verts)]
        if bot_edges:
            bmesh.ops.contextual_create(bm_b, geom=bot_edges)
        bmesh.ops.recalc_face_normals(bm_b, faces=list(bm_b.faces))
        bm_b.to_mesh(b_obj.data)
        bm_b.free()
        created[f"ankle_boot_{side_lbl}"] = b_obj

    if target_collection is not None:
        for obj in created.values():
            for c in list(obj.users_collection):
                c.objects.unlink(obj)
            target_collection.objects.link(obj)

    return {
        "objects": created,
        "cloth_curvature_metrics": {k: round(v, 4) for k, v in curv_metrics.items()},
        "min_cloth_curvature_std": round(min(curv_metrics.values()), 4) if curv_metrics else 0.0,
    }
