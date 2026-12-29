# SPDX-License-Identifier: GPL-3.0-or-later
"""Run inside Blender with the installed extension or via make test-linea."""

import bpy, bmesh, numpy as np, sys
from mathutils.bvhtree import BVHTree
from pathlib import Path
from math import exp

ctx = bpy.context
if not hasattr(ctx.scene, "linea"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dist"))
    import linea

    linea.register()


def apply(src, mode, target, euler, borders):
    src.hide_set(False)
    src.select_set(True)
    ctx.view_layer.objects.active = src
    ctx.view_layer.update()
    saved = [v.co[:] for v in src.data.vertices]
    ctx.scene.linea.axis = mode
    ctx.scene.linea.target = target
    assert bpy.ops.object.linea_retopology() == {"FINISHED"}
    out = ctx.object
    assert out != src and src.hide_get() and out.show_wire and out.hide_render
    assert saved == [v.co[:] for v in src.data.vertices]
    assert np.allclose(out.matrix_world, src.matrix_world)
    bm = bmesh.new()
    bm.from_mesh(out.data)
    assert all(
        v.is_manifold and (v.is_boundary or len(v.link_edges) >= 3) for v in bm.verts
    )
    assert all(e.is_contiguous or e.is_boundary for e in bm.edges)
    assert len(bm.faces) - len(bm.edges) + len(bm.verts) == euler
    assert any(e.is_boundary for e in bm.edges) == borders
    bm.free()
    p = np.array([v.co[:] for v in out.data.vertices])
    q = np.array([f.vertices[:] for f in out.data.polygons])
    assert q.shape[1] == 4 and abs(len(q) / target - 1) <= 0.2
    tree = BVHTree.FromPolygons(p.tolist(), q.tolist())
    assert not any(i < j and set(q[i]).isdisjoint(q[j]) for i, j in tree.overlap(tree))
    if mode != "FREE":
        axis = "XYZ".index(mode)
        from mathutils.kdtree import KDTree

        flipped = p.copy()
        sec = np.array(saved)[:, axis]
        flipped[:, axis] = sec.min() + sec.max() - p[:, axis]
        ids = KDTree(len(p))
        for i, v in enumerate(p):
            ids.insert(v, i)
        ids.balance()
        matches = [ids.find(x) for x in flipped]
        assert max(d for x, i, d in matches) < 5e-7
        pairs = np.array([i for x, i, d in matches])
        assert np.array_equal(pairs[pairs], np.arange(len(p)))
        assert set(map(tuple, np.sort(q, axis=1))) == set(
            map(tuple, np.sort(pairs[q], axis=1))
        )
    print("LINEA_OK", src.name, mode, len(q), flush=True)
    return p, q


bpy.ops.mesh.primitive_uv_sphere_add(segments=80, ring_count=48)
src = ctx.object
src.scale = (1.1, 0.9, 1.3)
for v in src.data.vertices:
    x, y, z = v.co
    v.co.y -= 0.40 * exp(-16 * ((x - 0.56) ** 2 + (y + 0.8) ** 2 + (z - 0.2) ** 2))
src.data.update()
for mode in ["FREE", "X", "Y", "Z"]:
    p, q = apply(src, mode, 4800 if mode in ("FREE", "X") else 1100, 2, False)
    if mode in ("FREE", "X"):
        low = [p[np.sign(p[:, 0]) == sign, 1].min() for sign in (-1, 1)]
        assert low[0] - low[1] > 0.12 if mode == "FREE" else abs(low[0] - low[1]) < 1e-6
bpy.ops.mesh.primitive_torus_add(major_segments=64, minor_segments=20)
apply(ctx.object, "FREE", 1400, 0, False)
bpy.ops.mesh.primitive_cylinder_add(vertices=64, end_fill_type="NOTHING")
apply(ctx.object, "FREE", 950, 0, True)
obj = ctx.object
assert obj["linea_layout"] == "Profilo" and obj["linea_count"] > 0
marked = {
    tuple(sorted(e.vertices))
    for e, a in zip(obj.data.edges, obj.data.attributes["linea_loops"].data)
    if a.value
}
assert bpy.ops.object.linea_select_loops() == {"FINISHED"}
bm = bmesh.from_edit_mesh(obj.data)
assert {
    tuple(sorted(v.index for v in edge.verts)) for edge in bm.edges if edge.select
} == marked
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.mesh.primitive_cube_add()
obj = ctx.object
obj.scale.x = 0
ctx.view_layer.update()
count = len(bpy.data.objects)
try:
    assert bpy.ops.object.linea_retopology() == {"CANCELLED"}
except RuntimeError as err:
    assert "Scala nulla" in str(err)
assert ctx.object == obj and not obj.hide_get() and len(bpy.data.objects) == count
print("LINEA_PASS")
