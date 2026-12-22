# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometric tests on the base mesh. No dependency on other extensions."""

import numpy as np


def read(collection, prop, width=1, dtype=np.int32):
    data = np.empty(width * len(collection), dtype=dtype)
    collection.foreach_get(prop, data)
    return data.reshape(-1, width) if width > 1 else data


def positions(mesh):
    return read(mesh.vertices, "co", 3, np.float32)


def edge_ids(a, b, n):
    return np.minimum(a, b).astype(np.int64) * n + np.maximum(a, b)


def roots(n, a, b):
    parent = np.arange(n, dtype=np.int32)
    while a.size:
        i, j = parent[a], parent[b]
        np.minimum.at(parent, np.maximum(i, j), np.minimum(i, j))
        while True:
            compressed = parent[parent]
            if np.array_equal(parent, compressed):
                break
            parent = compressed
        keep = parent[a] != parent[b]
        a, b = a[keep], b[keep]
    return parent


def paired(keys):
    """Return pairs with multiplicity exactly two, skipping ambiguous edges."""
    ix = np.argsort(keys)
    equal = keys[ix[1:]] == keys[ix[:-1]]
    repeated = np.zeros(len(keys), bool)
    if not len(equal):
        return ix[:0], ix[:0], repeated
    repeated[ix[:-1][equal]] = repeated[ix[1:][equal]] = True
    hit = equal & ~np.r_[False, equal[:-1]] & ~np.r_[equal[1:], False]
    return ix[:-1][hit], ix[1:][hit], repeated


def inspect_mesh(mesh, protect_material=True, crease=55, protect_seams=True):
    xyz = positions(mesh)
    n = len(xyz)
    if not len(mesh.polygons) or not np.isfinite(xyz).all():
        raise ValueError("Scegli una mesh con facce e coordinate valide")
    loops = read(mesh.loops, "vertex_index")
    length = read(mesh.polygons, "loop_total")
    faces = np.repeat(np.arange(len(length), dtype=np.int32), length)
    ends = length.cumsum()
    nxt = np.roll(loops, -1)
    nxt[ends - 1] = loops[ends - length]
    edges = read(mesh.edges, "vertices", 2)
    ids = read(mesh.loops, "edge_index")
    degree = np.bincount(ids, minlength=len(edges))
    border = degree[ids] == 1
    # Match the entire edge, not its endpoints independently. A touching point
    # or a stack of three coincident sheets cannot seed a merge.
    _, group = np.unique(xyz, axis=0, return_inverse=True)
    group = group.ravel()
    g, h = group[loops], group[nxt]
    i, j, repeated = paired(edge_ids(g, h, n))
    take = (
        border[i]
        & border[j]
        & (g[i] != h[i])
        & (g[i] == h[j])
        & (h[i] == g[j])
        & (faces[i] != faces[j])
    )
    i, j = i[take], j[take]
    total = len(i)
    normals = read(mesh.polygons, "normal", 3, np.float32)
    mat = read(mesh.polygons, "material_index")
    cosine = np.einsum("ij,ij->i", normals[faces[i]], normals[faces[j]])
    good = cosine >= np.cos(np.radians(crease))
    if protect_material:
        good &= mat[faces[i]] == mat[faces[j]]
    sharp = read(mesh.edges, "use_edge_sharp", dtype=np.bool_)
    if protect_seams:
        sharp |= read(mesh.edges, "use_seam", dtype=np.bool_)
    good &= ~(sharp[ids[i]] | sharp[ids[j]])
    i, j = i[good], j[good]
    allow = np.zeros(len(loops), bool)
    allow[i] = allow[j] = True
    # Reject ambiguous overlaps and deliberate splits. A matched cut can
    # still terminate at the outside rim of an open surface.
    protected = np.zeros(n, bool)
    protected[edges[~np.isin(degree, [1, 2])]] = True
    bad = border & repeated & ~allow
    protected[loops[bad]] = True
    protected[nxt[bad]] = True
    degrees = np.bincount(edges[degree == 1].ravel(), minlength=n)
    protected[degrees != 2] = True
    a, b = np.r_[loops[i], nxt[i]], np.r_[nxt[j], loops[j]]
    labels = roots(n, a, b)
    forbidden = np.zeros(n, bool)
    forbidden[labels[protected]] = True
    original = np.arange(n, dtype=np.int32)
    labels[forbidden[labels]] = original[forbidden[labels]]
    # Prevent a one-vertex-only contact when the other end cannot be welded.
    # Rebuild from fully joined edges only. At a chart junction two
    # chains separated by an unmatched edge must not become a bow tie.
    valid = (labels[loops[i]] == labels[nxt[j]]) & (labels[nxt[i]] == labels[loops[j]])
    ii, jj = i[valid], j[valid]
    labels = roots(n, np.r_[loops[ii], nxt[ii]], np.r_[nxt[jj], loops[jj]])
    links = int(valid.sum())
    selected = labels != original
    blocks = roots(n, edges[:, 0], edges[:, 1])
    groups_before = len(np.unique(blocks[loops]))
    groups_after = len(np.unique(roots(n, labels[edges[:, 0]], labels[edges[:, 1]])[labels[loops]]))
    return labels, dict(
        vertices=n,
        faces=len(length),
        components=groups_before,
        after_components=groups_after,
        boundaries=int(border.sum()),
        candidates=total,
        matched=links,
        merged=int(selected.sum()),
        nonmanifold=int((degree > 2).sum()),
        custom=bool(mesh.has_custom_normals),
    )


