# SPDX-License-Identifier: GPL-3.0-or-later
"""Real edge paths, region boundaries and the three inspector layers."""

import sys
from pathlib import Path
import bpy
import numpy as np

ctx = bpy.context
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(ctx.scene, "quadrafit"):
    from bl_ext.user_default import quadrafit
else:
    import quadrafit

    quadrafit.register()


def analyze(obj, width=6, seams=True, axis=None):
    info = {}
    colors, n, _, _, _ = quadrafit.inspector.strips(
        obj.data, width, None, seams, info, axis
    )
    assert len(colors) == len(obj.data.loops)
    assert len(np.unique(info["regions"][info["regions"] >= 0])) == n
    assert sum(length for length, _, _ in info["paths"]) == np.count_nonzero(
        info["kinds"]
    )
    return info


bpy.ops.mesh.primitive_torus_add(major_segments=48, minor_segments=12)
obj = ctx.object
torus = analyze(obj)
assert set((n, closed, kind) for n, closed, kind in torus["paths"]) == {
    (48, True, 1),
    (12, True, 1),
}
assert len(analyze(obj, 3)["paths"]) > len(analyze(obj, 9)["paths"])
old = set(obj.data.attributes.keys())
assert bpy.ops.object.qf_patches() == {"FINISHED"}
view = ctx.object
assert view["qf_layer"] == "FLOW" and view["qf_open"] == 0 and view["qf_cycles"] > 0
assert view["qf_groups"] > 1 and view.hide_render and obj.hide_get()
for mode in ("BOTH", "PATCH", "FLOW"):
    assert bpy.ops.object.qf_layer(layer=mode) == {"FINISHED"}
    attr = view["qf_base_attr" if mode == "FLOW" else "qf_fill_attr"]
    assert view.data.color_attributes.active_color.name == attr
    assert view["qf_layer"] == mode
assert bpy.ops.object.qf_patches() == {"FINISHED"}
assert (
    ctx.object == obj and not obj.hide_get() and old == set(obj.data.attributes.keys())
)
# Symmetric grid with a seam that must split every transverse path.
bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=12)
obj = ctx.object
for e in obj.data.edges:
    if all(abs(obj.data.vertices[i].co.x) < 1e-5 for i in e.vertices):
        e.use_seam = True
cut = analyze(obj, 4, True, 0)
whole = analyze(obj, 4, False)
assert all(n == 12 and not closed for n, closed, _ in cut["paths"])
assert any(n == 24 for n, _, _ in whole["paths"])
assert all(cut["kinds"][e.index] == 0 for e in obj.data.edges if e.use_seam)
regions = cut["regions"]
right = np.array([p.center.x > 0 for p in obj.data.polygons])
assert not set(regions[right]).intersection(regions[~right])
edges = np.array([e.vertices[:] for e in obj.data.edges])
points = np.array([v.co[:] for v in obj.data.vertices])
mirror = quadrafit.paths.reflected_edges(points, edges, 0)
assert (mirror >= 0).all() and np.array_equal(cut["kinds"][mirror], cut["kinds"])
# A longitudinal seam interrupts every circular edge loop on a sleeve.
bpy.ops.mesh.primitive_cylinder_add(vertices=24, end_fill_type="NOTHING")
obj = ctx.object
import bmesh

bm = bmesh.new()
bm.from_mesh(obj.data)
bmesh.ops.subdivide_edges(
    bm, edges=[e for e in bm.edges if not e.is_boundary], cuts=11, use_grid_fill=True
)
bm.to_mesh(obj.data)
bm.free()
obj.data.update()
for e in obj.data.edges:
    if all(obj.data.vertices[i].co.x > 0.99 for i in e.vertices):
        e.use_seam = True
assert not any(c for _, c, _ in analyze(obj)["paths"])
assert any(c for _, c, _ in analyze(obj, seams=False)["paths"])
print("Main paths passed", bpy.app.version_string)
