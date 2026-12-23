# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover small features of a fragmented sculpt after solving on its voxel proxy."""

import numpy as np
from mathutils.bvhtree import BVHTree


def recover(grid, tree, samples, locked, pairs):
    """Damped least squares along vertex normals, using both surface directions."""
    base = grid.points()
    n = grid.normals()
    f = grid.faces
    tri = np.vstack((f[:, [0, 1, 2]], f[:, [0, 2, 3]]))
    size = len(base)
    limit = np.full(size, np.inf)
    edges = np.linalg.norm(base[f] - base[np.roll(f, 1, 1)], axis=2)
    np.minimum.at(limit, f.ravel(), np.minimum(edges, np.roll(edges, -1, 1)).ravel())
    free = grid.free & ~locked & np.isfinite(limit)
    if pairs:
        pos = np.array([a.index for a, b in pairs.pairs], dtype=int)
        neg = np.array([b.index for a, b in pairs.pairs], dtype=int)
        free[pos] &= ~locked[neg]
        samples = samples[samples[:, pairs.axis] >= 0]
        n[grid.seam, pairs.axis] = 0
    # Anchoring to nearest hits alone loses the tips of thin protrusions.
    samples = samples[:: max(1, int(np.ceil(len(samples) / 85000)))]
    anchor = np.array([tree.find_nearest(p)[0][:] for p in base])
    target = ((anchor - base) * n).sum(1)
    delta = np.zeros(size)
    p = base.copy()
    tris = tri.tolist()
    for _ in range(3):
        bvh = BVHTree.FromPolygons(p.tolist(), tris, all_triangles=True)
        hits = [bvh.find_nearest(x) for x in samples]
        t = tri[[hit[2] for hit in hits]]
        q = np.array([hit[0][:] for hit in hits])
        a, b, c = p[t].transpose(1, 0, 2)
        cross = np.cross(b - a, c - a)
        cross /= (cross**2).sum(1, keepdims=True).clip(1e-22)
        u = (cross * np.cross(q - a, c - a)).sum(1)
        v = (cross * np.cross(b - a, q - a)).sum(1)
        weights = np.column_stack((1 - u - v, u, v)).clip(0, 1)
        error = samples - q
        weights[np.linalg.norm(error, axis=1) > 1.2 * limit[t].mean(1)] = 0
        residual = (n[t] * error[:, None, :]).sum(2)
        mass = np.bincount(t.ravel(), weights.ravel(), minlength=size)
        grad = np.bincount(t.ravel(), (weights * residual).ravel(), minlength=size)
        step = 0.63 * grad / (mass + 0.15) + 0.27 * (target - delta)
        delta[free] += step[free]
        delta = np.clip(delta, -0.36 * limit, 0.36 * limit)
        p = base + delta[:, None] * n
        if pairs:
            p[neg] = p[pos]
            p[neg, pairs.axis] *= -1
    return p


def protect_contacts(base, xyz, faces, pairs):
    """Rollback only the neighbourhoods that fold or collide, on both sides."""
    indices = faces.tolist()
    if pairs:
        mirror = np.arange(len(base))
        for a, b in pairs.pairs:
            mirror[a.index], mirror[b.index] = b.index, a.index
    for _ in range(4):
        q = xyz[faces]
        e = q - np.roll(q, 1, axis=1)
        cross = np.cross(e, np.roll(e, -1, axis=1))
        bad = ((cross * cross.sum(1, keepdims=True)).sum(2) <= 0).any(1)
        tree = BVHTree.FromPolygons(xyz.tolist(), indices)
        for a, b in tree.overlap(tree):
            if a < b and set(indices[a]).isdisjoint(indices[b]):
                bad[a] = bad[b] = True
        if not bad.any():
            break
        locked = np.zeros(len(base), bool)
        locked[faces[bad]] = True
        if pairs:
            locked |= locked[mirror]
        xyz[locked] = base[locked]
        near = np.unique(faces[locked[faces].any(1)])
        xyz[near] = 0.5 * (xyz[near] + base[near])
    return xyz
