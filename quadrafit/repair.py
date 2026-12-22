# SPDX-License-Identifier: GPL-3.0-or-later
"""Local cleanup of the worker's private mesh. Guard the open rims of garments."""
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


def close_split_pinholes(bm, defects, size=1):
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
        if span([e.verts[0] for e in loop] + [e.verts[1] for e in loop]) > size:
            continue
        if not any(tuple(v.co) in defects for e in loop for v in e.verts):
            continue
        caps.extend(bmesh.ops.holes_fill(bm, edges=loop, sides=6)["faces"])
    if caps:
        bmesh.ops.triangulate(bm, faces=caps)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.normal_update()
    return len(caps)


def span(vertices):
    return sum((max(v.co[i] for v in vertices) - min(v.co[i] for v in vertices))**2
               for i in range(3))**.5


def rims(bm):
    """Walk opposite to the incident face, giving the required cap winding."""
    seen = set()
    for edge in bm.edges:
        if not edge.is_boundary or edge in seen:
            continue
        ring = []
        current = edge
        while current not in seen:
            seen.add(current)
            loop = current.link_loops[0]
            ring.append(loop)
            vertex = loop.vert
            if not vertex.is_manifold:
                break
            nxt = [e for e in vertex.link_edges if e != current and e.is_boundary]
            if len(nxt) != 1 or nxt[0].link_loops[0].link_loop_next.vert != vertex:
                break
            current = nxt[0]
            if current == edge:
                yield ring
                break


def patch(ring, size):
    """Return a triangulated disk only if it continues a single local sheet."""
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt

    if not 3 <= len(ring) <= 128:
        return
    vertices = [loop.vert for loop in ring]
    width = span(vertices)
    if not 1e-10 < width <= size or len(set(vertices)) != len(vertices):
        return
    if len({loop.face.material_index for loop in ring}) != 1:
        return
    p = [v.co.copy() for v in vertices]
    center = sum(p, Vector()) / len(p)
    normal = sum(((a - center).cross(b - center) for a, b in zip(p, p[1:] + p[:1])), Vector())
    if normal.length < .02 * width**2:
        return
    normal.normalize()
    # Outside rims have opposite winding. A sleeve end has surrounding normals
    # almost perpendicular to the disk. Excessive relief suggests a folded rim.
    if min(normal.dot(loop.face.normal) for loop in ring) < .35:
        return
    if max(abs(normal.dot(v - center)) for v in p) > .15 * width:
        return
    # Constrained Delaunay keeps boundary samples on straight sections of
    # a cut. Reject contours that intersect or merge during projection.
    x = normal.orthogonal().normalized()
    y = normal.cross(x)
    flat = [Vector(((v-center).dot(x), (v-center).dot(y))) / width for v in p]
    _, _, tris, ids, _, _ = delaunay_2d_cdt(flat, [], [list(range(len(p)))], 1, 1e-7)
    if len(ids) != len(p) or any(len(indices) != 1 for indices in ids):
        return
    triangles = [[ids[i][0] for i in tri] for tri in tris]
    if len(triangles) != len(p) - 2 or any(len(tri) != 3 for tri in triangles):
        return
    for a, b, c in triangles:
        if (p[b] - p[a]).cross(p[c] - p[a]).dot(normal) <= 1e-10 * width**2:
            return
        for i, j in ((a,b), (b,c), (c,a)):
            if (i - j) % len(p) in (1, len(p) - 1):
                continue
            if any(e.other_vert(vertices[i]) == vertices[j] for e in vertices[i].link_edges):
                return
    return vertices, triangles


def close_small_holes(bm, size):
    """Fill small compatible openings on the normalized working mesh only."""
    from mathutils.bvhtree import BVHTree

    source = None
    caps = []
    for ring in list(rims(bm)):
        result = patch(ring, size)
        if not result:
            continue
        vertices, triangles = result
        if source is None:
            source = BVHTree.FromBMesh(bm)
        # Inset each triangle slightly so its expected contact with the rim
        # does not count as an intersection with another clothing layer.
        points = []
        for a,b,c in triangles:
            x,y,z = (vertices[i].co for i in (a,b,c))
            center = (x+y+z)/3
            points.extend(v.lerp(center, .001) for v in (x,y,z))
        test = BVHTree.FromPolygons(points, [(i,i+1,i+2) for i in range(0,len(points),3)],
                                    all_triangles=True)
        if test.overlap(source) or any(test.overlap(other) for other in caps):
            continue
        for tri in triangles:
            face = bm.faces.new([vertices[i] for i in tri])
            face.material_index = ring[0].face.material_index
        caps.append(test)
    if caps:
        bm.normal_update()
    return len(caps)
