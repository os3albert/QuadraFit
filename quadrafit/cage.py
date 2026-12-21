# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative alternative for branched shapes and open components."""
import bmesh
import bpy


def simplify(obj, count, cfg):
    """Use Blender's collapse modifier as a native coarse triangle builder."""
    mesh = obj.data
    triangles = sum(len(p.vertices)-2 for p in mesh.polygons)
    coarse = bmesh.new()
    modifier = obj.modifiers.new("QuadraFit", 'DECIMATE')
    modifier.ratio = min(1.0, count / max(1, triangles))
    modifier.use_collapse_triangulate = True
    if cfg["mirror"] != "NONE":
        modifier.use_symmetry = True
        modifier.symmetry_axis = cfg["mirror"].upper()
    try:
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        coarse.from_mesh(evaluated.data)
    finally:
        obj.modifiers.remove(modifier)
    bmesh.ops.triangulate(coarse, faces=list(coarse.faces))
    coarse.normal_update()
    return coarse


def generate(obj, result, target, tree, cfg):
    coarse = simplify(obj, target / 2.35, cfg)
    bmesh.ops.join_triangles(coarse, faces=list(coarse.faces),
                             angle_face_threshold=0.48, angle_shape_threshold=0.65)
    split_faces(coarse, result, tree)
    coarse.free()


def split_faces(coarse, result, tree):
    original = {v: result.verts.new(v.co) for v in coarse.verts if v.link_faces}
    middle = {}
    for e in coarse.edges:
        if e.is_wire:
            continue
        p = (e.verts[0].co + e.verts[1].co) / 2
        if not e.is_boundary:
            hit, _, _, distance = tree.find_nearest(p)
            if distance < 0.18*e.calc_length():
                p = hit
        middle[e] = result.verts.new(p)
    for face in coarse.faces:
        p = face.calc_center_median()
        hit, _, _, distance = tree.find_nearest(p)
        if distance < 0.04*face.calc_perimeter():
            p = hit
        center = result.verts.new(p)
        for corner in face.loops:
            result.faces.new([original[corner.vert], middle[corner.edge], center,
                              middle[corner.link_loop_prev.edge]])
    result.normal_update()
