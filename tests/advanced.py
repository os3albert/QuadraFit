# SPDX-License-Identifier: GPL-3.0-or-later
"""Integration tests for painting, flow guides, interpolation and cancellation."""
import json
from pathlib import Path
import sys
import bpy
import bmesh
import numpy as np

ctx = bpy.context
if not hasattr(ctx.scene, "quadrafit"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit
    quadrafit.register()
else:
    import bl_ext.user_default.quadrafit as quadrafit

cfg = ctx.scene.quadrafit
bpy.ops.mesh.primitive_grid_add(x_subdivisions=48, y_subdivisions=48)
src = ctx.object
bpy.ops.object.qf_preset(mode='RIG')
assert cfg.weights and cfg.steps == 6 and cfg.attempts == 5
cfg.attempts = 1
cfg.target = 900
cfg.hide = False
cfg.uv = True
cfg.steps = 8
cfg.gain = 3
cfg.curvature = 0
for name in ('QF_Density', 'QF_Flex'):
    bpy.ops.object.qf_paint(kind=name)
    assert ctx.mode == 'PAINT_WEIGHT'
    bpy.ops.object.mode_set(mode='OBJECT')
    assert src.vertex_groups.active.name == name
arm = src.vertex_groups.new(name="Forearm")
for v in src.data.vertices:
    x, y, _ = v.co
    arm.add([v.index], (x+1)*0.5, 'REPLACE')
    if x*x+y*y < 0.32**2:
        src.vertex_groups["QF_Density"].add([v.index], 1, 'REPLACE')
    if abs(y) < 0.1:
        src.vertex_groups["QF_Flex"].add([v.index], 0.5, 'REPLACE')

bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_mode(type='EDGE')
bpy.ops.mesh.select_all(action='DESELECT')
bm = bmesh.from_edit_mesh(src.data)
for e in bm.edges:
    if all(abs(v.co.y-0.25) < 1e-4 for v in e.verts):
        e.select_set(True)
assert bpy.ops.mesh.qf_guide() == {'FINISHED'}
bpy.ops.object.mode_set(mode='OBJECT')
assert sum(x.value for x in src.data.attributes['qf_flow'].data) == 48
job = quadrafit.Job(ctx)
job.start()
job.close()
assert not job.folder.exists() and job.process.poll() is not None

def run():
    ctx.view_layer.objects.active = src
    src.select_set(True)
    assert bpy.ops.object.quadrafit() == {'FINISHED'}
    obj = ctx.object
    info = json.loads(obj["quadrafit_stats"])
    print(info["history"], flush=True)
    return obj, info

cfg.paint = cfg.guides = False
base, info = run()
assert not info["controls"]
cfg.paint = cfg.guides = True
out, info = run()
assert info["controls"] and "guide_error" in info["best"]
assert info["best"]["relaxed"]
assert info["best"]["area_error"] < info["history"][0]["area_error"]
assert info["best"]["guide_error"] < info["history"][0]["guide_error"]

def central(obj):
    return sum(v.co.xy.length < 0.32 for v in obj.data.vertices)

print("Vertices in painted region", central(base), central(out))
assert central(out) > central(base)
assert len(out.vertex_groups) == 1
assert all(abs(out.vertex_groups["Forearm"].weight(v.index) - (v.co.x+1)/2) < 0.0001
           for v in out.data.vertices if v.co.x > -0.999)
assert out.data.uv_layers.active.name == src.data.uv_layers.active.name
for loop in out.data.loops:
    uv = out.data.uv_layers.active.uv[loop.index].vector
    p = out.data.vertices[loop.vertex_index].co
    assert max(abs(uv[i] - (p[i]+1)/2) for i in range(2)) < 0.0001
assert bpy.ops.object.qf_inspect() == {'FINISHED'}
assert ctx.mode == 'EDIT_MESH'
bpy.ops.object.mode_set(mode='OBJECT')
print("Advanced tests passed")

# Distinct islands are allowed to have different UVs at a coincident seam.
cfg.guides = cfg.paint = cfg.weights = False
cfg.target = 900
uv = src.data.uv_layers.active.uv
for face in src.data.polygons:
    if face.center.x >= 0:
        for i in face.loop_indices:
            uv[i].vector.x += 2
split, _ = run()
layer = split.data.uv_layers.active.uv
crossed = sum(np.ptp([layer[i].vector.x for i in face.loop_indices]) > 1 for face in split.data.polygons)
print("Faces crossing UV islands", crossed)
assert crossed == 0

bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4)
bpy.ops.object.qf_preset(mode='ART')
cfg.attempts = 1
cfg.target = 400
assert bpy.ops.object.quadrafit() == {'FINISHED'}
report = json.loads(ctx.object["quadrafit_stats"])
assert report["controls"] and "area_error" in report["best"]
print("UV seam and curvature tests passed")

bpy.ops.object.select_all(action='DESELECT')
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, location=(-2,0,0))
first = ctx.object
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, location=(2,0,0))
first.select_set(True)
cfg.batch = True
cfg.method = 'LOFT'
cfg.attempts = 1
cfg.hide = True
cfg.target = 300
assert bpy.ops.object.quadrafit() == {'FINISHED'}
assert len(ctx.selected_objects) == 2 and first.hide_get()
assert {obj.location.x for obj in ctx.selected_objects} == {-2,2}
assert all(json.loads(obj["quadrafit_stats"])["best"]["method"] == "Sezioni"
           for obj in ctx.selected_objects)
print("Multi-object test passed")
