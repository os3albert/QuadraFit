# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for repair, intentional borders and asymmetric density."""
import json
from pathlib import Path
import sys
import bmesh
import bpy

ctx = bpy.context
if not hasattr(ctx.scene, "quadrafit"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit
    quadrafit.register()
cfg = ctx.scene.quadrafit
cfg.attempts = 1
cfg.target = 150
assert cfg.repair and cfg.strict and cfg.mirror == 'NONE'


def create(points, faces):
    mesh = bpy.data.meshes.new("Input")
    mesh.from_pydata(points, [], faces)
    obj = bpy.data.objects.new("Mesh_0", mesh)
    ctx.collection.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    ctx.view_layer.update()
    return obj


def solve(src):
    src.hide_set(False)
    ctx.view_layer.objects.active = src
    src.select_set(True)
    coords = [tuple(v.co) for v in src.data.vertices]
    faces = [tuple(f.vertices) for f in src.data.polygons]
    assert bpy.ops.object.quadrafit() == {'FINISHED'}
    obj = ctx.object
    assert obj != src and src.hide_get() and obj.hide_render
    assert coords == [tuple(v.co) for v in src.data.vertices]
    assert faces == [tuple(f.vertices) for f in src.data.polygons]
    report = json.loads(obj["quadrafit_stats"])
    assert not report["best"]["changed"]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    assert bm.faces and all(len(f.verts) == 4 for f in bm.faces)
    assert all(v.is_manifold for v in bm.verts)
    assert all(e.is_contiguous or e.is_boundary for e in bm.edges)
    bm.free()
    print("REPORT", report["repair"], report["best"]["output"], report["best"]["method"], flush=True)
    return obj, report


vertices = [(0,0,0),(1,0,0),(0,1,0),(0,-1,0),(0,0,1)]
obj = create(vertices, [(0,1,2),(1,0,3),(0,1,4)])
assert bpy.ops.object.qf_defects() == {'FINISHED'}
assert {v.index for v in bmesh.from_edit_mesh(obj.data).verts if v.select} == {0, 1}
bpy.ops.object.mode_set(mode='OBJECT')
out, report = solve(obj)
assert report["repair"]["split_edges"] == 1
assert report["best"]["output"] == [3,3,3]

obj = create(vertices, [(0,1,2),(0,3,4)])
out, report = solve(obj)
assert report["repair"]["split_vertices"] == 1
assert report["best"]["output"] == [2,2,2]

obj = create(vertices + [(2,0,0),(9,9,9)], [(0,1,2),(2,1,0),(0,1,5)])
out, report = solve(obj)
assert report["repair"]["removed_faces"] == 2
assert report["best"]["output"] == [1,1,1]

# Two closed shells may touch at either an edge or a vertex. Neither should open.
for offset in [(2, 2, 0), (2, 2, 2)]:
    obj = create([], [])
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2)
    second = bmesh.ops.create_cube(bm, size=2)
    bmesh.ops.translate(bm, vec=offset, verts=second["verts"])
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
    bm.to_mesh(obj.data)
    bm.free()
    cfg.target = 300
    out, report = solve(obj)
    assert report["best"]["output"] == [2, 4, 0]
    assert report["repair"]["new_vertices"] > 0

bpy.ops.mesh.primitive_grid_add(x_subdivisions=48, y_subdivisions=48)
src = ctx.object
cfg.target = 900
cfg.steps = 8
cfg.gain = 3
cfg.bias_axis = 'x'
cfg.uv = True
src.data.use_mirror_x = True
assert bpy.ops.object.qf_defects() == {'FINISHED'}
assert not any(v.select for v in bmesh.from_edit_mesh(src.data).verts)
bpy.ops.object.mode_set(mode='OBJECT')

counts = []
for bias in (0, 1, -1):
    cfg.bias = bias
    out, report = solve(src)
    assert not any(report["repair"].values())
    assert report["controls"] == bool(bias)
    assert src.data.use_mirror_x and not out.data.use_mirror_x
    assert out.data.uv_layers.active
    counts.append(sum(v.co.x > 0.1 for v in out.data.vertices))
print("Vertices x > 0.1, neutral / positive / negative", counts, flush=True)
assert counts[1] > counts[0] > counts[2]

# Real asymmetry on one side of a closed volume, without a density bias.
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4)
src = ctx.object
for v in src.data.vertices:
    v.co.x += 0.6 * max(0, v.co.x)**2
src.data.update()
cfg.bias = 0
cfg.uv = False
cfg.target = 750
cfg.steps = 2
out, report = solve(src)
x = [v.co.x for v in out.data.vertices]
assert max(x) > 1.5 and -1.05 < min(x) < -0.9
print("Asymmetric extrema", min(x), max(x))
print("Repair and asymmetry tests passed")
