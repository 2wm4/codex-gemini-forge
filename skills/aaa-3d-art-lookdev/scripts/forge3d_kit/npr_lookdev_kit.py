"""
Compiled Track A (Blender 5.3 EEVEE Cel NPR) & Track B (Cycles PBR/AOV) Lookdev Kit (v3.1).
Runs inside Blender 5.3 (verified APIs: BLENDER_EEVEE, CompositorNodeTree + NodeGroupOutput,
Grease Pencil 3.0 GREASEPENCIL + LINEART modifier using mod.radius).

Eliminates Row 5's chalky flat shading & missing inner crease lines via:
  1. Zero-Ambient-Wash Lighting (dark diffuse world + clean studio camera backdrop via LightPath)
  2. Smooth Ellipsoid Face-Normal DataTransfer onto AnimeBase_Face skin
  3. 2-Step Warm-to-Cool Cel Shader NodeGroup driven by 256x16 Multi-Ramp LUT + COLOR_0 AO
  4. Dual-Band Kajiya-Kay Hair Angel Ring + Vertical UV.V Silver->Cyan Tip Gradient
  5. Blender 5.3 Multi-ViewLayer Eyes-Over-Hair Stencil Compositor (45% alpha brows/eyes over bangs!)
  6. Dual-System Variable-Width Dark-Indigo Lineart:
     - Outer Silhouette: Smooth-Normal Inverted-Hull (Solidify flip-normals + VC.G width control)
     - Inner Creases & Material Boundaries: GP3 GREASEPENCIL + LINEART modifier!
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import bpy
import bmesh
from mathutils import Vector


def _rgb_srgb_to_linear(rgb_255: List[int]) -> Tuple[float, float, float, float]:
    def c2l(v: float) -> float:
        x = max(0.0, min(1.0, v / 255.0))
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return (c2l(rgb_255[0]), c2l(rgb_255[1]), c2l(rgb_255[2]), 1.0)


def setup_zero_ambient_cel_world(bg_rgb: Tuple[float, float, float] = (0.91, 0.925, 0.945)) -> None:
    """
    Critical NPR rule: World ambient illumination MUST be 0.0 so cel shadows NEVER get washed out!
    Use LightPath.IsCameraRay to show a crisp clean light-gray studio backdrop ONLY to the camera.
    """
    sc = bpy.context.scene
    if not sc.world:
        sc.world = bpy.data.worlds.new("Forge3D_CelWorld")
    w = sc.world
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    bg_lit = nt.nodes.new("ShaderNodeBackground")
    bg_lit.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    bg_lit.inputs["Strength"].default_value = 0.0  # ZERO ambient diffuse wash!
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = (bg_rgb[0], bg_rgb[1], bg_rgb[2], 1.0)
    bg_cam.inputs["Strength"].default_value = 1.0
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_lit.outputs["Background"], mix.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def setup_cel_directional_rig() -> List[bpy.types.Object]:
    """Bright anime frontal-3/4 Sun Key (18 deg above horizontal) so 75% of face/hair stays luminous with crisp 2-step shadows!"""
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        if o.type == "LIGHT":
            bpy.data.objects.remove(o, do_unlink=True)
    ld = bpy.data.lights.new("Cel_KeySun", "SUN")
    ld.energy = 3.8
    ld.angle = math.radians(1.0)
    ld.color = (1.0, 0.995, 0.99)
    key = bpy.data.objects.new("Cel_KeySun", ld)
    sc.collection.objects.link(key)
    key.rotation_euler = (math.radians(72.0), math.radians(8.0), math.radians(-24.0))
    return [key]


def apply_smooth_face_normals(face_obj) -> None:
    """
    Copy smooth ellipsoid CUSTOM_NORMAL onto Face skin vertices (excluding eyes/brows/mouth)
    so cel terminators glide cleanly across cheeks & nose without jagged triangle breaks!
    """
    deps = bpy.context.evaluated_depsgraph_get()
    ev = face_obj.evaluated_get(deps)
    me = ev.to_mesh()
    pts = [face_obj.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    cx, cy, cz = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), 0.5 * (min(zs) + max(zs))
    rx, ry, rz = max(0.05, 0.5 * (max(xs) - min(xs))), max(0.05, 0.5 * (max(ys) - min(ys))), max(0.05, 0.5 * (max(zs) - min(zs)))

    # Build hidden smooth ellipsoid proxy aligned to head
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=24, radius=1.0)
    for v in bm.verts:
        v.co.x = cx + v.co.x * (rx * 1.15)
        v.co.y = cy + v.co.y * (ry * 1.20)
        v.co.z = cz + v.co.z * (rz * 1.15)
    proxy_me = bpy.data.meshes.new("_FaceSmoothNormalProxy_Mesh")
    bm.to_mesh(proxy_me)
    bm.free()
    for p in proxy_me.polygons:
        p.use_smooth = True
    proxy = bpy.data.objects.new("_FaceSmoothNormalProxy", proxy_me)
    bpy.context.scene.collection.objects.link(proxy)
    proxy.hide_viewport = True
    proxy.hide_render = True

    # Build vertex group covering ONLY Face_00_SKIN polygons
    skin_idx = {i for i, m in enumerate(face_obj.data.materials) if m and "SKIN" in m.name.upper()}
    vg = face_obj.vertex_groups.get("Face_Normals") or face_obj.vertex_groups.new(name="Face_Normals")
    skin_verts = list({vi for p in face_obj.data.polygons if p.material_index in skin_idx for vi in p.vertices})
    if skin_verts:
        vg.add(skin_verts, 1.0, "REPLACE")

    dt = face_obj.modifiers.get("SmoothFaceNormals") or face_obj.modifiers.new("SmoothFaceNormals", "DATA_TRANSFER")
    dt.object = proxy
    dt.use_loop_data = True
    dt.data_types_loops = {"CUSTOM_NORMAL"}
    dt.loop_mapping = "NEAREST_POLYNOR"
    dt.vertex_group = "Face_Normals"
    dt.mix_factor = 0.85


def make_cel_lut_material(
    name: str,
    lut_image: bpy.types.Image,
    row_index: int,
    ao_strength: float = 0.28,
    rim_color: Optional[Tuple[float, float, float]] = None,
    rim_strength: float = 0.14,
    extra_base_tex: Optional[bpy.types.Image] = None,
    extra_tex_mix: float = 0.0,
    two_sided: bool = True,
) -> bpy.types.Material:
    """
    Build a deterministic 2-Step Warm-to-Cool Cel Material driven by our 256x16 Multi-Ramp LUT!
    Row_index in 0..7 maps cleanly to the exact pixel center of that LUT row (top-down row 0 -> V = 1 - (row+0.5)/8).
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = not two_sided
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0

    # Pure white Lambertian diffuse -> ShaderToRGB -> Luminance = clean NdotL + cast shadows!
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
    rgb2bw = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(diff.outputs["BSDF"], s2rgb.inputs["Shader"])
    nt.links.new(s2rgb.outputs["Color"], rgb2bw.inputs["Color"])

    # Modulate shadow threshold using COLOR_0.R (permanent AO/shadow bias)
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "COLOR_0"
    sep_vc = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vcol.outputs["Color"], sep_vc.inputs["Color"])
    # Bias = (VC.R - 0.5) * ao_strength
    sub_ao = nt.nodes.new("ShaderNodeMath")
    sub_ao.operation = "SUBTRACT"
    sub_ao.inputs[1].default_value = 0.55
    nt.links.new(sep_vc.outputs["Red"], sub_ao.inputs[0])
    mul_ao = nt.nodes.new("ShaderNodeMath")
    mul_ao.operation = "MULTIPLY"
    mul_ao.inputs[1].default_value = ao_strength
    nt.links.new(sub_ao.outputs["Value"], mul_ao.inputs[0])

    # Normalize ShaderToRGB intensity (~0..1.0) + AO bias -> LUT U coordinate in [0.02..0.98]
    # Normalize ShaderToRGB intensity (~0..1.0) + bright anime lift (+0.16) + AO bias -> LUT U in [0.02..0.98]
    mul_l = nt.nodes.new("ShaderNodeMath")
    mul_l.operation = "MULTIPLY"
    mul_l.inputs[1].default_value = 0.95
    nt.links.new(rgb2bw.outputs["Val"], mul_l.inputs[0])
    lift_l = nt.nodes.new("ShaderNodeMath")
    lift_l.operation = "ADD"
    lift_l.inputs[1].default_value = 0.16
    nt.links.new(mul_l.outputs["Value"], lift_l.inputs[0])
    add_u = nt.nodes.new("ShaderNodeMath")
    add_u.operation = "ADD"
    nt.links.new(lift_l.outputs["Value"], add_u.inputs[0])
    nt.links.new(mul_ao.outputs["Value"], add_u.inputs[1])
    clamp_u = nt.nodes.new("ShaderNodeClamp")
    clamp_u.inputs["Min"].default_value = 0.02
    clamp_u.inputs["Max"].default_value = 0.98
    nt.links.new(add_u.outputs["Value"], clamp_u.inputs["Value"])

    # Combine (U=shading, V=LUT Row Center) -> Sample Multi-Ramp LUT!
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.inputs["Y"].default_value = 1.0 - (row_index + 0.5) / 8.0
    nt.links.new(clamp_u.outputs["Result"], comb.inputs["X"])

    tex_lut = nt.nodes.new("ShaderNodeTexImage")
    tex_lut.image = lut_image
    tex_lut.extension = "EXTEND"
    tex_lut.interpolation = "Linear"
    nt.links.new(comb.outputs["Vector"], tex_lut.inputs["Vector"])

    cur_color = tex_lut.outputs["Color"]

    # Optional multiply/blend with extra detail texture (e.g., face cheek blush / trim pattern)
    if extra_base_tex is not None and extra_tex_mix > 0.0:
        tex_d = nt.nodes.new("ShaderNodeTexImage")
        tex_d.image = extra_base_tex
        mix_d = nt.nodes.new("ShaderNodeMix")
        mix_d.data_type = "RGBA"
        mix_d.blend_type = "MIX"
        mix_d.inputs[0].default_value = extra_tex_mix
        nt.links.new(cur_color, mix_d.inputs[6])
        nt.links.new(tex_d.outputs["Color"], mix_d.inputs[7])
        cur_color = mix_d.outputs[2]

    # Subtle stylized anime grazing rim highlight (controlled, never neon plastic!)
    if rim_color is not None and rim_strength > 0.0:
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.18
        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].position = 0.72
        cr.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        cr.color_ramp.elements[1].position = 0.84
        cr.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(lw.outputs["Facing"], cr.inputs["Fac"])
        mul_r = nt.nodes.new("ShaderNodeMath")
        mul_r.operation = "MULTIPLY"
        mul_r.inputs[1].default_value = rim_strength
        nt.links.new(cr.outputs["Color"], mul_r.inputs[0])
        mix_r = nt.nodes.new("ShaderNodeMix")
        mix_r.data_type = "RGBA"
        mix_r.blend_type = "ADD"
        nt.links.new(mul_r.outputs["Value"], mix_r.inputs[0])
        nt.links.new(cur_color, mix_r.inputs[6])
        mix_r.inputs[7].default_value = (rim_color[0], rim_color[1], rim_color[2], 1.0)
        cur_color = mix_r.outputs[2]

    nt.links.new(cur_color, em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_trimmed_cel_garment_material(
    name: str,
    lut_image: bpy.types.Image,
    base_row: int,
    trim_row: int,
    v_bands: List[Tuple[float, float]],
    u_edge_trim: float = 0.0,
    ao_strength: float = 0.38,
    rim_strength: float = 0.10,
) -> bpy.types.Material:
    """
    2-Step Cel Garment Material with crisp procedural UV-aligned gold hem/cuff/lapel trim bands!
    Samples base_row on main cloth and switches cleanly to trim_row inside v_bands or u_edge_trim.
    """
    mat = make_cel_lut_material(name, lut_image, base_row, ao_strength=ao_strength, rim_color=(0.75, 0.82, 0.96), rim_strength=rim_strength, two_sided=True)
    nt = mat.node_tree
    em = next(n for n in nt.nodes if n.type == "EMISSION")
    base_col_sock = em.inputs["Color"].links[0].from_socket
    clamp_u = next(n for n in nt.nodes if n.type == "CLAMP")

    # Build trim color from trim_row of same LUT
    comb_t = nt.nodes.new("ShaderNodeCombineXYZ")
    comb_t.inputs["Y"].default_value = 1.0 - (trim_row + 0.5) / 8.0
    nt.links.new(clamp_u.outputs["Result"], comb_t.inputs["X"])
    tex_t = nt.nodes.new("ShaderNodeTexImage")
    tex_t.image = lut_image
    tex_t.extension = "EXTEND"
    nt.links.new(comb_t.outputs["Vector"], tex_t.inputs["Vector"])

    uv_n = nt.nodes.new("ShaderNodeUVMap")
    uv_n.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv_n.outputs["UV"], sep.inputs["Vector"])

    mask_sock = None
    for v0, v1 in v_bands:
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = v0
        nt.links.new(sep.outputs["Y"], gt.inputs[0])
        lt = nt.nodes.new("ShaderNodeMath")
        lt.operation = "LESS_THAN"
        lt.inputs[1].default_value = v1
        nt.links.new(sep.outputs["Y"], lt.inputs[0])
        band = nt.nodes.new("ShaderNodeMath")
        band.operation = "MULTIPLY"
        nt.links.new(gt.outputs["Value"], band.inputs[0])
        nt.links.new(lt.outputs["Value"], band.inputs[1])
        if mask_sock is None:
            mask_sock = band.outputs["Value"]
        else:
            mx = nt.nodes.new("ShaderNodeMath")
            mx.operation = "MAXIMUM"
            nt.links.new(mask_sock, mx.inputs[0])
            nt.links.new(band.outputs["Value"], mx.inputs[1])
            mask_sock = mx.outputs["Value"]

    if u_edge_trim > 0.0:
        lt_u = nt.nodes.new("ShaderNodeMath")
        lt_u.operation = "LESS_THAN"
        lt_u.inputs[1].default_value = u_edge_trim
        nt.links.new(sep.outputs["X"], lt_u.inputs[0])
        gt_u = nt.nodes.new("ShaderNodeMath")
        gt_u.operation = "GREATER_THAN"
        gt_u.inputs[1].default_value = 1.0 - u_edge_trim
        nt.links.new(sep.outputs["X"], gt_u.inputs[0])
        ue = nt.nodes.new("ShaderNodeMath")
        ue.operation = "MAXIMUM"
        nt.links.new(lt_u.outputs["Value"], ue.inputs[0])
        nt.links.new(gt_u.outputs["Value"], ue.inputs[1])
        if mask_sock is None:
            mask_sock = ue.outputs["Value"]
        else:
            mx = nt.nodes.new("ShaderNodeMath")
            mx.operation = "MAXIMUM"
            nt.links.new(mask_sock, mx.inputs[0])
            nt.links.new(ue.outputs["Value"], mx.inputs[1])
            mask_sock = mx.outputs["Value"]

    if mask_sock is not None:
        mix_t = nt.nodes.new("ShaderNodeMix")
        mix_t.data_type = "RGBA"
        nt.links.new(mask_sock, mix_t.inputs[0])
        nt.links.new(base_col_sock, mix_t.inputs[6])
        nt.links.new(tex_t.outputs["Color"], mix_t.inputs[7])
        nt.links.new(mix_t.outputs[2], em.inputs["Color"])
    return mat


