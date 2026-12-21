# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a deform rig, and exercise an isolated copy with real Blender modifiers."""
import json
from math import radians

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def activate(ctx, obj):
    for other in ctx.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj


def bind(ctx, obj, folder, report):
    with np.load(folder/"skin.npz") as data:
        weights, mask = data["weights"], data["mask"]
    if len(weights) != len(obj.data.vertices) or not np.allclose(weights.sum(axis=1),1):
        raise ValueError("Pesi incompleti")
    attr = obj.data.attributes.new("qf_rings", "INT", "POINT")
    attr.data.foreach_set("value",mask)
    arm = bpy.data.armatures.new("QuadraFit FK")
    rig = bpy.data.objects.new(obj.name+"_FK",arm)
    ctx.collection.objects.link(rig)
    rig.matrix_world = obj.matrix_world.copy()
    arm.display_type = 'STICK'
    rig.show_in_front = True
    try:
        activate(ctx,rig)
        bpy.ops.object.mode_set(mode='EDIT')
        for name,parent,a,b in report["bones"]:
            bone = arm.edit_bones.new(name)
            bone.head, bone.tail = a,b
            if parent:
                bone.parent = arm.edit_bones[parent]
                bone.use_connect = (bone.parent.tail - bone.head).length < 1e-6
            # Local X flexion takes the forearm forward and the shin backward.
            direction = ((0,1,0) if name.startswith("shin") else
                         (0,0,1) if name.startswith("upper_arm") else (0,-1,0))
            bone.align_roll(Vector(direction))
        bpy.ops.object.mode_set(mode='OBJECT')
        activate(ctx,obj)
        for i,(name,_,_,_) in enumerate(report["bones"]):
            if name not in arm.bones:
                raise ValueError("Osso degenere · "+name)
            group = obj.vertex_groups.new(name=name)
            for vertex in np.flatnonzero(weights[:,i]):
                group.add([int(vertex)],float(weights[vertex,i]),'REPLACE')
        mod = obj.modifiers.new("QuadraFit FK",'ARMATURE')
        mod.object = rig
        mod.use_deform_preserve_volume = True
        obj.parent = rig
        obj.matrix_parent_inverse = rig.matrix_world.inverted()
        obj["qf_rig"] = rig
        ctx.view_layer.update()
        corrective_keys(ctx,obj,rig)
        obj["qf_pose_report"] = json.dumps(pose_test(ctx,obj))
    except Exception:
        if ctx.mode == 'EDIT_ARMATURE':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.data.objects.remove(rig, do_unlink=True)
        bpy.data.armatures.remove(arm)
        raise


def coordinates(ctx, obj):
    ctx.view_layer.update()
    mesh = obj.evaluated_get(ctx.evaluated_depsgraph_get()).data
    coords = np.empty(3*len(mesh.vertices),dtype=np.float32)
    mesh.vertices.foreach_get("co",coords)
    if len(coords) != len(obj.data.vertices)*3 or not np.all(np.isfinite(coords)):
        raise ValueError("Disattiva i modificatori che cambiano la geometria del test")
    return coords.reshape(-1,3)


def quality(coords, faces, edges, lengths):
    tree = BVHTree.FromPolygons(coords.tolist(),faces.tolist())
    pairs = sum(a<b and not set(faces[a]).intersection(faces[b]) for a,b in tree.overlap(tree))
    stretch = np.linalg.norm(coords[edges[:,1]]-coords[edges[:,0]],axis=1)/lengths
    corners = coords[faces]
    sides = corners - np.roll(corners,1,axis=1)
    turns = np.cross(sides,np.roll(sides,-1,axis=1))
    normal = turns.sum(axis=1)
    concave = int(((turns*normal[:,None]).sum(axis=2)<=0).any(axis=1).sum())
    return dict(hits=int(pairs),concave=concave,minimum=float(stretch.min()),
                maximum=float(stretch.max()),extreme=int(np.sum((stretch<.5)|(stretch>1.5))))


