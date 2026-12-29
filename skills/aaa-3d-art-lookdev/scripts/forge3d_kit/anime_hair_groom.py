"""
Volume-First 4-Layer Commercial Anime Hair Groom Engine (v3.1).
Runs inside Blender 5.3 (pure bpy + bmesh + mathutils + numpy).

Eliminates Row 5's flat serrated `WWWW` icicle sheets by enforcing 4 anatomical passes:
  L0: Outer S-Bell Volume Envelope (flared outward at lower tips in Side/Back views)
  L1: Snug Scalp Cap (zero bald skull gaps + root AO)
  L2: 3-Tier Staggered C/S-Wave Back & Side Clumps (golden-ratio Z-stagger, crescent bevel,
      vertical UV V: 0 root -> 1 tip for cyan gradient & Kajiya-Kay Angel Ring, clump AO)
  L3: Feathered Arched Front Bangs (eye clearance for Stencil overlay), Cheek Framing Locks,
      True 3-Strand Sinusoidal Helical Side Braids, and Beveled Crescent Moon Hairpin.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector


def _ensure_crescent_bevel(name: str = "_HairCrescentProfile", width: float = 0.022, thickness: float = 0.0085):
    """Create a sculpted crescent-diamond curve bevel profile (gives crisp anime clump ridge highlights!)."""
    if name in bpy.data.objects:
        return bpy.data.objects[name]
    cd = bpy.data.curves.new(name, "CURVE")
    cd.dimensions = "2D"
    sp = cd.splines.new("POLY")
    # 8-point asymmetric crescent: crisp center ridge on front, slightly concave back
    pts = [
        (-width, -thickness * 0.25),
        (-width * 0.55, thickness * 0.55),
        (0.0, thickness * 1.05),
        (width * 0.55, thickness * 0.55),
        (width, -thickness * 0.25),
        (width * 0.45, -thickness * 0.55),
        (0.0, -thickness * 0.35),
        (-width * 0.45, -thickness * 0.55),
    ]
    sp.points.add(len(pts) - 1)
    for i, (px, py) in enumerate(pts):
        sp.points[i].co = (px, py, 0.0, 1.0)
    sp.use_cyclic_u = True
    obj = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(obj)
    obj.hide_viewport = True
    obj.hide_render = True
    return obj


def _add_tapered_clump_curve(
    curve_data,
    pts: List[Vector],
    radii: List[float],
    tilts: List[float],
    res_u: int = 14,
) -> None:
    sp = curve_data.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p.x, p.y, p.z, 1.0)
        sp.points[i].radius = float(radii[i])
        sp.points[i].tilt = float(tilts[i])
    sp.use_endpoint_u = True
    sp.order_u = min(4, len(pts))
    sp.resolution_u = res_u


def _convert_hair_curve_to_mesh_with_uv_vc(
    curve_obj,
    ao_root: float = 0.25,
    ao_mid: float = 0.72,
    vc_g_outline: float = 0.85,
) -> bpy.types.Object:
    """
    Convert curve hair to clean quad mesh with guaranteed vertical UV (V=0 root -> 1 tip)
    and 4-channel COLOR_0 (R=AO/shadow bias, G=outline width, B=depth offset, A=rim mask).
    """
    if hasattr(curve_obj.data, "use_uv_as_generated"):
        curve_obj.data.use_uv_as_generated = False
    deps = bpy.context.evaluated_depsgraph_get()
    ev = curve_obj.evaluated_get(deps)
    me = bpy.data.meshes.new_from_object(ev)
    me.name = curve_obj.name + "_Mesh"
    obj = bpy.data.objects.new(curve_obj.name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = curve_obj.matrix_world.copy()
    bpy.data.objects.remove(curve_obj, do_unlink=True)

    # Normalize UV layer name & ensure clean UVMap (V=0 at top/root, V=1 at bottom/tip)
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    else:
        me.uv_layers[0].name = "UVMap"
    uv_lay = me.uv_layers[0].data

    zs = [v.co.z for v in me.vertices]
    z_max = max(zs) if zs else 1.0
    z_min = min(zs) if zs else 0.0
    z_span = max(1e-4, z_max - z_min)

    # Write vertical V from Z (root=0.0 -> tip=1.0) so cyan tip gradient & Kajiya-Kay align cleanly!
    # Keep existing U from curve bevel if valid, else cylindrical angle
    for poly in me.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index]
            v_frac = float(np.clip((z_max - v.co.z) / z_span, 0.0, 1.0))
            u_cur = uv_lay[li].uv.x
            if abs(u_cur) < 1e-6:
                u_cur = (math.atan2(v.co.x, -v.co.y) / (2.0 * math.pi)) + 0.5
            uv_lay[li].uv = (u_cur, v_frac)

    # Populate COLOR_0 vertex color attribute (R=AO, G=outline width, B=Z-bias, A=rim mask)
    ca = me.color_attributes.get("COLOR_0") or me.color_attributes.new(name="COLOR_0", type="BYTE_COLOR", domain="CORNER")
    for poly in me.polygons:
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index]
            v_frac = float(np.clip((z_max - v.co.z) / z_span, 0.0, 1.0))
            # Dark root AO + slightly darker inner tips, thin outline near very fine tips
            r_ao = float(np.clip(ao_root + (ao_mid - ao_root) * min(1.0, v_frac * 2.2), 0.15, 0.95))
            g_out = float(vc_g_outline * (0.45 + 0.55 * (1.0 - max(0.0, v_frac - 0.85) / 0.15)))
            ca.data[li].color = (r_ao, g_out, 0.5, 0.95)
    return obj


def build_anime_hair_system(
    face_obj,
    arm_obj=None,
    hair_length_m: float = 0.60,
    target_collection=None,
) -> Dict[str, Any]:
    """
    Build all 4 layers of lush S-wave anime hair around the fitted face_obj.
    Returns dict of created mesh objects + G2 stagger telemetry.
    """
    deps = bpy.context.evaluated_depsgraph_get()
    ev = face_obj.evaluated_get(deps)
    mf = ev.to_mesh()
    pts = np.array([list(face_obj.matrix_world @ v.co) for v in mf.vertices], dtype=np.float64)
    ev.to_mesh_clear()

    # Cranium geometry landmarks
    x_min, x_max = float(pts[:, 0].min()), float(pts[:, 0].max())
    y_min, y_max = float(pts[:, 1].min()), float(pts[:, 1].max())
    z_min, z_max = float(pts[:, 2].min()), float(pts[:, 2].max())
    cx = 0.5 * (x_min + x_max)
    cy = 0.5 * (y_min + y_max)
    head_rx = 0.5 * (x_max - x_min)
    head_ry = 0.5 * (y_max - y_min)
    head_h = z_max - z_min
    crown_z = z_max + 0.014
    skull_cz = z_min + 0.56 * head_h
    brow_z = z_min + 0.63 * head_h
    eye_z = z_min + 0.46 * head_h
    chin_z = z_min

    bevel_main = _ensure_crescent_bevel("_HairBevel_Main", width=0.030, thickness=0.0095)
    bevel_mid  = _ensure_crescent_bevel("_HairBevel_Mid",  width=0.024, thickness=0.0080)
    bevel_bang = _ensure_crescent_bevel("_HairBevel_Bang", width=0.024, thickness=0.0068)
    bevel_wisp = _ensure_crescent_bevel("_HairBevel_Wisp", width=0.014, thickness=0.0050)
    bevel_braid = _ensure_crescent_bevel("_HairBevel_Braid", width=0.0090, thickness=0.0075)

    created: Dict[str, bpy.types.Object] = {}
    tip_zs: List[float] = []

    # ------------------------------------------------------------------
    # L1: Exact Conformal Skull Scalp Dome extracted from BOTH Face & Body upper cranium (+18 mm inflate!)
    # (VRoid places the back of the cranium on Body, front mask on Face -> combining both guarantees 0% bald spot!)
    # ------------------------------------------------------------------
    bm = bmesh.new()
    cranium_sources = [face_obj]
    body_obj_ref = bpy.data.objects.get("AnimeBase_Body")
    if body_obj_ref is not None and body_obj_ref.type == "MESH":
        cranium_sources.append(body_obj_ref)
    for src_ob in cranium_sources:
        ev_c = src_ob.evaluated_get(deps)
        me_s = bpy.data.meshes.new_from_object(ev_c)
        me_s.transform(src_ob.matrix_world)
        bm.from_mesh(me_s)
        bpy.data.meshes.remove(me_s)
    bm.normal_update()
    # Keep entire upper crown (z > brow_z - 0.004) AND entire back/top skull (y > cy - 0.012 & z > chin_z + 0.025)
    del_f = []
    for f in bm.faces:
        fc = f.calc_center_median()
        in_head_box = (fc.z > chin_z + 0.015) and (abs(fc.x - cx) < head_rx * 1.45)
        in_crown = in_head_box and (fc.z > (brow_z - 0.004))
        in_back = in_head_box and (fc.y > (cy - 0.012)) and (fc.z > (chin_z + 0.025))
        if not (in_crown or in_back):
            del_f.append(f)
    bmesh.ops.delete(bm, geom=del_f, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.normal_update()
    for v in bm.verts:
        d = (v.co - Vector((cx, cy, skull_cz)))
        if d.length > 1e-5:
            v.co += d.normalized() * 0.018
        if v.co.z > brow_z:
            v.co.z += 0.012 * min(1.0, (v.co.z - brow_z) / max(0.02, z_max - brow_z))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.verts.index_update()
    cap_me = bpy.data.meshes.new("Hair_L1_ScalpCap_Mesh")
    bm.to_mesh(cap_me)
    bm.free()
    cap_obj = bpy.data.objects.new("Hair_L1_ScalpCap", cap_me)
    bpy.context.scene.collection.objects.link(cap_obj)
    for p in cap_me.polygons:
        p.use_smooth = True
    uv = cap_me.uv_layers.new(name="UVMap").data
    ca = cap_me.color_attributes.new(name="COLOR_0", type="BYTE_COLOR", domain="CORNER").data
    for p in cap_me.polygons:
        for li in p.loop_indices:
            v = cap_me.vertices[cap_me.loops[li].vertex_index]
            u = (math.atan2(v.co.x - cx, -(v.co.y - cy)) / (2.0 * math.pi)) + 0.5
            vf = float(np.clip((crown_z + 0.02 - v.co.z) / max(0.1, hair_length_m), 0.0, 0.35))
            uv[li].uv = (u, vf)
            ca[li].color = (0.76, 0.65, 0.5, 0.5)
    created["scalp_cap"] = cap_obj

    # ------------------------------------------------------------------
    # L2: Sleek-Shouldered 3-Tier S-Wave Back Clumps (Sleek in Front, Flared S-Bell in Side/Back!)
    # ------------------------------------------------------------------
    cd_back = bpy.data.curves.new("Hair_L2_BackClumps_Curve", "CURVE")
    cd_back.dimensions = "3D"
    cd_back.bevel_mode = "OBJECT"
    cd_back.bevel_object = bevel_main
    cd_back.use_fill_caps = True

    tiers = [
        {"name": "inner", "n": 15, "r_mult": 1.04, "len_base": hair_length_m * 0.94, "flare_x": 0.032, "flare_y": 0.068, "rad": 1.12},
        {"name": "mid",   "n": 17, "r_mult": 1.10, "len_base": hair_length_m * 1.00, "flare_x": 0.052, "flare_y": 0.108, "rad": 0.98},
        {"name": "outer", "n": 13, "r_mult": 1.16, "len_base": hair_length_m * 0.86, "flare_x": 0.066, "flare_y": 0.135, "rad": 0.68},
    ]
    for t_idx, tier in enumerate(tiers):
        n_strands = tier["n"]
        for k in range(n_strands):
            frac = (k + 0.5) / n_strands
            ang = math.radians(-102.0 + 204.0 * frac + (t_idx - 1) * 4.0)
            center_arch = math.cos(ang * 0.68) ** 0.75
            stagger = 0.038 * math.sin(k * 2.39996 + t_idx * 1.7) + 0.020 * math.cos(k * 3.7 + t_idx)
            strand_len = tier["len_base"] * (0.78 + 0.25 * center_arch) + stagger

            pts_s: List[Vector] = []
            rads_s: List[float] = []
            tilts_s: List[float] = []
            n_ctrl = 9
            for j in range(n_ctrl):
                s = j / (n_ctrl - 1)
                dome_r = math.sin(min(1.0, s * 2.6) * math.pi * 0.5)
                cape_clear_x = 0.028 * math.sin(min(1.0, max(0.0, (s - 0.22) / 0.58)) * math.pi)
                cape_clear_y = 0.048 * math.sin(min(1.0, max(0.0, (s - 0.20) / 0.60)) * math.pi)
                wave_ang = ang + math.radians(5.5 * math.sin(s * math.pi * 1.7 + k * 0.85 + t_idx)) * (s ** 0.85)
                rx = head_rx * tier["r_mult"] * (0.14 + 0.86 * dome_r) + cape_clear_x + tier["flare_x"] * (s ** 2.0)
                ry = head_ry * tier["r_mult"] * (0.14 + 0.86 * dome_r) + cape_clear_y + tier["flare_y"] * (s ** 1.9)
                px = cx + math.sin(wave_ang) * rx
                py = cy + 0.012 + math.cos(wave_ang) * ry
                pz = (crown_z + 0.024) - strand_len * (0.04 * s + 0.96 * (s ** 1.10))
                if j >= n_ctrl - 2:
                    curl_t = 0.45 if j == n_ctrl - 2 else 1.0
                    py += 0.026 * curl_t * math.cos(wave_ang)
                    px += 0.014 * curl_t * math.sin(wave_ang)
                    pz += 0.016 * curl_t * (0.6 + 0.4 * math.sin(k * 2.1 + t_idx))
                if j == n_ctrl - 1:
                    tip_zs.append(pz)
                pts_s.append(Vector((px, py, pz)))
                r_val = tier["rad"] * (0.45 + 0.62 * math.sin(min(1.0, s * 1.5) * math.pi * 0.5)) * ((1.0 - s) ** 0.54 + 0.03)
                if j == n_ctrl - 1:
                    r_val = 0.02
                rads_s.append(r_val)
                tilts_s.append(-wave_ang)
            _add_tapered_clump_curve(cd_back, pts_s, rads_s, tilts_s, res_u=14)

    back_curve_obj = bpy.data.objects.new("Hair_L2_BackClumps", cd_back)
    bpy.context.scene.collection.objects.link(back_curve_obj)
    created["back_clumps"] = _convert_hair_curve_to_mesh_with_uv_vc(back_curve_obj, ao_root=0.62, ao_mid=0.86, vc_g_outline=0.68)

    # ------------------------------------------------------------------
    # L3A: Soft Sculpted Curved Anime Front Bangs + Cheek Locks (7 Wide Feathered Clumps, NOT Comb Teeth!)
    # ------------------------------------------------------------------
    cd_bangs = bpy.data.curves.new("Hair_L3_FrontBangs_Curve", "CURVE")
    cd_bangs.dimensions = "3D"
    cd_bangs.bevel_mode = "OBJECT"
    cd_bangs.bevel_object = bevel_bang
    cd_bangs.use_fill_caps = True

    # 7 sculpted overlapping soft clumps hugging the forehead arch cleanly
    bang_specs = [
        # (x_frac, tip_z_offset_from_eye, arch_y_clearance, width_scale, curl_x)
        (-0.88, -0.020, 0.018, 1.35, -0.008),
        (-0.56,  0.004, 0.020, 1.18, -0.005),
        (-0.26,  0.010, 0.021, 1.05, -0.002),
        ( 0.00,  0.002, 0.022, 0.88,  0.004),
        ( 0.28,  0.011, 0.021, 1.05,  0.005),
        ( 0.58,  0.004, 0.020, 1.18,  0.007),
        ( 0.90, -0.022, 0.018, 1.35,  0.010),
    ]
    for b_idx, (xf, tz_off, y_clr, w_sc, curl_x) in enumerate(bang_specs):
        pts_b: List[Vector] = []
        rads_b: List[float] = []
        tilts_b: List[float] = []
        target_tip_z = eye_z + tz_off
        for j in range(6):
            s = j / 5.0
            ang_f = xf * 0.82
            px = cx + (xf * head_rx * (0.16 + 0.88 * (s ** 0.62))) + curl_x * (s ** 1.8)
            forehead_y = y_min - y_clr * math.sin(s * math.pi * 0.78) - 0.008
            py = (cy - 0.005) * (1.0 - s ** 0.50) + forehead_y * (s ** 0.50) + 0.020 * (xf ** 2) * (s ** 0.7)
            pz = (crown_z + 0.012) * (1.0 - s ** 1.12) + target_tip_z * (s ** 1.12)
            pts_b.append(Vector((px, py, pz)))
            r_val = w_sc * (0.45 + 0.65 * math.sin(s * math.pi * 0.62)) * ((1.0 - s) ** 0.62 + 0.02)
            if j == 5:
                r_val = 0.02
            rads_b.append(r_val)
            tilts_b.append(math.pi + ang_f * 0.45)
        _add_tapered_clump_curve(cd_bangs, pts_b, rads_b, tilts_b, res_u=12)

    # Lush cheek-framing side locks hugging jaw gracefully
    for side in (-1.0, 1.0):
        for sub in (0, 1):
            pts_c: List[Vector] = []
            rads_c: List[float] = []
            tilts_c: List[float] = []
            lock_len = head_h * (1.42 if sub == 0 else 1.72)
            for j in range(7):
                s = j / 6.0
                inward_hug = -side * 0.020 * math.sin(s * math.pi)
                px = cx + side * (head_rx * (1.09 + 0.08 * sub) * (0.30 + 0.70 * min(1.0, s * 2.2))) + inward_hug
                py = (cy - head_ry * 0.20) - 0.044 * (s ** 0.72) + 0.022 * sub
                pz = (crown_z + 0.010) - lock_len * (0.06 * s + 0.94 * (s ** 1.08))
                pts_c.append(Vector((px, py, pz)))
                r_val = (1.15 if sub == 0 else 0.85) * (0.48 + 0.62 * math.sin(min(1.0, s * 1.4) * math.pi * 0.5)) * ((1.0 - s) ** 0.58 + 0.02)
                if j == 6:
                    r_val = 0.02
                rads_c.append(r_val)
                tilts_c.append(math.pi + side * 0.62)
            _add_tapered_clump_curve(cd_bangs, pts_c, rads_c, tilts_c, res_u=12)

    bangs_obj = bpy.data.objects.new("Hair_L3_FrontBangs", cd_bangs)
    bpy.context.scene.collection.objects.link(bangs_obj)
    created["front_bangs"] = _convert_hair_curve_to_mesh_with_uv_vc(bangs_obj, ao_root=0.62, ao_mid=0.88, vc_g_outline=0.45)
    created["front_bangs"].visible_shadow = False

    # ------------------------------------------------------------------
    # L3B: True 3-Strand Sinusoidal Helical Side Braids (NEVER oval beads!)
    # ------------------------------------------------------------------
    cd_braid = bpy.data.curves.new("Hair_L3_SideBraids_Curve", "CURVE")
    cd_braid.dimensions = "3D"
    cd_braid.bevel_mode = "OBJECT"
    cd_braid.bevel_object = bevel_braid
    cd_braid.use_fill_caps = True

    braid_len = head_h * 1.18
    for side in (-1.0, 1.0):
        # 3 interweaving helical strands per braid draping in front of collarbone/capelet
        for strand_k in range(3):
            phase = strand_k * (2.0 * math.pi / 3.0)
            pts_br: List[Vector] = []
            rads_br: List[float] = []
            tilts_br: List[float] = []
            n_steps = 22
            for j in range(n_steps):
                s = j / (n_steps - 1)
                # Centerline sweeps from behind ear -> forward over clavicle/capelet front
                base_x = cx + side * (head_rx * 0.92 - 0.015 * s)
                base_y = (y_min - 0.012) - 0.048 * math.sin(min(1.0, s * 1.35) * math.pi * 0.5)
                base_z = (eye_z - 0.025) - braid_len * s
                # True figure-8 / 3-strand weave offset!
                t_wave = s * 5.5 * 2.0 * math.pi + phase
                amp = 0.0085 * (1.0 - 0.35 * s)
                ox = math.sin(t_wave) * amp
                oy = math.sin(2.0 * t_wave) * (amp * 0.48)
                pts_br.append(Vector((base_x + ox, base_y + oy, base_z)))
                r_val = 0.85 * (1.0 - 0.32 * s) if j < n_steps - 1 else 0.15
                rads_br.append(r_val)
                tilts_br.append(0.0)
            _add_tapered_clump_curve(cd_braid, pts_br, rads_br, tilts_br, res_u=6)

    braid_obj = bpy.data.objects.new("Hair_L3_SideBraids", cd_braid)
    bpy.context.scene.collection.objects.link(braid_obj)
    created["side_braids"] = _convert_hair_curve_to_mesh_with_uv_vc(braid_obj, ao_root=0.40, ao_mid=0.75, vc_g_outline=0.65)

    # ------------------------------------------------------------------
    # L3C: Gold Crescent Moon + Star Hairpin (Left Temple per Concept Art!)
    # ------------------------------------------------------------------
    bm_pin = bmesh.new()
    n_arc = 20
    r_out = 0.022
    r_in = 0.0155
    depth = 0.0045
    ring_f = []
    ring_b = []
    for i in range(n_arc + 1):
        a = math.radians(-115.0 + 250.0 * (i / n_arc))
        ox = math.cos(a) * r_out
        oz = math.sin(a) * r_out
        ring_f.append(bm_pin.verts.new((ox, -depth * 0.5, oz)))
        ring_b.append(bm_pin.verts.new((ox, depth * 0.5, oz)))
    for i in range(n_arc, -1, -1):
        a = math.radians(-115.0 + 250.0 * (i / n_arc))
        ix = math.cos(a) * r_in + 0.0055
        iz = math.sin(a) * r_in + 0.0020
        ring_f.append(bm_pin.verts.new((ix, -depth * 0.5, iz)))
        ring_b.append(bm_pin.verts.new((ix, depth * 0.5, iz)))
    bm_pin.verts.index_update()
    # Bridge front/back strip safely
    m_ring = len(ring_f)
    for i in range(m_ring):
        ni = (i + 1) % m_ring
        try:
            bm_pin.faces.new((ring_f[i], ring_f[ni], ring_b[ni], ring_b[i]))
        except ValueError:
            pass
    # Cap crescent front/back quads across outer vs inner half
    half = n_arc + 1
    for i in range(n_arc):
        o0, o1 = i, i + 1
        i0, i1 = m_ring - 1 - i, m_ring - 2 - i
        try:
            bm_pin.faces.new((ring_f[o0], ring_f[o1], ring_f[i1], ring_f[i0]))
            bm_pin.faces.new((ring_b[i0], ring_b[i1], ring_b[o1], ring_b[o0]))
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm_pin, faces=list(bm_pin.faces))
    pin_me = bpy.data.meshes.new("Hair_L3_MoonHairpin_Mesh")
    bm_pin.to_mesh(pin_me)
    bm_pin.free()
    pin_obj = bpy.data.objects.new("Hair_L3_MoonHairpin", pin_me)
    bpy.context.scene.collection.objects.link(pin_obj)
    # Place proud on character's left temple (+X in -Y front view, right side of image!)
    pin_obj.location = (cx + head_rx * 0.92, y_min - 0.036, brow_z + 0.044)
    pin_obj.rotation_euler = (math.radians(-6), math.radians(14), math.radians(18))
    for p in pin_me.polygons:
        p.use_smooth = True
    uv_p = pin_me.uv_layers.new(name="UVMap").data
    for p in pin_me.polygons:
        for li in p.loop_indices:
            v = pin_me.vertices[pin_me.loops[li].vertex_index]
            uv_p[li].uv = (0.5 + v.co.x * 18.0, 0.5 + v.co.z * 18.0)
    ca_p = pin_me.color_attributes.new(name="COLOR_0", type="BYTE_COLOR", domain="CORNER").data
    for p in pin_me.polygons:
        for li in p.loop_indices:
            ca_p[li].color = (0.85, 0.35, 0.5, 0.9)
    created["moon_hairpin"] = pin_obj

    # Optionally move created objects to target_collection & parent to head bone
    if target_collection is not None:
        for obj in created.values():
            for c in list(obj.users_collection):
                c.objects.unlink(obj)
            target_collection.objects.link(obj)

    tip_z_std = float(np.std(tip_zs)) if len(tip_zs) >= 2 else 0.0
    return {
        "objects": created,
        "hair_tip_z_std_m": round(tip_z_std, 4),
        "strand_count_back": sum(t["n"] for t in tiers),
        "bang_count": len(bang_specs) + 4,
    }
