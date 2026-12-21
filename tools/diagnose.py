# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only GLB diagnosis, run with Blender from a factory-startup process."""
import json
from pathlib import Path
import sys

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "quadrafit"))
from engine import signature
from reconstruct import fragmented
from repair import problems


def inspect(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        edges, vertices = problems(bm)
        isolated = sum(not v.link_faces for v in vertices)
        result = dict(vertices=len(bm.verts), faces=len(bm.faces),
                      boundary_edges=sum(e.is_boundary for e in bm.edges),
                      isolated=isolated, bad_surface_vertices=len(vertices)-isolated,
                      bad_edges=len(edges), coincident_borders=fragmented(bm))
        if bm.faces and not (edges or vertices):
            result["components"], result["euler"], result["boundary_loops"] = signature(bm)
        return result
    finally:
        bm.free()


if __name__ == "__main__":
    if not bpy.app.background or "--" not in sys.argv or len(sys.argv)-sys.argv.index("--") != 2:
        raise ValueError("Avvia Blender in background e aggiungi -- modello.glb")
    path = Path(sys.argv[-1]).expanduser().resolve(strict=True)
    if path.suffix.lower() != ".glb":
        raise ValueError("Scegli un file GLB")
    old = set(bpy.data.objects)
    if bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False) != {'FINISHED'}:
        raise ValueError("Importazione GLB fallita")
    meshes = [inspect(o.data) for o in bpy.data.objects if o not in old and o.type == "MESH"]
    if not meshes:
        raise ValueError("Il GLB non contiene mesh")
    print("QuadraFit", json.dumps(meshes, indent=2))
