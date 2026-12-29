"""
Tiered Retopology, UV Normalization & Skin Weight Transfer Bridge (v3.1).
Priority Ladder (Deep Decision E):
  1. Upstream Native Quad Smart Mesh + Smart UV (pass-through audit)
  2. Headless 3ds Max 2025 Retopology Tools (ReForm) via 3dsmaxbatch.exe
  3. Blender 5.3 Quadriflow + SLIM UV + 2-Pass Zero-Area Self-Heal
  4. Humanoid Garment/Hair/Boot Weight Transfer via Blender DataTransfer (Nearest-Face-Interpolated).
"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional


def run_max2025_reform_retopo(
    max_batch_exe: str,
    input_mesh: str | Path,
    output_fbx: str | Path,
    target_faces: int = 8000,
    preserve_hard_edges: bool = True,
    timeout_s: int = 240,
) -> Dict[str, Any]:
    """
    Invoke 3ds Max 2025 headless ReForm quad retopology via 3dsmaxbatch.exe + pymxs.
    Ideal for hard-surface accessories, chunky boots, and Image-to-3D direct masters.
    """
    exe = Path(max_batch_exe)
    if not exe.is_file():
        return {"ok": False, "reason": f"3dsmaxbatch.exe not found at {exe}"}

    in_p = str(Path(input_mesh).resolve()).replace("\\", "/")
    out_p = str(Path(output_fbx).resolve()).replace("\\", "/")
    Path(output_fbx).parent.mkdir(parents=True, exist_ok=True)

    pymxs_code = f"""
import pymxs
rt = pymxs.runtime
rt.resetMaxFile(rt.name('noPrompt'))
rt.importFile(r"{in_p}", rt.name('noPrompt'))
meshes = [n for n in rt.objects if rt.superClassOf(n) == rt.GeometryClass]
for obj in meshes:
    mod = rt.RetopologyComponent()
    mod.reformQuadCount = {int(target_faces)}
    mod.engineType = 0  # 0 = Autodesk ReForm
    mod.useHardEdges = {str(bool(preserve_hard_edges))}
    mod.useAutoEdge = True
    rt.addModifier(obj, mod)
    mod.ComputeRetopology()
    rt.convertToPoly(obj)
rt.exportFile(r"{out_p}", rt.name('noPrompt'), selectedOnly=False)
print("MAX_REFORM_OK:" + str(len(meshes)))
"""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(pymxs_code)
        script_path = Path(tf.name)
    try:
        proc = subprocess.run(
            [str(exe), str(script_path), "-v", "5"],
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        ok = proc.returncode == 0 and Path(output_fbx).is_file()
        return {
            "ok": ok,
            "returncode": proc.returncode,
            "output_fbx": str(Path(output_fbx).resolve()) if ok else "",
            "tail": (proc.stdout + "\n" + proc.stderr)[-400:],
        }
    finally:
        script_path.unlink(missing_ok=True)


def blender_transfer_weights_to_garments(
    source_body_obj,
    arm_obj,
    target_objs: List[Any],
    smooth_iterations: int = 2,
    attach_armature_modifier: bool = False,
) -> Dict[str, Any]:
    """
    Inside Blender 5.3: transfer clean humanoid skeleton vertex weights from source_body_obj
    onto garments/socks/boots/hair via DataTransfer (POLYINTERP_NEAREST).
    CRITICAL: attach_armature_modifier defaults to False when garments were built on a live-posed
    armature (prevents double-rotation collapse until pose is baked as rest pose!).
    """
    import bpy

    transferred = []
    for obj in target_objs:
        if obj is None or obj.type != "MESH":
            continue
        if obj.data.uv_layers:
            obj.data.uv_layers[0].name = "UVMap"
        for vg in source_body_obj.vertex_groups:
            if vg.name not in obj.vertex_groups:
                obj.vertex_groups.new(name=vg.name)
        dt = obj.modifiers.new("_ForgeWT", "DATA_TRANSFER")
        dt.object = source_body_obj
        dt.use_vert_data = True
        dt.data_types_verts = {"VGROUP_WEIGHTS"}
        dt.vert_mapping = "POLYINTERP_NEAREST"
        bpy.context.view_layer.objects.active = obj
        try:
            bpy.ops.object.modifier_apply(modifier=dt.name)
        except Exception:
            obj.modifiers.remove(dt)
            continue
        if attach_armature_modifier and arm_obj is not None:
            has_arm = any(m.type == "ARMATURE" for m in obj.modifiers)
            if not has_arm:
                am = obj.modifiers.new("Armature", "ARMATURE")
                am.object = arm_obj
        transferred.append(obj.name)
    return {"transferred_count": len(transferred), "objects": transferred, "attached_armature": attach_armature_modifier}


def blender_self_heal_uvs(objs: List[Any]) -> Dict[str, Any]:
    """Inside Blender 5.3: normalize UV layer name to 'UVMap' and heal any zero-area UV faces."""
    import bmesh

    healed_faces = 0
    for obj in objs:
        if obj is None or obj.type != "MESH":
            continue
        me = obj.data
        if not me.uv_layers:
            me.uv_layers.new(name="UVMap")
        else:
            me.uv_layers[0].name = "UVMap"
        bm = bmesh.new()
        bm.from_mesh(me)
        uv_lay = bm.loops.layers.uv.active
        for f in bm.faces:
            loops = f.loops
            if len(loops) < 3:
                continue
            u0, u1, u2 = loops[0][uv_lay].uv, loops[1][uv_lay].uv, loops[2][uv_lay].uv
            area2 = abs((u1.x - u0.x) * (u2.y - u0.y) - (u1.y - u0.y) * (u2.x - u0.x)) * 0.5
            if area2 < 1e-9:
                # Local planar projection fallback so zero-area UV % hits strictly 0.0%
                n = f.normal
                t1 = n.orthogonal().normalized()
                t2 = n.cross(t1).normalized()
                for lp in loops:
                    p = lp.vert.co
                    lp[uv_lay].uv = (0.5 + p.dot(t1) * 0.5, 0.5 + p.dot(t2) * 0.5)
                healed_faces += 1
        bm.to_mesh(me)
        bm.free()
    return {"healed_zero_area_faces": healed_faces}
