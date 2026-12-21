# SPDX-License-Identifier: GPL-3.0-or-later
"""Local cleanup of the worker's private mesh. Never fill intentional openings."""
import bmesh


def problems(bm):
    """Boundary edges are valid. A disconnected face fan at a vertex is not."""
    bad_edges = [e for e in bm.edges if not (e.is_contiguous or e.is_boundary)]
    bad_verts = [v for v in bm.verts if not v.is_manifold]
    return bad_edges, bad_verts


def check(bm, hint=""):
    if not bm.faces:
        raise ValueError("Nessuna faccia valida dopo la pulizia")
    edges, verts = problems(bm)
    if edges or verts:
        isolated = sum(not v.link_faces for v in verts)
        raise ValueError(f"Mesh non manifold · {isolated} punti isolati, "
                         f"{len(verts)-isolated} vertici di superficie, "
                         f"{len(edges)} spigoli problematici. {hint}")


def clean(bm, enabled):
    """Coordinates are scaled to a unit diagonal before this pass."""
    faces_before = len(bm.faces)
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=1e-8)
    if enabled:
        invalid = [f for f in bm.faces if f.calc_area() <= 1e-16]
        if invalid:
            bmesh.ops.delete(bm, geom=invalid, context='FACES_ONLY')
    wires = [e for e in bm.edges if e.is_wire]
    if wires:
        bmesh.ops.delete(bm, geom=wires, context='EDGES')
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    if not bm.faces:
        raise ValueError("Nessuna faccia valida dopo la pulizia")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    report = dict(removed_faces=faces_before-len(bm.faces), split_edges=0, split_vertices=0,
                  new_vertices=0)
    if enabled:
        before = len(bm.verts)
        # Separate sheets sharing an edge. Then separate disconnected fans
        # without cutting any of the valid interior edges in each fan.
        edges = [e for e in bm.edges if len(e.link_faces) > 2]
        if edges:
            report["split_edges"] = len(edges)
            bmesh.ops.split_edges(bm, edges=edges)
        fans = [v for v in bm.verts if not v.is_manifold]
        for vertex in fans:
            if vertex.is_valid and not vertex.is_manifold:
                bmesh.utils.vert_separate(vertex, [])
                report["split_vertices"] += 1
        if edges or fans:
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        report["new_vertices"] = len(bm.verts)-before
        # A non-orientable strip can still have an inconsistent seam.
        seams = [e for e in bm.edges if e.is_manifold and not e.is_contiguous]
        if seams:
            bmesh.ops.split_edges(bm, edges=seams)
            report["split_edges"] += len(seams)
            report["new_vertices"] = len(bm.verts)-before
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    return report


def candidate(bm, enabled):
    """Prune unused elements and repair disconnected fans before scoring."""
    report = dict(loose=0, wires=0, split_edges=0, split_vertices=0,
                  new_vertices=0, removed_faces=0)
    if not enabled:
        return report
    # Some solvers leave vertex slots from collapsed triangles. These carry
    # no surface data but fail BMVert.is_manifold and pollute the RMS samples.
    wires = [e for e in bm.edges if e.is_wire]
    if wires:
        report["wires"] = len(wires)
        bmesh.ops.delete(bm, geom=wires, context='EDGES')
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        report["loose"] = len(loose)
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    if any(not v.is_manifold for v in bm.verts) or any(
            not (e.is_contiguous or e.is_boundary) for e in bm.edges):
        report.update(clean(bm, True))
    bm.verts.index_update()
    bm.faces.index_update()
    return report


def close_split_pinholes(bm, defects):
    """Only cap tiny loops incident to edges with more than two input faces."""
    if not defects:
        return 0
    left = {e for e in bm.edges if e.is_boundary}
    caps = []
    while left:
        stack = [left.pop()]
        loop = []
        while stack:
            edge = stack.pop()
            loop.append(edge)
            for vertex in edge.verts:
                for other in vertex.link_edges:
                    if other in left:
                        left.remove(other)
                        stack.append(other)
        if not 3 <= len(loop) <= 6 or sum(e.calc_length() for e in loop) > .015:
            continue
        if not any(tuple(v.co) in defects for e in loop for v in e.verts):
            continue
        caps.extend(bmesh.ops.holes_fill(bm, edges=loop, sides=6)["faces"])
    if caps:
        bmesh.ops.triangulate(bm, faces=caps)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.normal_update()
    return len(caps)