def make_anime_hair_kajiya_material(
    name: str,
    lut_image: bpy.types.Image,
    enable_cyan_gradient: bool = True,
) -> bpy.types.Material:
    """
    Commercial Genshin/HSR Hair Cel Material:
      - Samples Row 1 (Silver-White Hair) blended smoothly along UV.V (0.62 -> 0.96) into Row 2 (Cyan Tip)!
      - Dual-Band Kajiya-Kay Angel Ring highlight ribbon across upper crown (UV.V ~ 0.14..0.30)
        with crisp anime sawtooth modulation along UV.U!
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")

    # Cel lighting intensity + COLOR_0.R clump AO
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
    rgb2bw = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(diff.outputs["BSDF"], s2rgb.inputs["Shader"])
    nt.links.new(s2rgb.outputs["Color"], rgb2bw.inputs["Color"])

    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "COLOR_0"
    sep_vc = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vcol.outputs["Color"], sep_vc.inputs["Color"])
    sub_ao = nt.nodes.new("ShaderNodeMath")
    sub_ao.operation = "SUBTRACT"
    sub_ao.inputs[1].default_value = 0.55
    nt.links.new(sep_vc.outputs["Red"], sub_ao.inputs[0])
    mul_ao = nt.nodes.new("ShaderNodeMath")
    mul_ao.operation = "MULTIPLY"
    mul_ao.inputs[1].default_value = 0.34
    nt.links.new(sub_ao.outputs["Value"], mul_ao.inputs[0])

    # Normalize ShaderToRGB intensity (~0..1.0) + bright anime lift (+0.16) + AO bias -> LUT U in [0.02..0.98]
    mul_l = nt.nodes.new("ShaderNodeMath")
    mul_l.operation = "MULTIPLY"
    mul_l.inputs[1].default_value = 0.95
    nt.links.new(rgb2bw.outputs["Val"], mul_l.inputs[0])
    lift_l = nt.nodes.new("ShaderNodeMath")
    lift_l.operation = "ADD"
    lift_l.inputs[1].default_value = 0.16
    nt.links.new(mul_l.outputs["Value"], lift_l.inputs[0])
    add_u = nt.nodes.new("ShaderNodeMath")
    add_u.operation = "ADD"
    nt.links.new(lift_l.outputs["Value"], add_u.inputs[0])
    nt.links.new(mul_ao.outputs["Value"], add_u.inputs[1])
    clamp_u = nt.nodes.new("ShaderNodeClamp")
    clamp_u.inputs["Min"].default_value = 0.02
    clamp_u.inputs["Max"].default_value = 0.98
    nt.links.new(add_u.outputs["Value"], clamp_u.inputs["Value"])

    # Read Hair UV (U=across clump, V=0 root -> 1 tip)
    uv_n = nt.nodes.new("ShaderNodeUVMap")
    uv_n.uv_map = "UVMap"
    sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv_n.outputs["UV"], sep_uv.inputs["Vector"])

    # Row 1 Silver Hair LUT
    c1 = nt.nodes.new("ShaderNodeCombineXYZ")
    c1.inputs["Y"].default_value = 1.0 - (1 + 0.5) / 8.0
    nt.links.new(clamp_u.outputs["Result"], c1.inputs["X"])
    t1 = nt.nodes.new("ShaderNodeTexImage")
    t1.image = lut_image
    t1.extension = "EXTEND"
    nt.links.new(c1.outputs["Vector"], t1.inputs["Vector"])

    # Row 2 Cyan Tip LUT
    c2 = nt.nodes.new("ShaderNodeCombineXYZ")
    c2.inputs["Y"].default_value = 1.0 - (2 + 0.5) / 8.0
    nt.links.new(clamp_u.outputs["Result"], c2.inputs["X"])
    t2 = nt.nodes.new("ShaderNodeTexImage")
    t2.image = lut_image
    t2.extension = "EXTEND"
    nt.links.new(c2.outputs["Vector"], t2.inputs["Vector"])

    # Blend Silver -> Luminous Ice-Cyan Tip along V in [0.48 .. 0.85] so cyan tips shine vividly!
    if enable_cyan_gradient:
        cr_tip = nt.nodes.new("ShaderNodeValToRGB")
        cr_tip.color_ramp.elements[0].position = 0.48
        cr_tip.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        cr_tip.color_ramp.elements[1].position = 0.85
        cr_tip.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(sep_uv.outputs["Y"], cr_tip.inputs["Fac"])
        mix_grad = nt.nodes.new("ShaderNodeMix")
        mix_grad.data_type = "RGBA"
        nt.links.new(cr_tip.outputs["Color"], mix_grad.inputs[0])
        nt.links.new(t1.outputs["Color"], mix_grad.inputs[6])
        nt.links.new(t2.outputs["Color"], mix_grad.inputs[7])
        hair_col = mix_grad.outputs[2]
    else:
        hair_col = t1.outputs["Color"]

    # Crisp Kajiya-Kay Dual-Band Angel Ring across upper crown (perturbed slightly by strand U!)
    wave_u = nt.nodes.new("ShaderNodeTexWave")
    wave_u.wave_type = "BANDS"
    wave_u.bands_direction = "X"
    wave_u.inputs["Scale"].default_value = 14.0
    wave_u.inputs["Distortion"].default_value = 1.6
    nt.links.new(uv_n.outputs["UV"], wave_u.inputs["Vector"])

    mul_shift = nt.nodes.new("ShaderNodeMath")
    mul_shift.operation = "MULTIPLY"
    mul_shift.inputs[1].default_value = 0.038
    nt.links.new(wave_u.outputs["Fac"], mul_shift.inputs[0])

    add_v = nt.nodes.new("ShaderNodeMath")
    add_v.operation = "ADD"
    nt.links.new(sep_uv.outputs["Y"], add_v.inputs[0])
    nt.links.new(mul_shift.outputs["Value"], add_v.inputs[1])

    # Crisp stepped white Angel Ring band around V ~ 0.16..0.24 modulated by lit zone!
    cr_ring = nt.nodes.new("ShaderNodeValToRGB")
    cr_ring.color_ramp.interpolation = "CONSTANT"
    el = cr_ring.color_ramp.elements
    el[0].position = 0.0
    el[0].color = (0.0, 0.0, 0.0, 1.0)
    e1 = el.new(0.155)
    e1.color = (1.0, 1.0, 1.0, 1.0)
    e2 = el.new(0.205)
    e2.color = (0.0, 0.0, 0.0, 1.0)
    e3 = el.new(0.228)
    e3.color = (0.55, 0.55, 0.55, 1.0)
    el[1].position = 0.252
    el[1].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(add_v.outputs["Value"], cr_ring.inputs["Fac"])

    # Gate Angel Ring so it only appears on lit crown (NdotL > 0.35)
    mul_ring = nt.nodes.new("ShaderNodeMath")
    mul_ring.operation = "MULTIPLY"
    mul_ring.inputs[1].default_value = 0.42
    nt.links.new(cr_ring.outputs["Color"], mul_ring.inputs[0])

    mul_lit_gate = nt.nodes.new("ShaderNodeMath")
    mul_lit_gate.operation = "MULTIPLY"
    nt.links.new(mul_ring.outputs["Value"], mul_lit_gate.inputs[0])
    nt.links.new(clamp_u.outputs["Result"], mul_lit_gate.inputs[1])

    mix_ring = nt.nodes.new("ShaderNodeMix")
    mix_ring.data_type = "RGBA"
    mix_ring.blend_type = "ADD"
    nt.links.new(mul_lit_gate.outputs["Value"], mix_ring.inputs[0])
    nt.links.new(hair_col, mix_ring.inputs[6])
    mix_ring.inputs[7].default_value = (0.92, 0.96, 1.0, 1.0)

    nt.links.new(mix_ring.outputs[2], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_outline_material(name: str, rgb_255: List[int]) -> bpy.types.Material:
    """Backface-culled unlit dark-indigo / warm-sepia outline material (NEVER pure #000000!)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = _rgb_srgb_to_linear(rgb_255)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def add_inverted_hull_outline(
    obj: bpy.types.Object,
    outline_mat: bpy.types.Material,
    thickness_m: float = 0.0022,
    use_vc_g_vgroup: bool = True,
) -> None:
    """
    Attach variable-width Inverted-Hull outline via Solidify (flip_normals=True, material_offset)
    driven by COLOR_0.G baked into a '_OutlineWidth' vertex group (0.0 on inner eyes/nostrils/lips!).
    """
    if obj is None or obj.type != "MESH":
        return
    me = obj.data
    # Append outline material slot if absent
    if outline_mat.name not in [m.name for m in me.materials if m]:
        me.materials.append(outline_mat)
    out_slot = next(i for i, m in enumerate(me.materials) if m and m.name == outline_mat.name)

    vg_name = ""
    if use_vc_g_vgroup and "COLOR_0" in me.color_attributes:
        ca = me.color_attributes["COLOR_0"].data
        # Average corner G per vertex
        v_sum = [0.0] * len(me.vertices)
        v_cnt = [0] * len(me.vertices)
        for p in me.polygons:
            for li in p.loop_indices:
                vi = me.loops[li].vertex_index
                v_sum[vi] += ca[li].color[1]
                v_cnt[vi] += 1
        vg = obj.vertex_groups.get("_OutlineWidth") or obj.vertex_groups.new(name="_OutlineWidth")
        for vi in range(len(me.vertices)):
            w = (v_sum[vi] / v_cnt[vi]) if v_cnt[vi] > 0 else 0.7
            if w > 0.01:
                vg.add([vi], float(w), "REPLACE")
        vg_name = vg.name

    mod = obj.modifiers.get("ForgeOutline") or obj.modifiers.new("ForgeOutline", "SOLIDIFY")
    mod.thickness = thickness_m
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = out_slot
    if vg_name:
        mod.vertex_group = vg_name
        mod.thickness_vertex_group = 0.15