TESTS = [("Riposo",{}),("Gomiti",{"forearm":65}),("Ginocchia",{"shin":55}),
         ("Spalle",{"upper_arm":40}),("Anche",{"thigh":25,"shin":35}),
         ("Busto",{"spine":12,"chest":8,"head":-12}),
         ("Saluto",{"upper_arm.L":32,"forearm.L":52,"head":-5}),
         ("Passo",{"thigh.R":20,"shin.R":27,"forearm.L":24,"upper_arm.L":12})]



def strain_step(xyz, a, b, lengths):
    """Project extreme edge lengths onto a band, then diffuse the displacement."""
    target = xyz.copy()
    for _ in range(24):
        d = target[b]-target[a]
        ratio = np.linalg.norm(d,axis=1)/lengths
        bad = (ratio < .60) | (ratio > 1.35)
        if not bad.any():
            break
        ids = np.r_[a[bad],b[bad]]
        change = d[bad]*(1-ratio[bad].clip(.60,1.35)/ratio[bad].clip(1e-8))[:,None]
        delta = np.zeros_like(target)
        np.add.at(delta,ids,np.vstack((change,-change)))
        target += .43*delta/np.bincount(ids,minlength=len(xyz)).clip(1)[:,None]
    return target-xyz


def corrective_keys(ctx, obj, rig):
    """Fit pose-space residuals on the generated rig only, before any user animation."""
    base = coordinates(ctx,obj)
    a,b = np.array([e.vertices[:] for e in obj.data.edges]).T
    lengths = np.linalg.norm(base[b]-base[a],axis=1)
    if lengths.min() <= 0:
        raise ValueError("Griglia degenere")
    weights = np.zeros((len(base),len(obj.vertex_groups)))
    for v in obj.data.vertices:
        for g in v.groups:
            weights[v.index,g.group] = g.weight
    obj.shape_key_add(name="Basis",from_mix=False)
    for controls in ({"forearm":65}, {"shin":55}, {"upper_arm":40},
                     {"forearm":60, "upper_arm":38}):
        for group, angle in controls.items():
            for side in (".L",".R"):
                bone = rig.pose.bones[group+side]
                bone.rotation_mode = 'XYZ'
                bone.rotation_euler.x = radians(angle)
        coords = coordinates(ctx,obj)
        matrices = []
        for g in obj.vertex_groups:
            bone = rig.pose.bones[g.name]
            matrices.append(np.array((bone.matrix @ bone.bone.matrix_local.inverted()).to_3x3()))
        # Inverse blended rotation approximates the dual-quaternion Jacobian.
        jac = np.einsum("ij,jkl->ikl",weights,np.array(matrices))
        label = "+".join(controls)
        keys = [obj.shape_key_add(name="QF · "+label+suffix,from_mix=False) for suffix in (".L",".R")]
        center = (base[:,0].max()+base[:,0].min())/2
        residual = np.zeros_like(base)
        for key in keys:
            key.value = 1.
        for _ in range(30 if "shin" in controls else 12):
            delta = strain_step(coords,a,b,lengths)
            if np.max(np.abs(delta)) < 1e-4*lengths.mean():
                break
            residual += .85*np.einsum("ijk,ij->ik",jac,delta)
            for key,side in zip(keys,(1,-1)):
                points = base+residual*((base[:,0,None]-center)*side >= 0)
                key.data.foreach_set("co",points.ravel())
            obj.data.update()
            coords = coordinates(ctx,obj)
        for key,side in zip(keys,(".L",".R")):
            key.value = 0
            driver = key.driver_add("value").driver
            terms = []
            for group, angle in controls.items():
                bone = rig.pose.bones[group+side]
                bone.rotation_euler.x = 0
                variable = driver.variables.new()
                variable.name = group
                variable.type = 'TRANSFORMS'
                target = variable.targets[0]
                target.id = rig
                target.bone_target = bone.name
                target.transform_type = 'ROT_X'
                target.transform_space = 'LOCAL_SPACE'
                target.rotation_mode = 'XYZ'
                terms.append(f"min(1,max(0,{group}/{radians(angle):.8f}))")
            driver.expression = terms[0] if len(terms) == 1 else "min(" + ",".join(terms) + ")"
        ctx.view_layer.update()
    obj.active_shape_key_index = 0


