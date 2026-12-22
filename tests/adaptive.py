# SPDX-License-Identifier: GPL-3.0-or-later
"""Symmetric detail, existing edge rings and frozen selection regressions."""

import sys
import json
from pathlib import Path
from types import SimpleNamespace
import bpy
import numpy as np
from mathutils.kdtree import KDTree

ctx = bpy.context
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(ctx.scene, "quadrafit"):
    from bl_ext.user_default import quadrazone as z
else:
    import quadrafit
    import quadrazone as z

    quadrafit.register()
    z.register()


def frozen_selection():
    pick = z.OBJECT_OT_qz_pick
    state = SimpleNamespace(
        core=np.ones(9, bool),
        hidden=np.zeros(9, bool),
        actions=[],
        mask=np.zeros(9, bool),
        accumulate=True,
    )
    state.commit_mask = lambda mask: pick.commit_mask(state, mask)
    state.hidden[8] = True
    state.labels = np.array([0, 0, 1, 1, 1, 1, 1, 1, 1])
    pick.click(state, 0, False, False)
    state.labels = np.array([1, 1, 1, 1, 0, 0, 0, 0, 0])
    state.core[0] = False
    pick.click(state, 5, False, False)
    assert np.flatnonzero(state.mask).tolist() == [0, 1, 4, 5, 6, 7]
    pick.click(state, 5, True, False)
    assert np.flatnonzero(state.mask).tolist() == [0, 1]
    pick.undo_mask(state)
    assert np.flatnonzero(state.mask).tolist() == [0, 1, 4, 5, 6, 7]
    state.accumulate = False
    pick.click(state, 5, False, False)
    assert np.flatnonzero(state.mask).tolist() == [4, 5, 6, 7]


def check_mirror(mesh):
    tree = KDTree(len(mesh.vertices))
    for v in mesh.vertices:
        tree.insert(v.co, v.index)
    tree.balance()
    reflected = [tree.find((-v.co.x, v.co.y, v.co.z)) for v in mesh.vertices]
    assert max(r[2] for r in reflected) < 1e-6
    faces = {tuple(sorted(f.vertices)) for f in mesh.polygons}
    assert all(tuple(sorted(reflected[i][1] for i in f)) in faces for f in faces)


def solve(src):
    ctx.view_layer.objects.active = src
    src.select_set(True)
    assert bpy.ops.object.quadrafit() == {"FINISHED"}
    mesh = ctx.object.data
    report = json.loads(ctx.object["quadrafit_stats"])
    best = report["best"]
    assert not best["folds"] and not best["intersections"] and not best["changed"]
    assert report["settings"]["mirror"] == "x"
    assert all(f.loop_total == 4 for f in mesh.polygons)
    check_mirror(mesh)
    return mesh, best, report["history"][0]


frozen_selection()
cfg = ctx.scene.quadrafit
bpy.ops.object.qf_preset(mode="CHARACTER")
assert cfg.source_density and cfg.curvature
cfg.mirror = "x"
cfg.attempts = 1
cfg.hide = False
cfg.rebuild = "OFF"
cfg.smooth_preview = "OFF"
# A rounded nasal ridge, with a planar surround as a control.
bpy.ops.mesh.primitive_grid_add(x_subdivisions=48, y_subdivisions=48)
src = ctx.object
for v in src.data.vertices:
    x, y, _ = v.co
    v.co.z = 0.19 * np.exp(-((x / 0.16) ** 2 + (y / 0.22) ** 2))
src.data.update()
cfg.target = len(src.data.polygons)
cfg.source_density = 0
cfg.gain = 4
counts = []
for value in (0.0, 1.0):
    cfg.curvature = value
    mesh, best, raw = solve(src)
    counts.append(sum(v.co.xy.length < 0.23 for v in mesh.vertices))
    print("Ridge", counts[-1], best, flush=True)
    assert best["method"] == "Anelli originali"
    assert best["flow_angle"] < 5 and best["seam_poles"] == 0
assert counts[1] > counts[0]
# Irregular finger-like cylinder, with the original 24-quad rings retained.
bpy.ops.mesh.primitive_cylinder_add(vertices=24, end_fill_type="NOTHING")
src = ctx.object
import bmesh

bm = bmesh.new()
bm.from_mesh(src.data)
bmesh.ops.subdivide_edges(
    bm, edges=[e for e in bm.edges if not e.is_boundary], cuts=23, use_grid_fill=True
)
for v in bm.verts:
    x, y, z0 = v.co
    r = 0.32 + 0.035 * np.exp(-(((z0 - 0.15) / 0.14) ** 2))
    v.co = (r * x, r * y, z0 + 0.025 * np.cos(x * 7) * (1 - z0 * z0))
bm.to_mesh(src.data)
bm.free()
src.data.update()
cfg.target = len(src.data.polygons)
cfg.source_density = 0.5
mesh, best, raw = solve(src)
print("Finger", raw["flow_angle"], best["flow_angle"], best["seam_angle"], flush=True)
assert best["method"] == "Anelli originali" and best["flow_angle"] < raw["flow_angle"]
assert best["output"] == [1, 0, 2] and best["poles"] == 0 and best["seam_poles"] == 0
assert len(mesh.polygons) == cfg.target
# A one-sided panel must not be silently remeshed asymmetrically.
for v in src.data.vertices:
    v.co.x += 4
src.data.update()
ctx.view_layer.objects.active = src
try:
    bpy.ops.object.quadrafit()
except RuntimeError as err:
    assert "piano" in str(err).lower()
else:
    raise AssertionError("Unexpected asymmetric fallback")
print("Adaptive tests passed", bpy.app.version_string)
