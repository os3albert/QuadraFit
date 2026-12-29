# SPDX-License-Identifier: GPL-3.0-or-later
"""Density barrier, manual seam, UV split, handoff and mirror regressions."""

from pathlib import Path
import json
import sys
import bpy
import bmesh
import numpy as np

ctx = bpy.context
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(ctx.scene, "quadrazone"):
    import bl_ext.user_default.quadrazone as z
else:
    import quadrazone as z

    z.register()
if hasattr(ctx.scene, "quadrafit"):
    import bl_ext.user_default.quadrafit as q
else:
    import quadrafit as q

    q.register()
zone = ctx.scene.quadrazone
cfg = ctx.scene.quadrafit
bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=22)
src = ctx.object
mesh = src.data
for v in mesh.vertices:
    x = v.co.x
    v.co.x = 0.1 * x if abs(x) < 0.31 else x - np.sign(x) * 0.27
mesh.update()
centers = z.array(mesh.polygons, "center", np.float32, 3)
g = z.geometry(src, zone)[0]
left = np.argmin(centers[:, 0])
right = np.argmax(centers[:, 0])
assert g.heat.max() > 0.95
sel = g.region(left)
assert sel[left] and not sel[right] and sel.sum() > 0.3 * g.n
assert g.region(left, 1, 180, 0, False).all()
for edge in mesh.edges:
    if all(abs(mesh.vertices[i].co.x) < 0.00001 for i in edge.vertices):
        edge.use_seam = True
g = z.geometry(src, zone)[0]
assert g.region(left, 1, 180, 0).sum() == g.n // 2
zone.seams = False
assert z.geometry(src, zone)[0].region(right, 1, 180, 0).all()
# Coincident boundaries are optional, geometric neighbors sharing only a point never connect.
xyz = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], float)
for weld, expect in [(False, 1), (True, 2)]:
    gr = z.Graph(xyz, np.arange(6), np.array([3, 3]), np.array([0, 1]), np.zeros(6, bool), weld)
    assert gr.region(0, 1, 180, 0, False).sum() == expect
    assert gr.region(0, 1, 180, 0, True).sum() == 1
# Exact selected face count, UV and restoration of the input object.
before = q.parts.points(mesh)
z.select(src, sel)
assert src.data.total_face_sel == sel.sum()
cfg.target = 300
cfg.source_density = 0.75
cfg.method = "BIPED"
assert bpy.ops.object.qz_extract(remesh=True) == {"FINISHED"}
out = ctx.object
piece = out["qf_source"]
assert len(piece.data.polygons) == sel.sum() and piece["qz_source"] == src
assert out.data.uv_layers.active and piece.data.uv_layers.active
assert all(len(p.vertices) == 4 for p in out.data.polygons)
assert np.array_equal(before, q.parts.points(mesh)) and cfg.method == "BIPED"
assert json.loads(out["quadrafit_stats"])["settings"]["rebuild"] == "OFF"
assert out.modifiers[-1].type == "SUBSURF" and out.modifiers[-1].levels == 1
assert bpy.ops.object.qz_back() == {"FINISHED"} and ctx.object == src and not src.hide_get()

cfg.method = "QUAD"
cfg.mirror = "x"
cfg.target = 600
cfg.steps = 5
cfg.attempts = 2
cfg.smooth_preview = "OFF"
for delta in (0, 3):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5)
    src = ctx.object
    for v in src.data.vertices:
        v.co.x += delta
    src.data.update()
    cfg.plane = "CENTER" if delta else "ORIGIN"
    assert bpy.ops.object.quadrafit() == {"FINISHED"}
    out = ctx.object
    assert not out.modifiers
    stats = json.loads(out["quadrafit_stats"])["best"]
    assert stats["method"] == "QuadriFlow" and stats["pairs"] and stats["seam"]
    bm = bmesh.new()
    bm.from_mesh(out.data)
    assert all(e.is_contiguous for e in bm.edges)
    bm.free()
    from mathutils.kdtree import KDTree

    tree = KDTree(len(out.data.vertices))
    for v in out.data.vertices:
        tree.insert(v.co, v.index)
    tree.balance()
    pairs = [tree.find((2 * delta - v.co.x, v.co.y, v.co.z)) for v in out.data.vertices]
    assert max(p[2] for p in pairs) < 1e-6
    faces = {tuple(sorted(f.vertices)) for f in out.data.polygons}
    assert all(tuple(sorted(pairs[v][1] for v in face)) in faces for face in faces)

cfg.mirror = "NONE"
cfg.gain = 4
cfg.steps = 8
cfg.attempts = 1
cfg.hide = False
bpy.ops.mesh.primitive_grid_add(x_subdivisions=120, y_subdivisions=40)
src = ctx.object
for v in src.data.vertices:
    t = (1 - v.co.x) * 0.5
    v.co.x = 1 - 1.6 * t * t - 0.4 * t
src.data.update()
scores = []
for d in (0, 1):
    cfg.source_density = d
    ctx.view_layer.objects.active = src
    src.select_set(True)
    assert bpy.ops.object.quadrafit() == {"FINISHED"}
    out = ctx.object
    stats = json.loads(out["quadrafit_stats"])["best"]
    assert ("area_error" in stats) == bool(d)
    scores.append(float(q.parts.points(out.data)[:, 0].mean()))
print("Mean X, density off/on", scores, flush=True)
assert scores[1] > scores[0] + 0.001
print("Zone and mirror tests passed")


# A small, tightly sampled panel behind a material boundary. Its entire
# surface falls above the global density cutoff, including the seed.
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=24)
panel=ctx.object
for label in ("Shirt","Pocket"):
    panel.data.materials.append(bpy.data.materials.new(label))
for vert in panel.data.vertices:
    for i in (0,1):
        x=vert.co[i]
        vert.co[i]=.04*x if abs(x)<.26 else x-np.sign(x)*.24
panel.data.update()
for face in panel.data.polygons:
    face.material_index=int(max(abs(x) for x in face.center[:2])<.011)
mask=np.array([face.material_index==1 for face in panel.data.polygons])
seed=np.flatnonzero(mask)[18]
graph=z.geometry(panel,zone)[0]
assert mask.sum()==36 and graph.heat[mask].min()>.68
for gap in (0,3):
    assert np.array_equal(graph.region(seed,.68,25,gap,True),mask)
    assert not graph.region(0,.68,25,gap,True)[mask].any()
print("Dense pocket passed",int(mask.sum()))
