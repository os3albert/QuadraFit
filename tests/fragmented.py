# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the candidate failure and exercise a GLB with split UV charts."""
import json
from pathlib import Path
import sys
import tempfile

import bpy
import bmesh

ctx = bpy.context
if hasattr(ctx.scene, "quadrafit"):
    from bl_ext.user_default.quadrafit import repair
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit
    quadrafit.register()
    from quadrafit import repair

bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
for i in range(18914):
    bm.verts.new((i, 0, 0))
edges, verts = repair.problems(bm)
assert not edges and len(verts) == 18914
report = repair.candidate(bm, True)
assert report["loose"] == 18914 and len(bm.verts) == 8
repair.check(bm)
bm.free()
print("Candidate cleanup passed")

cfg = ctx.scene.quadrafit
for profile, target, sharp in [('OPTIMAL',6000,False),('SOLID',4000,True),('CHARACTER',16000,False)]:
    assert bpy.ops.object.qf_preset(mode=profile) == {'FINISHED'}
    assert cfg.target == target and cfg.sharp == sharp
    assert cfg.repair and cfg.strict and cfg.method == 'AUTO'
assert cfg.weights and cfg.uv and cfg.curvature > 0
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4)
src = ctx.object
# Supply a separate vertex at every face corner, as on UV chart boundaries.
data = src.data
bm = bmesh.new()
bm.from_mesh(data)
bmesh.ops.split_edges(bm, edges=list(bm.edges))
bm.to_mesh(data)
bm.free()
assert len(data.vertices) == 3*len(data.polygons)
with tempfile.TemporaryDirectory() as folder:
    path = str(Path(folder)/"fragments.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True)
    bpy.ops.object.delete()
    bpy.ops.import_scene.gltf(filepath=path, merge_vertices=False)
src = ctx.object
count = len(src.data.vertices)
cfg.target = 900
cfg.attempts = 1
cfg.resolution = 96
assert bpy.ops.object.quadrafit() == {'FINISHED'}
report = json.loads(ctx.object["quadrafit_stats"])
print("PROXY",report['proxy'],report["best"],flush=True)
assert report["proxy"]["input"][0] >= 64
assert report["proxy"]["output"] == [1,2,0]
assert len(src.data.vertices) == count
assert all(len(p.vertices) == 4 for p in ctx.object.data.polygons)
assert any(x["method"] == "Flusso organico" and "cost" in x for x in report["history"])
assert not report["best"]["changed"]
print("GLB and preset tests passed")

# Explicit FLOW on an asymmetric, connected surface must be independent of
# QuadriFlow. The hole through the torus must stay open.
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.mesh.primitive_torus_add(major_segments=64, minor_segments=24)
src = ctx.object
for v in src.data.vertices:
    if v.co.x < 0:
        v.co.x *= 1.4
src.data.update()
cfg.method = 'FLOW'
cfg.target = 3400
assert bpy.ops.object.quadrafit() == {'FINISHED'}
report = json.loads(ctx.object["quadrafit_stats"])
assert report["proxy"] is None
assert all(x["method"] == "Flusso organico" for x in report["history"])
assert report["best"]["output"] == [1,0,0]
assert report["best"]["folds"] == 0
assert report["best"]["intersections"] == 0
assert all(len(p.vertices) == 4 for p in ctx.object.data.polygons)
assert min(v.co.x for v in ctx.object.data.vertices) < -1.6
print("Independent organic flow tests passed")

# Surfaces crossing a separate component are reported but not smoothed away.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "quadrafit"))
import flow
from mathutils import Matrix
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1)
bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((0.3,0.2,0.4)))
original = [v.co.copy() for v in bm.verts]
folds, pairs, before = flow.refine_local(bm, False)
assert not folds and pairs == before and pairs > 0
assert all(v.co == p for v,p in zip(bm.verts, original))
bm.free()
print("Intersection tests passed")
