# SPDX-License-Identifier: GPL-3.0-or-later
"""Multilevel quad fitting with curvature-aware matching of adjacent triangles."""
import math
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import cage


def pair_triangles(bm):
    """Build a weighted matching, then improve it with 3-edge augmenting paths."""
    choices = {face: [] for face in bm.faces}
    candidates = []
    for e in bm.edges:
        if not e.is_contiguous:
            continue
        f, g = e.link_faces
        if len(f.verts) != 3 or len(g.verts) != 3:
            continue
        cosine = f.normal.dot(g.normal)
        if cosine < 0.25:
            continue
        a, c = e.verts
        b = next(v for v in f.verts if v != a and v != c)
        d = next(v for v in g.verts if v != a and v != c)
        if b == d:
            continue
        sides = (b.co-a.co, c.co-b.co, d.co-c.co, a.co-d.co)
        lengths = [x.length for x in sides]
        if min(lengths) < 0.12 * max(lengths) or not min(lengths):
            continue
        normal = f.normal + g.normal
        turns = [sides[i-1].cross(sides[i]).dot(normal) for i in range(4)]
        if min(turns) <= 0 <= max(turns):
            continue
        # Prefer right angles, smooth joins and removal of excess valence.
        skew = max(abs(sides[i-1].dot(sides[i]))/(lengths[i-1]*lengths[i]) for i in range(4))
        cost = (skew + 0.5*(1-min(lengths)/max(lengths)) + 0.65*(1-cosine)
                + 0.06*sum(max(0, 5-len(v.link_edges)) for v in (a,c)))
        if cost < 1.15:
            candidates.append((cost, f, g, e))
            choices[f].append((cost, g, e))
            choices[g].append((cost, f, e))
    match = {}
    for cost, f, g, e in sorted(candidates, key=lambda x:x[0]):
        if f not in match and g not in match:
            match[f], match[g] = (cost,g,e), (cost,f,e)
    # Replace one average pair with two good ones if both endpoints are free.
    for f, neighbors in choices.items():
        if f in match:
            continue
        best = None
        for c1, g, e1 in neighbors:
            if g not in match:
                continue
            old, h, _ = match[g]
            for c2, k, e2 in choices[h]:
                delta = c1+c2-old
                if k != f and k not in match and delta < 1.15 and (best is None or delta < best[0]):
                    best = (delta,g,h,k,c1,c2,e1,e2)
        if best:
            _,g,h,k,c1,c2,e1,e2 = best
            match[f], match[g] = (c1,g,e1), (c1,f,e1)
            match[h], match[k] = (c2,k,e2), (c2,h,e2)
    edges = list(dict.fromkeys(edge for _, _, edge in match.values()))
    if edges:
        bmesh.ops.dissolve_edges(bm, edges=edges, use_verts=False)
    bm.normal_update()
    return len(edges)


def fit(bm, surface, iterations):
    """Redistribute face corners toward local squares, with a bounded BVH fit."""
    bm.verts.index_update()
    bm.normal_update()
    faces = np.array([[v.index for v in f.verts] for f in bm.faces], dtype=np.int32)
    if not len(faces) or faces.shape[1] != 4:
        raise ValueError("Griglia organica incompleta")
    vertices = list(bm.verts)
    free = [i for i,v in enumerate(vertices) if not v.is_boundary and v.link_faces]
    valence = np.bincount(faces.ravel(), minlength=len(vertices)).clip(1)
    for _ in range(iterations):
        xyz = np.asarray([tuple(v.co) for v in vertices])
        quads = xyz[faces]
        centers = quads.mean(axis=1, keepdims=True)
        diag = quads[:, :2] - quads[:, 2:]
        a, b = diag[:,0], diag[:,1]
        normal = np.cross(a, b)
        normal /= np.maximum(1e-14, np.linalg.norm(normal, axis=1, keepdims=True))
        # Least-squares square in the face plane, derived from both diagonals.
        x = (a + np.cross(b, normal))*0.25
        y = np.cross(normal, x)
        ideal = centers + np.stack((x,y,-x,-y),axis=1)
        sums = np.zeros_like(xyz)
        np.add.at(sums, faces.ravel(), ideal.reshape(-1,3))
        avg = sums/valence[:,None]
        lengths = np.linalg.norm(quads-np.roll(quads, 1, axis=1),axis=2)
        shortest = np.full(len(vertices), np.inf)
        np.minimum.at(shortest, faces.ravel(), np.minimum(lengths,np.roll(lengths,-1,axis=1)).ravel())
        moves = []
        for i in free:
            v = vertices[i]
            p = v.co.lerp(Vector(avg[i]), 0.48)
            hit, n, _, _ = surface.find_nearest(p)
            if hit is None or n.dot(v.normal) < 0.20:
                continue
            delta = hit-v.co
            if delta.length > 0.65*shortest[i]:
                continue
            moves.append((v, v.co+delta*min(1.0,0.27*shortest[i]/max(delta.length,1e-12))))
        for v,p in moves:
            v.co = p
        bm.normal_update()