def pose_test(ctx,obj):
    """Use private copies so active actions, frame, constraints and pose are untouched."""
    original = obj["qf_rig"]
    if not original or not any(m.type == 'ARMATURE' and m.object == original for m in obj.modifiers):
        raise ValueError("Modificatore del rig mancante")
    if not obj.data.polygons or any(len(f.vertices)!=4 for f in obj.data.polygons):
        raise ValueError("Il test richiede la mesh quad del bipede")
    faces = np.array([f.vertices[:] for f in obj.data.polygons])
    edges = np.array([e.vertices[:] for e in obj.data.edges])
    rig = original.copy()
    test = obj.copy()
    mesh = obj.data.copy()
    test.data = mesh
    try:
        if mesh.shape_keys and mesh.shape_keys.animation_data:
            for fc in mesh.shape_keys.animation_data.drivers:
                for var in fc.driver.variables:
                    for target in var.targets:
                        if target.id == original:
                            target.id = rig
        for copy in (rig,test):
            copy.animation_data_clear()
            ctx.collection.objects.link(copy)
            copy.hide_set(False)
            copy.hide_viewport = False
        test.parent = rig
        for mod in test.modifiers:
            if mod.type == 'ARMATURE' and mod.object == original:
                mod.object = rig
                mod.show_viewport = True
            elif mod.type != 'CORRECTIVE_SMOOTH':
                mod.show_viewport = False
        results = []
        for name, angles in TESTS:
            for bone in rig.pose.bones:
                bone.rotation_mode = 'XYZ'
                bone.location = (0,0,0)
                bone.scale = (1,1,1)
                bone.rotation_euler = (radians(angles.get(bone.name, angles.get(bone.name.split('.')[0],0))),0,0)
            coords = coordinates(ctx,test)
            if not angles:
                lengths = np.linalg.norm(coords[edges[:,1]]-coords[edges[:,0]],axis=1)
                if np.any(lengths<=0):
                    raise ValueError("Spigoli nulli a riposo")
            results.append(dict(name=name,**quality(coords,faces,edges,lengths)))
        return results
    finally:
        bpy.data.objects.remove(test,do_unlink=True)
        bpy.data.meshes.remove(mesh)
        bpy.data.objects.remove(rig,do_unlink=True)


class OBJECT_OT_qf_pose_check(bpy.types.Operator):
    bl_idname = "object.qf_pose_check"
    bl_label = "Verifica deformazioni"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls,context):
        obj = context.object
        return bool(obj and obj.type == 'MESH' and obj.get("qf_rig") and context.mode == 'OBJECT')

    def execute(self, context):
        obj = context.object
        try:
            results = pose_test(context,obj)
        except (RuntimeError,ValueError,KeyError) as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        obj["qf_pose_report"] = json.dumps(results)
        issues = sum(bool(r["hits"] or r["concave"] or r["extreme"]) for r in results)
        self.report({'WARNING'} if issues else {'INFO'}, f"Pose da verificare · {issues} su {len(results)}")
        return {'FINISHED'}


class OBJECT_OT_qf_pose(bpy.types.Operator):
    bl_idname = "object.qf_pose"
    bl_label = "Entra in Pose Mode"

    @classmethod
    def poll(cls,context):
        return OBJECT_OT_qf_pose_check.poll(context)

    def execute(self,context):
        rig = context.object.get("qf_rig")
        if not rig or rig.name not in context.view_layer.objects or rig.hide_viewport:
            return {'CANCELLED'}
        rig.hide_set(False)
        activate(context,rig)
        bpy.ops.object.mode_set(mode='POSE')
        return {'FINISHED'}


class OBJECT_OT_qf_rings(bpy.types.Operator):
    bl_idname = "object.qf_rings"
    bl_label = "Seleziona anelli anatomici"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls,context):
        obj = context.object
        return obj and obj.type == 'MESH' and context.mode == 'OBJECT' and "qf_rings" in obj.data.attributes

    def execute(self, context):
        obj = context.object
        activate(context,obj)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.verts.layers.int.get("qf_rings")
        for v in bm.verts:
            if v[layer] and not v.hide:
                v.select_set(True)
        bmesh.update_edit_mesh(obj.data,loop_triangles=False,destructive=False)
        return {'FINISHED'}


classes = (OBJECT_OT_qf_pose_check, OBJECT_OT_qf_pose, OBJECT_OT_qf_rings)