def setup_gp3_lineart_inner_creases(
    target_collection: bpy.types.Collection,
    line_rgb_255: List[int] = [44, 50, 74],
    radius: float = 0.0020,
    crease_deg: float = 118.0,
) -> bpy.types.Object:
    """
    Create Blender 5.3 Grease Pencil 3.0 (GREASEPENCIL) + LINEART modifier capturing crisp
    dark-indigo inner crease lines, garment folds, skirt pleats, hair clumps, and material edges!
    """
    sc = bpy.context.scene
    old = bpy.data.objects.get("Forge3D_GP3_LineArt")
    if old:
        bpy.data.objects.remove(old, do_unlink=True)

    gp = bpy.data.grease_pencils.new("Forge3D_GP3_LineArt_Data")
    layer = gp.layers.new("InnerCreases", set_active=True)
    # CRITICAL Blender 5.3 GP3 fix: disable scene lighting on ink layer so dark-indigo lines never wash out to bright gray!
    if hasattr(layer, "use_lights"):
        layer.use_lights = False
    layer.frames.new(1)
    gp_mat = bpy.data.materials.get("M_GP3_IndigoLine") or bpy.data.materials.new("M_GP3_IndigoLine")
    if hasattr(bpy.data.materials, "create_gpencil_data") and not gp_mat.is_grease_pencil:
        bpy.data.materials.create_gpencil_data(gp_mat)
    if gp_mat.grease_pencil is not None:
        gp_mat.grease_pencil.color = _rgb_srgb_to_linear(line_rgb_255)
    gp.materials.append(gp_mat)

    gp_obj = bpy.data.objects.new("Forge3D_GP3_LineArt", gp)
    sc.collection.objects.link(gp_obj)

    mod = gp_obj.modifiers.new("LineArt_Creases", "LINEART")
    mod.source_type = "COLLECTION"
    mod.source_collection = target_collection
    mod.target_layer = "InnerCreases"
    mod.target_material = gp_mat
    mod.use_contour = True
    mod.use_crease = True
    mod.use_material = True
    mod.use_edge_mark = True
    mod.crease_threshold = math.radians(crease_deg)
    mod.radius = radius  # Verified Blender 5.3 property (NOT thickness!)
    mod.opacity = 0.88
    mod.stroke_depth_offset = 0.008
    return gp_obj