def generate(obj, result, target, surface, cfg, variant=0):
    # Optimize the coarse connectivity before inserting regular vertices.
    # An unpaired triangle produces 3 quads, a paired one contributes 2.
    # On a bisected volume a very sparse first pass can bridge fingers.
    half = cfg.get("half", False)
    levels = 2 if target >= 2800 and not half else 1
    count = max(20, round(target/(2.22 * 4**(levels-1))))
    if half:
        count = max(20, round(target / (2.29 if not variant else 2.08)))
    if cfg.get("zone"):
        count = max(20,round(count*(.88,1,.78)[variant]))
    coarse = cage.simplify(obj, count, cfg)
    try:
        if cfg.get("zone"):
            # Round the zig-zag left when the selected hem follows triangles.
            for _ in range((2,0,4)[variant]):
                moves=[]
                for v in coarse.verts:
                    if not v.is_boundary:
                        continue
                    a = [e.other_vert(v).co for e in v.link_edges if e.is_boundary]
                    if len(a)==2:
                        moves.append((v, v.co.lerp((a[0]+a[1])*.5,.38)))
                for v,p in moves:
                    v.co = p
            coarse.normal_update()
        pairs = pair_triangles(coarse)
        cage.split_faces(coarse, result, surface)
    finally:
        coarse.free()
    if not result.faces:
        raise ValueError("Superficie semplificata vuota")
    fit(result, surface, 3)
    while len(result.faces)*2.5 < target and levels < 6:
        bmesh.ops.subdivide_edges(result, edges=list(result.edges), cuts=1, use_grid_fill=True)
        fit(result, surface, 2)
        levels += 1
    return dict(pairs=pairs, coarse_target=count)


def untangle(bm, soften_rim=False):
    """Relax only corners that fold backwards in their own face plane."""
    bm.verts.index_update()
    verts = list(bm.verts)
    faces = np.array([[v.index for v in f.verts] for f in bm.faces], dtype=np.int32)
    xyz = np.asarray([tuple(v.co) for v in verts])
    if not len(faces) or faces.shape[1] != 4:
        return 0
    original = xyz.copy()
    best, count = None, math.inf
    for step in range(16):
        p = xyz[faces]
        normal = np.cross(p[:,2]-p[:,0], p[:,3]-p[:,1])
        sides = p-np.roll(p, 1, axis=1)
        turn = (np.cross(sides, np.roll(sides,-1,axis=1))*normal[:,None,:]).sum(axis=2)
        bad = turn.min(axis=1) <= 0
        n = int(bad.sum())
        if n < count:
            count, best = n, xyz.copy()
        if not n:
            break
        # Push a reflex corner across the line through its two neighbors.
        # Move the neighbors in the opposite direction if the corner is pinned.
        if step >= 5:
            for face, j in zip(*np.where(turn <= 0)):
                a, b, c = faces[face, [(j-1)%4, j, (j+1)%4]]
                edge = xyz[c] - xyz[a]
                direction = np.cross(edge, normal[face])
                size = np.linalg.norm(direction)
                if size < 1e-18:
                    continue
                direction /= size
                distance = 0.06*np.linalg.norm(edge) - (xyz[b]-xyz[a]).dot(direction)
                free = [(i,w) for i,w in ((a,-0.5),(b,1),(c,-0.5)) if soften_rim or not verts[i].is_boundary]
                weight = sum(w*w for i,w in free)
                for i,w in free:
                    xyz[i] += direction * (w*max(0,distance)/weight)
            continue
        # The mean of the immediate neighbors regularizes a folded corner
        # without sending it back to the same fold on the high resolution mesh.
        moved = {}
        ids = set(np.unique(faces[bad]))
        if step >= 3:
            ids.update(e.other_vert(verts[i]).index for i in list(ids) for e in verts[i].link_edges)
        for i in ids:
            v = verts[i]
            if v.is_boundary or not v.link_edges:
                continue
            avg = np.mean([xyz[e.other_vert(v).index] for e in v.link_edges], axis=0)
            moved[i] = xyz[i]*0.55 + avg*0.45
        if not moved:
            break
        for i, point in moved.items():
            xyz[i] = point
    if best is not None:
        for i in np.flatnonzero(np.any(best != original, axis=1)):
            verts[i].co = best[i]
        bm.normal_update()
    return count


