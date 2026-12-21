# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a closed trefoil tube for visual inspection of the quad flow."""
from math import sin, cos, tau
from pathlib import Path
import sys
import bpy
from mathutils import Vector

ctx = bpy.context
if not hasattr(ctx.scene, "quadrafit"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit
    quadrafit.register()

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()


def path(t):
    return Vector((sin(t) + 2*sin(2*t), cos(t) - 2*cos(2*t), -sin(3*t)))


points = []
faces = []
rings, sides = 320, 48
for i in range(rings):
    t = i*tau/rings
    tangent = (path(t+0.001) - path(t-0.001)).normalized()
    x = tangent.cross(Vector((0, 0, 1))).normalized()
    y = tangent.cross(x)
    for j in range(sides):
        a = tau*j/sides
        points.append(path(t) + (0.50 + 0.1*cos(3*t)) * (cos(a)*x + sin(a)*y))
        v = i*sides+j
        w = i*sides+(j+1)%sides
        u = (v+sides) % (rings*sides)
        z = (w+sides) % (rings*sides)
        faces.extend(((v,w,z), (v,z,u)))
mesh = bpy.data.meshes.new("Trefoil")
mesh.from_pydata(points, [], faces)
mesh.update()
src = bpy.data.objects.new("01  Originale", mesh)
ctx.collection.objects.link(src)
ctx.view_layer.objects.active = src
src.select_set(True)
src.location.x = -3.4
cfg = ctx.scene.quadrafit
cfg.target = 1600
cfg.hide = False
cfg.attempts = 3
assert bpy.ops.object.quadrafit() == {'FINISHED'}
out = ctx.object
out.location.x = 3.4
out.hide_render = False
out.name = "02  QuadraFit"
print(out["quadrafit_stats"])
for obj, color in [(src,(0.57,0.65,0.72,1)),(out,(0.12,0.72,0.61,1))]:
    obj.color = color
    obj.show_wire = True
    obj.show_all_edges = True
    obj.name += f"  ·  {len(obj.data.polygons)}"
for area in ctx.screen.areas:
    if area.type == 'VIEW_3D':
        space = area.spaces.active
        space.shading.color_type = 'OBJECT'
        space.overlay.show_floor = False
        space.overlay.show_axis_x = False
        space.overlay.show_axis_y = False
        space.overlay.show_cursor = False
        space.overlay.show_outline_selected = False
        space.region_3d.view_rotation = (1,0,0,0)
        space.region_3d.view_perspective = 'ORTHO'
        space.region_3d.view_distance = 9.5
        space.region_3d.view_location = (0,-0.5,0)
ctx.view_layer.update()
assert out.location.x > 0 and src.location.x < 0
file = Path(__file__).resolve().parents[1] / "dist" / "QuadraFit-demo.blend"
file.parent.mkdir(exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(file), compress=True)
