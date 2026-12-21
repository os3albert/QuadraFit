# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from Blender, either against source or against an installed extension."""

import json
from pathlib import Path
import struct
import sys
import tempfile

import bpy
import numpy as np

ctx = bpy.context
installed = hasattr(ctx.scene, "quadraclean")
if installed:
    from bl_ext.user_default import quadraclean as q
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadraclean as q

    q.register()


def mesh_obj(verts, faces):
    m = bpy.data.meshes.new("Sample")
    m.from_pydata(verts, [], faces)
    m.update()
    obj = bpy.data.objects.new("Sample", m)
    ctx.collection.objects.link(obj)
    q.activate(ctx, obj)
    return obj


def check_split():
    panel = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    other = [(x + 1, y, z) for x, y, z in panel]
    faces = [(0, 1, 2, 3), (4, 5, 6, 7)]
    src = mesh_obj(panel + other, faces)
    m = src.data
    uv = m.uv_layers.new()
    data = np.arange(16, dtype=np.float32) / 16
    uv.uv.foreach_set("vector", data)
    for name in ("Red", "Blue"):
        m.materials.append(bpy.data.materials.new(name))
    m.polygons[1].material_index = 1
    assert q.inspect_mesh(m)[1]["merged"] == 0
    assert q.inspect_mesh(m, False)[1]["merged"] == 2
    m.polygons[1].material_index = 0
    edge = next(e for e in m.edges if set(e.vertices) == {1, 2})
    edge.use_edge_sharp = True
    assert q.inspect_mesh(m)[1]["merged"] == 0
    edge.use_edge_sharp = False
    assert bpy.ops.object.qc_inspect() == {"FINISHED"}
    info = json.loads(ctx.scene.quadraclean.report)
    assert (info["components"], info["after_components"], info["merged"]) == (2, 1, 2)
    assert bpy.ops.object.qc_copy() == {"FINISHED"}
    out = ctx.object
    assert len(out.data.vertices) == 6 and len(out.data.polygons) == 2
    assert len(m.vertices) == 8 and src.hide_get() and out.hide_render
    assert np.array_equal(
        q.read(out.data.uv_layers.active.uv, "vector", 2, np.float32).ravel(), data
    )
    assert bpy.ops.object.qc_original() == {"FINISHED"} and ctx.object == src
    assert out.hide_get() and not src.hide_get()
    for points in (
        [(x, y + 1, z) for x, y, z in other],
        [(x, y, z + 1e-6) for x, y, z in other],
        [(1, y, x - 1) for x, y, z in other],
    ):
        assert q.inspect_mesh(mesh_obj(panel + points, faces).data)[1]["merged"] == 0
    assert (
        q.inspect_mesh(mesh_obj(panel + other + other, faces + [(8, 9, 10, 11)]).data)[1]["merged"]
        == 0
    )
    return src


def check_density(other):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=26, y_subdivisions=24)
    src = ctx.object
    src.scale = (1.1, 1.0, 1.0)
    m = src.data
    for v in m.vertices:
        v.co.x += 0.018 * (-1) ** v.index
    m.update()
    base = q.surface.positions(m)
    e = q.read(m.edges, "vertices", 2)
    locked = np.bincount(e.ravel()) < 4
    assert bpy.ops.object.qc_copy(relax=True) == {"FINISHED"}
    out = ctx.object
    info = json.loads(out["qc_stats"])
    final = q.surface.positions(out.data)
    assert info["moved"] > 0 and info["before"] > info["after"]
    assert np.array_equal(base[locked], final[locked])
    assert np.array_equal(base, q.surface.positions(m))
    assert len(m.polygons) == len(out.data.polygons) and all(
        f.normal.z > 0.99 for f in out.data.polygons
    )
    other.select_set(True)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "single.glb"
        assert bpy.ops.export_scene.qc_glb(filepath=str(path)) == {"FINISHED"}
        raw = path.read_bytes()
        length = struct.unpack_from("<I", raw, 12)[0]
        doc = json.loads(raw[20 : 20 + length])
        assert len(doc["meshes"]) == 1 and raw[:4] == b"glTF"
        assert set(ctx.selected_objects) == {other, out} and ctx.object == out


check_density(check_split())
if not installed:
    q.unregister()
    assert q.forget_views not in bpy.app.handlers.load_pre
print("QuadraClean tests passed", bpy.app.version_string)
