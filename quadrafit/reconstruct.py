# SPDX-License-Identifier: GPL-3.0-or-later
"""Detect highly fragmented imports and create a connected sampling surface."""
from math import sqrt

import bmesh
import bpy


def fragmented(bm):
    """Distinguish UV-split imports from intentionally open meshes."""
    if len(bm.faces) < 1024:
        return False
    pairs = set()
    count = matched = 0
    for edge in bm.edges:
        if not edge.is_boundary:
            continue
        count += 1
        a, b = (tuple(v.co) for v in edge.verts)
        key = (a,b) if a < b else (b,a)
        if key in pairs:
            matched += 2
            pairs.remove(key)
        else:
            pairs.add(key)
    return count >= 512 and matched >= 0.9*count


def remove_specks(bm):
    """Only remove tiny disconnected voxel shells from the reconstructed proxy."""
    for v in bm.verts:
        v.tag = False
    discard = []
    for v in bm.verts:
        if v.tag:
            continue
        pending = [v]
        v.tag = True
        group = []
        while pending:
            p = pending.pop()
            if len(group) <= 16:
                group.append(p)
            for e in p.link_edges:
                q = e.other_vert(p)
                if not q.tag:
                    pending.append(q)
                    q.tag = True
        if len(group) <= 16:
            discard.extend(group)
    if discard and len(discard) < len(bm.verts):
        bmesh.ops.delete(bm, geom=discard, context='VERTS')
        return len(discard)
    return 0


def volume(obj, target, original, resolution):
    """Build in object-local normalized coordinates, without touching the source BVH."""
    steps = max(64, resolution) if resolution else max(200, min(320, round(3 * sqrt(target))))
    obj.data.remesh_voxel_size = max(obj.dimensions)/steps
    obj.data.use_remesh_preserve_volume = False
    if bpy.ops.object.voxel_remesh() != {'FINISHED'}:
        raise ValueError("Ricostruzione volumetrica fallita. Prova il metodo diretto")
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        count = remove_specks(bm)
        if not bm.faces:
            raise ValueError("Volume vuoto. Disattiva la ricostruzione per superfici aperte")
        bm.normal_update()
        bm.to_mesh(obj.data)
        return dict(resolution=steps, input=original, discarded_vertices=count,
                    faces=len(obj.data.polygons))
    finally:
        bm.free()