def intersections(bm):
    """Count intersecting face pairs excluding faces sharing any vertex."""
    tree = BVHTree.FromBMesh(bm)
    bm.faces.ensure_lookup_table()
    return [(bm.faces[a], bm.faces[b]) for a, b in tree.overlap(tree)
            if a < b and not set(bm.faces[a].verts).intersection(bm.faces[b].verts)]


def separate_contacts(bm, pairs):
    """Minimum separating translations on candidate planes of colliding quads."""
    from mathutils import Vector

    shifts = {}
    for a, b in pairs:
        ca, cb = a.calc_center_median(), b.calc_center_median()
        radius = min(a.calc_perimeter(), b.calc_perimeter()) * 0.25
        axes = [a.normal, b.normal, ca - cb]
        axes.extend(f.normal.cross(e.verts[0].co - e.verts[1].co) for f in (a, b) for e in f.edges)
        best = float("inf")
        direction = None
        for axis in axes:
            if axis.length < 1e-10:
                continue
            n = axis.normalized()
            ax = [v.co.dot(n) for v in a.verts]
            bx = [v.co.dot(n) for v in b.verts]
            for d, sign in ((max(bx) - min(ax), 1), (max(ax) - min(bx), -1)):
                if d < best:
                    best = d
                    direction = n * sign
        if direction is None:
            continue
        move = direction * min(0.20 * radius, 0.55 * max(best, 0) + 0.03 * radius)
        for f, vector in ((a, move), (b, -move)):
            for v in f.verts:
                shifts.setdefault(v, []).append(vector)
    for vertex, values in shifts.items():
        vertex.co += sum(values, Vector()) / len(values)
    bm.normal_update()


def refine_local(bm, closed, soften_rim=False):
    """Limit smoothing to local collisions. Keep the best pass."""
    folds = untangle(bm, soften_rim)
    pairs = intersections(bm)
    before = len(pairs)
    if not closed or not before:
        return folds, before, before
    best = (before + folds, folds, before)
    backup = [v.co.copy() for v in bm.verts]
    for step in range(14 if soften_rim else 8):
        region = {v for pair in pairs for f in pair for v in f.verts}
        if any(v.is_boundary for v in region):
            region = {v for v in region if not v.is_boundary}
            if not region:
                break
        if step >= 4:
            region.update(e.other_vert(v) for v in list(region) for e in v.link_edges if not e.other_vert(v).is_boundary)
        # Large overlaid surfaces need a new reconstruction, not more smoothing.
        if len(region) > 0.1 * len(bm.verts):
            break
        bmesh.ops.smooth_vert(bm, verts=list(region), factor=0.48,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.normal_update()
        folds = untangle(bm, soften_rim)
        pairs = intersections(bm)
        score = (len(pairs) + folds, folds, len(pairs))
        if score < best:
            best = score
            backup = [v.co.copy() for v in bm.verts]
        if not pairs:
            break
    for v, point in zip(bm.verts, backup):
        v.co = point
    bm.normal_update()
    if soften_rim and 0 < best[2] <= min(64, .02 * len(bm.faces)):
        # In a narrow hem the remaining pairs may be on opposite pinned
        # boundaries. Test short separating steps and retain only improvements.
        for _ in range(6):
            pairs = intersections(bm)
            if not pairs or len(pairs) > 64:
                break
            separate_contacts(bm, pairs)
            folds = untangle(bm, True)
            hits = len(intersections(bm))
            score = (hits + folds, folds, hits)
            if score < best:
                best = score
                backup = [v.co.copy() for v in bm.verts]
        for v, point in zip(bm.verts, backup):
            v.co = point
        bm.normal_update()
    return best[1], best[2], before
