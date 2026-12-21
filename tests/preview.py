# SPDX-License-Identifier: GPL-3.0-or-later
"""Render the actual polygon edges, including the unsplit output quads."""
from pathlib import Path
import bpy
from mathutils import Vector

scene = bpy.context.scene
organic = "organico" in bpy.data.filepath
scene.render.engine = 'CYCLES'
scene.cycles.samples = 36 if organic else 64
scene.cycles.max_bounces = 2
scene.cycles.use_denoising = False
scene.render.resolution_x = 1600
scene.render.resolution_y = 1150 if organic else 760
scene.render.resolution_percentage = 100
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.075, 0.12, 1)


def mat(name, rgb):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*rgb, 1)
    if material.node_tree is None:
        material.use_nodes = True
    for node in material.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            node.inputs["Base Color"].default_value = (*rgb, 1)
            node.inputs["Roughness"].default_value = 0.8
    return material


ink = mat('Edges', (0.004, 0.018, 0.025))
for obj in list(scene.objects):
    if obj.type != "MESH" or obj.hide_get() or obj.hide_render:
        continue
    result = obj.location.x > 0
    if organic:
        obj.rotation_euler.x = -1.57079633
        obj.location.x *= 1.15
        obj.location.y = 0
        obj.location.z = 0
    obj.data.materials.append(mat(obj.name, obj.color[:3] if organic else (0.06, 0.72, 0.58) if result else (0.66, 0.75, 0.81)))
    mesh = obj.data.copy()
    mesh.clear_geometry()
    mesh.from_pydata([v.co for v in obj.data.vertices], [e.vertices[:] for e in obj.data.edges], [])
    mesh.update()
    wire = bpy.data.objects.new("Wire", mesh)
    scene.collection.objects.link(wire)
    wire.location = obj.location
    wire.rotation_euler = obj.rotation_euler
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = wire
    wire.select_set(True)
    bpy.ops.object.convert(target='CURVE')
    wire.data.bevel_depth = 0.009 if result else 0.004
    if organic:
        wire.data.bevel_depth = 0.002 if obj.location.x < 0 else 0.005
    wire.data.bevel_resolution = 0
    wire.data.materials.clear()
    wire.data.materials.append(ink)

bpy.ops.object.camera_add(location=(0, 0 if organic else -0.5, 18))
scene.camera = bpy.context.object
scene.camera.data.type = 'ORTHO'
scene.camera.data.ortho_scale = 6.7 if organic else 15.6
for loc, power in [((-3, 5, 9), 1700), ((4, -4, 6), 680)]:
    bpy.ops.object.light_add(type='AREA', location=loc)
    light = bpy.context.object
    light.rotation_euler = (-Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    light.data.energy = power
    light.data.size = 6

scene.render.filepath = str(Path(__file__).resolve().parents[1] / ("organic.png" if organic else "preview.png"))
bpy.ops.render.render(write_still=True)