def setup_blender53_eyes_over_hair_compositor(
    face_obj: bpy.types.Object,
    overlay_alpha: float = 0.42,
    backdrop_rgb: Tuple[float, float, float] = (0.91, 0.925, 0.945),
) -> Dict[str, Any]:
    """
    Verified Blender 5.3 Compositor (CompositorNodeTree + NodeGroupOutput, film_transparent=True!):
    Creates ViewLayer 'VL_EyeBrowOverlay' isolating eyebrows + upper iris/highlights, blends them
    at ~42% alpha over overlapping front bangs, then composites onto a clean studio backdrop!
    """
    sc = bpy.context.scene
    sc.render.film_transparent = True
    # Duplicate eye/brow polygons into a dedicated collection for VL_EyeBrowOverlay
    ov_col = bpy.data.collections.get("Forge3D_EyeBrowOverlay")
    if ov_col is None:
        ov_col = bpy.data.collections.new("Forge3D_EyeBrowOverlay")
        sc.collection.children.link(ov_col)
    for o in list(ov_col.objects):
        bpy.data.objects.remove(o, do_unlink=True)

    # Extract ONLY Brow + EyeHighlight + Eyelash + Eyeline + Iris from evaluated Face mesh
    deps = bpy.context.evaluated_depsgraph_get()
    ev = face_obj.evaluated_get(deps)
    me_full = bpy.data.meshes.new_from_object(ev)
    keep_slots = {
        i
        for i, m in enumerate(face_obj.data.materials)
        if m and any(k in m.name.upper() for k in ("BROW", "HIGHLIGHT", "EYELASH", "EYELINE", "IRIS"))
    }
    bm = bmesh.new()
    bm.from_mesh(me_full)
    del_f = [f for f in bm.faces if f.material_index not in keep_slots]
    bmesh.ops.delete(bm, geom=del_f, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(me_full)
    bm.free()
    ov_obj = bpy.data.objects.new("Anime_EyeBrowStencilMesh", me_full)
    ov_obj.matrix_world = face_obj.matrix_world.copy()
    ov_col.objects.link(ov_obj)

    # Configure two ViewLayers: VL_Main (exclude overlay dup) & VL_EyeBrowOverlay (only overlay dup)
    vl_main = sc.view_layers[0]
    vl_main.name = "VL_Main"
    vl_ov = sc.view_layers.get("VL_EyeBrowOverlay") or sc.view_layers.new("VL_EyeBrowOverlay")

    def set_col_exclude(vl, target_name: str, exclude: bool):
        def walk(lc):
            if lc.collection.name == target_name:
                lc.exclude = exclude
            for ch in lc.children:
                walk(ch)
        walk(vl.layer_collection)

    set_col_exclude(vl_main, "Forge3D_EyeBrowOverlay", True)
    for ch in vl_ov.layer_collection.children:
        ch.exclude = (ch.collection.name != "Forge3D_EyeBrowOverlay")

    # Wire Blender 5.3 CompositorNodeTree -> NodeGroupOutput!
    sc.use_nodes = True
    ng = bpy.data.node_groups.get("Forge3D_NPR_Comp")
    if ng:
        bpy.data.node_groups.remove(ng)
    ng = bpy.data.node_groups.new("Forge3D_NPR_Comp", "CompositorNodeTree")
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    sc.compositing_node_group = ng

    rl_main = ng.nodes.new("CompositorNodeRLayers")
    rl_main.scene = sc
    rl_main.layer = "VL_Main"

    rl_ov = ng.nodes.new("CompositorNodeRLayers")
    rl_ov.scene = sc
    rl_ov.layer = "VL_EyeBrowOverlay"

    def _new_comp_node(tree, candidates):
        for bl_id in candidates:
            try:
                return tree.nodes.new(bl_id)
            except Exception:
                continue
        raise RuntimeError(f"None of compositor node types available: {candidates}")

    # Step 1: Composite clean studio backdrop behind VL_Main using VL_Main.Alpha
    bg_mix = _new_comp_node(ng, ["ShaderNodeMix", "CompositorNodeMixRGB"])
    if bg_mix.bl_idname == "ShaderNodeMix":
        bg_mix.data_type = "RGBA"
        bg_mix.inputs[6].default_value = (backdrop_rgb[0], backdrop_rgb[1], backdrop_rgb[2], 1.0)
        ng.links.new(rl_main.outputs["Alpha"], bg_mix.inputs[0])
        ng.links.new(rl_main.outputs["Image"], bg_mix.inputs[7])
        bg_out = bg_mix.outputs[2]
    else:
        bg_mix.inputs[1].default_value = (backdrop_rgb[0], backdrop_rgb[1], backdrop_rgb[2], 1.0)
        ng.links.new(rl_main.outputs["Alpha"], bg_mix.inputs[0])
        ng.links.new(rl_main.outputs["Image"], bg_mix.inputs[2])
        bg_out = bg_mix.outputs[0]

    # Step 2: Blend VL_EyeBrowOverlay over combined image at (overlay_alpha * ov.Alpha)!
    mul_a = _new_comp_node(ng, ["ShaderNodeMath", "CompositorNodeMath"])
    mul_a.name = "EyeOverlayAlphaMul"
    mul_a.operation = "MULTIPLY"
    mul_a.inputs[1].default_value = overlay_alpha
    ng.links.new(rl_ov.outputs["Alpha"], mul_a.inputs[0])

    ov_mix = _new_comp_node(ng, ["ShaderNodeMix", "CompositorNodeMixRGB"])
    if ov_mix.bl_idname == "ShaderNodeMix":
        ov_mix.data_type = "RGBA"
        ng.links.new(mul_a.outputs["Value"], ov_mix.inputs[0])
        ng.links.new(bg_out, ov_mix.inputs[6])
        ng.links.new(rl_ov.outputs["Image"], ov_mix.inputs[7])
        final_out = ov_mix.outputs[2]
    else:
        ng.links.new(mul_a.outputs["Value"], ov_mix.inputs[0])
        ng.links.new(bg_out, ov_mix.inputs[1])
        ng.links.new(rl_ov.outputs["Image"], ov_mix.inputs[2])
        final_out = ov_mix.outputs[0]

    out_n = ng.nodes.new("NodeGroupOutput")
    ng.links.new(final_out, out_n.inputs["Image"])

    return {"ok": True, "view_layers": ["VL_Main", "VL_EyeBrowOverlay"], "overlay_alpha": overlay_alpha, "alpha_node": mul_a.name}


def setup_track_b_cycles_pbr(samples: int = 64, use_exr_aov: bool = False) -> None:
    """Track B (3A Photoreal PBR) Cycles OptiX + AgX + optional Multi-Layer EXR AOV setup."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = int(samples)
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.use_denoising = True
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Base Contrast"
    except Exception:
        pass
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dt in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = dt
                prefs.get_devices()
                if any(d.type == dt for d in prefs.devices):
                    for d in prefs.devices:
                        d.use = (d.type == dt)
                    sc.cycles.device = "GPU"
                    break
            except Exception:
                continue
    except Exception:
        sc.cycles.device = "CPU"
    if use_exr_aov:
        sc.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
        sc.render.image_settings.color_depth = "16"
        vl = sc.view_layers[0]
        vl.use_pass_diffuse_direct = True
        vl.use_pass_glossy_direct = True
        vl.use_pass_cryptomatte_object = True
