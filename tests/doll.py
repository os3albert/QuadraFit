# SPDX-License-Identifier: GPL-3.0-or-later
"""Procedural A-pose fixture for background and interactive rig tests."""
import bmesh
import bpy
from mathutils import Matrix


def create_doll():
    ctx = bpy.context
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bm = bmesh.new()


    def part(center,scale,angle=0):
        transform = Matrix.Translation(center) @ Matrix.Rotation(angle,4,"Y") @ Matrix.Diagonal((*scale,1))
        bmesh.ops.create_icosphere(bm,subdivisions=4,radius=1,matrix=transform)


    part((0,.02,-.04),(.44,.38,.53))
    part((0,.04,.68),(.26,.26,.32))
    part((0,.04,.36),(.24,.23,.22))
    for s in (-1,1):
        part((s*.208,.03,-.615),(.176,.20,.385))
        part((s*.21,-.02,-.91),(.167,.22,.09))
        part((s*.526,.06,.114),(.40,.16,.145),s*.72)
        part((s*.77,.04,-.126),(.275,.124,.105),s*.93)
        part((s*.854,0,-.256),(.14,.11,.061),s*1.03)
    mesh = bpy.data.meshes.new("Doll")
    bm.to_mesh(mesh)
    bm.free()
    src = bpy.data.objects.new("Doll",mesh)
    ctx.collection.objects.link(src)
    ctx.view_layer.objects.active = src
    src.select_set(True)
    mesh.remesh_voxel_size = .015
    assert bpy.ops.object.voxel_remesh() == {'FINISHED'}
    return src
