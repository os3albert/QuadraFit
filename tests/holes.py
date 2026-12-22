# SPDX-License-Identifier: GPL-3.0-or-later
"""Selection islands, intentional openings, collision checks and the combined job."""

from pathlib import Path
import sys
import json
import bpy
import bmesh
import numpy as np

ctx = bpy.context
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(ctx.scene, "quadrazone"):
    from bl_ext.user_default import quadrazone as z
else:
    import quadrazone as z

    z.register()
if hasattr(ctx.scene, "quadrafit"):
    from bl_ext.user_default.quadrafit import repair
else:
    import quadrafit as q
    from quadrafit import repair

    q.register()

zone = ctx.scene.quadrazone
cfg = ctx.scene.quadrafit
bpy.ops.mesh.primitive_grid_add(x_subdivisions=48, y_subdivisions=48)
src = ctx.object
mesh = src.data
xy = z.array(mesh.polygons, "center", np.float32, 3)[:, :2]
x, y = xy.T
region = np.max(abs(xy), axis=1) < 0.9
# Leave a channel connected to the outside, plus two enclosed islands.
region[(abs(x) < 0.1) & (y > 0.47)] = False
holes = ((abs(x) < 0.04) & (abs(y) < 0.04)) | ((abs(x - 0.5) < 0.055) & (abs(y + 0.38) < 0.055))
partial = region & ~holes
graph = z.geometry(src, zone)[0]
add, count = graph.enclosed(partial)
assert count == 2 and np.array_equal(add, holes)
assert graph.enclosed(partial, 0.01)[1] == 0
assert not graph.enclosed(region)[0].any()
assert not graph.enclosed(~region)[0].any()
# The two interior islands cannot cross seams, hidden faces or material barriers.
i = np.flatnonzero(holes)[0]
mesh.polygons[i].hide = True
assert z.geometry(src, zone)[0].enclosed(partial)[1] == 1
mesh.polygons[i].hide = False
e = mesh.edges[mesh.loops[mesh.polygons[i].loop_start].edge_index]
e.use_seam = True
assert z.geometry(src, zone)[0].enclosed(partial)[1] == 1
e.use_seam = False
mesh.polygons[i].material_index = 1
graph = z.geometry(src, zone)[0]
assert graph.enclosed(partial)[1] == 1 and graph.enclosed(partial, materials=False)[1] == 2
mesh.polygons[i].material_index = 0
# Coincident UV charts are optional. Disconnected panels cannot be swallowed.
points = np.array(
    [
        [a, b, k]
        for k in (0.0, 0.1)
        for a in range(3)
        for b in range(3)
        for a, b in [(a, b), (a + 1, b), (a + 1, b + 1), (a, b + 1)]
    ],
    float,
)
mask = np.arange(18) < 9
mask[4] = False
for weld in (False, True):
    gr = z.Graph(points, np.arange(72), np.full(18, 4), np.zeros(18), np.zeros(72, bool), weld)
    a, n = gr.enclosed(mask, 20)
    assert n == int(weld) and np.flatnonzero(a).tolist() == ([4] if weld else [])

z.select(src, partial)
assert bpy.ops.mesh.qz_fill() == {"FINISHED"}
src.update_from_editmode()
assert np.array_equal(z.array(mesh.polygons, "select", np.bool_), region)
assert bpy.ops.mesh.qz_fill() == {"CANCELLED"}
assert mesh.total_face_sel == region.sum()
bpy.ops.object.mode_set(mode="OBJECT")

# On a sleeve even very small open ends should not be capped.
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, segments=16, radius1=0.01, radius2=0.01, depth=0.9)
bm.normal_update()
assert len(list(repair.rims(bm))) == 2 and repair.close_small_holes(bm, 0.2) == 0
bm.free()
# A patch must not cut through another sheet.
for collision in (False, True):
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=30, y_segments=30, size=0.5)
    bmesh.ops.delete(
        bm,
        geom=[f for f in bm.faces if max(map(abs, f.calc_center_median()[:2])) < 0.04],
        context="FACES",
    )
    if collision:
        bm.faces.new(
            [bm.verts.new(p) for p in [(-0.02, 0.01, -0.1), (0.02, 0.01, -0.1), (0, 0.01, 0.1)]]
        )
    bm.normal_update()
    assert repair.close_small_holes(bm, 0.01) == 0
    assert repair.close_small_holes(bm, 0.12) == int(not collision)
    repair.check(bm)
    bm.free()

# Skip the selection button. The worker must patch both internal rims while
# keeping the outline, original selection and extracted mesh untouched.
z.select(src, partial)
cfg.target = 650
cfg.cap_size = 10
zone.auto_fill = False
assert bpy.ops.object.qz_extract(remesh=True) == {"FINISHED"}
out = ctx.object
report = json.loads(out["quadrafit_stats"])
piece = out["qf_source"]
assert report["repair"]["patches"] == 2
assert report["best"]["output"] == report["best"]["original"] == [1, 1, 1]
assert out.data.uv_layers.active and all(len(f.vertices) == 4 for f in out.data.polygons)
assert len(piece.data.polygons) == partial.sum() and len(mesh.polygons) == len(x)
assert np.array_equal(z.array(mesh.polygons, "select", np.bool_), partial)
# Automatic mode also applies to a previous extraction, unless explicitly disabled.
cfg.method = "FLOW"
cfg.rebuild = "OFF"
for mode, expected in [("ZONE", 2), ("OFF", 0), ("ON", 2)]:
    out.hide_set(True)
    piece.hide_set(False)
    piece.select_set(True)
    ctx.view_layer.objects.active = piece
    cfg.cap_mode = mode
    assert bpy.ops.object.quadrafit() == {"FINISHED"}
    out = ctx.object
    stats = json.loads(out["quadrafit_stats"])
    assert stats["repair"].get("patches", 0) == expected
    assert stats["best"]["output"][2] == 3 - expected
# In the combined workflow prefer the actual missing faces and their corner UVs.
out.hide_set(True)
src.hide_set(False)
src.select_set(True)
ctx.view_layer.objects.active = src
z.select(src, partial)
cfg.cap_mode = "ZONE"
zone.auto_fill = True
assert bpy.ops.object.qz_extract(remesh=True) == {"FINISHED"}
piece = ctx.object["qf_source"]
assert piece["qz_recovered"] == 2 and piece["qz_added"] == holes.sum()
assert len(piece.data.polygons) == region.sum()
assert np.array_equal(z.array(mesh.polygons, "select", np.bool_), partial)
assert np.array_equal(
    z.array(piece.data.uv_layers.active.uv, "vector", np.float32, 2),
    z.array(mesh.uv_layers.active.uv, "vector", np.float32, 2)[np.repeat(region, 4)],
)
print("Hole recovery tests passed", bpy.app.version_string)