def density_metric(points, edge):
    """Relative dispersion of lengths in local edge stars, independent of scale."""
    a, b = edge.T
    distance = np.linalg.norm(points[a] - points[b], axis=1)
    n = len(points)
    count = np.bincount(edge.ravel(), minlength=n)

    def mean(x):
        return (np.bincount(a, x, minlength=n) + np.bincount(b, x, minlength=n)) / count.clip(1)

    avg = mean(distance)
    var = np.maximum(mean(distance * distance) - avg * avg, 0)
    return (
        float(np.mean(np.sqrt(var[count >= 3]) / np.maximum(avg[count >= 3], 1e-20)))
        if np.any(count >= 3)
        else 0.0
    )


def redistribute(mesh, scale, steps, crease, protect_material=True):
    """Tangential redistribution. Bound drift and backtrack per triangle."""
    xyz = positions(mesh).astype(np.float64) * scale
    original = xyz.copy()
    mesh.calc_loop_triangles()
    tri = read(mesh.loop_triangles, "vertices", 3)
    edge = read(mesh.edges, "vertices", 2)
    a, b = edge.T
    n = len(xyz)
    ids = read(mesh.loops, "edge_index")
    owners = np.repeat(np.arange(len(mesh.polygons)), read(mesh.polygons, "loop_total"))
    counts = np.bincount(ids, minlength=len(edge))
    start = counts.cumsum() - counts
    interior = np.flatnonzero(counts == 2)
    ordered = owners[np.argsort(ids)]
    p, q = ordered[start[interior]], ordered[start[interior] + 1]
    normal = read(mesh.polygons, "normal", 3, np.float32).astype(np.float64) / scale
    normal /= np.maximum(1e-20, np.linalg.norm(normal, axis=1, keepdims=True))
    cos = np.einsum("ij,ij->i", normal[p], normal[q])
    locks = (
        (counts != 2)
        | read(mesh.edges, "use_edge_sharp", dtype=np.bool_)
        | read(mesh.edges, "use_seam", dtype=np.bool_)
    )
    locks[interior] |= cos < np.cos(np.radians(crease))
    if protect_material:
        mat = read(mesh.polygons, "material_index")
        locks[interior] |= mat[p] != mat[q]
    fixed = np.zeros(n, bool)
    fixed[edge[locks]] = True
    # Keep unmatched coincident charts in place, even at mixed junctions.
    _, inv, number = np.unique(xyz, axis=0, return_inverse=True, return_counts=True)
    fixed |= number[inv.ravel()] > 1
    degree = np.bincount(edge.ravel(), minlength=n)
    fixed |= degree < 3
    if fixed.all():
        return dict(moved=0)
    k = degree.clip(1)

    def mean(data):
        return (np.bincount(a, data[b], minlength=n) + np.bincount(b, data[a], minlength=n)) / k

    def normal_field(pts):
        u, v, w = pts[tri].transpose(1, 0, 2)
        return np.cross(v - u, w - u)

    start_norm = normal_field(xyz)
    area2 = np.einsum("ij,ij->i", start_norm, start_norm)
    fixed[tri[area2 < 1e-36]] = True
    average = np.array([mean(v) for v in xyz.T]).T
    vertex_n = np.column_stack(
        [sum(np.bincount(c, axis, minlength=n) for c in tri.T) for axis in start_norm.T]
    )
    vertex_n /= np.maximum(1e-25, np.linalg.norm(vertex_n, axis=1, keepdims=True))
    span = np.linalg.norm(xyz[a] - xyz[b], axis=1)
    unit = (np.bincount(a, span, minlength=n) + np.bincount(b, span, minlength=n)) / k
    bend = np.abs(np.sum((average - xyz) * vertex_n, axis=1)) / np.maximum(unit, 1e-15)
    cap = unit * np.clip(1 - 5 * bend, 0.05, 1)
    cap[fixed] = 0.0
    before = density_metric(xyz, edge)
    best = before
    saved = xyz.copy()
    for _ in range(steps):
        offset = np.column_stack([mean(v) for v in xyz.T]) - xyz
        offset -= np.sum(offset * vertex_n, axis=1)[:, None] * vertex_n
        delta = xyz + 0.62 * offset - original
        delta *= np.minimum(1, cap / np.maximum(np.linalg.norm(delta, axis=1), 1e-30))[:, None]
        step = original + delta - xyz
        for _ in range(14):
            candidate = xyz + step
            proj = np.einsum("ij,ij->i", normal_field(candidate), start_norm)
            bad = (proj < 0.35 * area2) | (proj > 3.0 * area2)
            if not bad.any():
                break
            step[np.unique(tri[bad])] *= 0.5
        else:
            break
        xyz = candidate
        score = density_metric(xyz, edge)
        if score < best:
            best = score
            saved = xyz.copy()
    # Limit drift on curved features. Only accept projections near the original
    # tangent plane with consistent normals, then recheck the actual float32 mesh.
    if best >= before:
        return dict(moved=0, before=before, after=before, drift=0.0)
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector

    surface = BVHTree.FromPolygons(original.tolist(), tri.tolist(), all_triangles=True)
    for i in np.flatnonzero(np.any(saved != original, axis=1)):
        point, normal, _, dist = surface.find_nearest(Vector(saved[i]))
        if point is not None and dist < 0.20 * unit[i] and normal.dot(Vector(vertex_n[i])) > 0.75:
            saved[i] = point
        else:
            saved[i] = original[i]
    for _ in range(16):
        result = (saved / scale).astype(np.float32)
        saved = result.astype(np.float64) * scale
        proj = np.einsum("ij,ij->i", normal_field(saved), start_norm)
        bad = (proj < 0.34 * area2) | (proj > 3.1 * area2)
        if not bad.any():
            break
        ids = np.unique(tri[bad])
        saved[ids] = (saved[ids] + original[ids]) * 0.5
    else:
        raise ValueError("Spostamento instabile. Usa Salda e leviga")
    best = density_metric(saved, edge)
    if best >= before:
        return dict(moved=0, before=before, after=before, drift=0.0)
    moved = int(np.any(result != positions(mesh), axis=1).sum())
    mesh.vertices.foreach_set("co", result.ravel())
    mesh.update()
    return dict(
        moved=moved,
        before=before,
        after=best,
        drift=float(np.max(np.linalg.norm(saved - original, axis=1))),
    )
