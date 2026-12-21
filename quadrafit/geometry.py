# SPDX-License-Identifier: GPL-3.0-or-later
"""Exchange only geometry and face assignments, never Blender datablocks."""
import bpy
import numpy as np


def save(path, mesh, materials=None):
    points = np.empty(3 * len(mesh.vertices), dtype=np.float32)
    loops = np.empty(len(mesh.loops), dtype=np.int32)
    starts = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.vertices.foreach_get("co", points)
    mesh.loops.foreach_get("vertex_index", loops)
    mesh.polygons.foreach_get("loop_start", starts)
    if materials is None:
        materials = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("material_index", materials)
    np.savez(path, points=points, loops=loops, starts=starts, materials=materials)


def load(path, slots=None):
    mesh = bpy.data.meshes.new("QuadraFit")
    try:
        with np.load(path, allow_pickle=False) as data:
            mesh.vertices.add(len(data["points"]) // 3)
            mesh.vertices.foreach_set("co", data["points"])
            mesh.loops.add(len(data["loops"]))
            mesh.loops.foreach_set("vertex_index", data["loops"])
            mesh.polygons.add(len(data["starts"]))
            mesh.polygons.foreach_set("loop_start", data["starts"])
            for mat in slots or []:
                mesh.materials.append(mat)
            if slots is None or slots:
                mesh.polygons.foreach_set("material_index", data["materials"])
            mesh.update(calc_edges=True)
        return mesh
    except Exception:
        bpy.data.meshes.remove(mesh)
        raise
