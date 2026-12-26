# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
from mathutils.bvhtree import BVHTree


def fit(grid, head, bands, mirror, field=None):
    """Fit a symmetric nose patch, fixing every vertex of the joined rings.

    Rotation fit inspired by Sorkine & Alexa (2007). Uniform edge weights
    and bounded local steps replace the global solve. Original implementation.
    """
    base = grid.points()
    f = grid.faces
    r = np.linalg.norm(base[:, [0, 2]] - head.nose, axis=1) / head.width
    mask = (r < 0.40) & (base[:, 1] < head.nose_limit)
    mask[f[bands > 0]] = False
    mask &= mask[mirror]
    subset = f[mask[f].any(1)]
    if not 0 < len(subset) <= 4096:
        return base
    ids, loc = np.unique(subset, return_inverse=True)
    faces = loc.reshape(-1, 4)
    movable = mask[ids]
    rest = base[ids]
    normals = grid.normals()[ids]
    seams = rest[:, 0] == 0
    normals[seams, 0] = 0
    x = rest.copy()
    remap = np.searchsorted(ids, mirror[ids])
    if np.any(remap >= len(ids)) or not np.array_equal(ids[remap], mirror[ids]):
        return base
    a = faces.ravel()
    b = np.roll(faces, -1, 1).ravel()
    ref = rest[a] - rest[b]
    degree = np.bincount(a, minlength=len(ids))[:, None]
    length = np.full(len(ids), np.inf)
    np.minimum.at(length, a, np.linalg.norm(ref, axis=1))
    length = np.minimum(length, length[remap])
    samples = head.samples(head.nose, np.array((0.365, 0.365)) * head.width)
    tris = faces[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3)
    rows = grid.rows[:, mask[grid.rows[1]]]
    left, m, right = np.searchsorted(ids, rows)
    for _ in range(6):
        # SVD fit for the rotation of the one-ring, then one damped Jacobi step.
        cov = np.zeros((len(ids), 3, 3))
        np.add.at(cov, a, (x[a] - x[b])[:, :, None] * ref[:, None, :])
        u, _, vt = np.linalg.svd(cov)
        u[:, :, -1] *= np.linalg.det(u @ vt)[:, None]
        rotations = u @ vt
        target = x[b] + 0.5 * np.einsum("ijk,ik->ij", rotations[a] + rotations[b], ref)
        rigid = np.zeros_like(x)
        np.add.at(rigid, a, target - x[a])
        # Scatter closest-surface residuals to the three supporting vertices.
        tree = BVHTree.FromPolygons(x.tolist(), tris.tolist(), all_triangles=True)
        hits = [tree.find_nearest(t) for t in samples]
        q = np.array([hit[0][:] for hit in hits])
        tri = tris[[hit[2] for hit in hits]]
        p0, p1, p2 = x[tri].transpose(1, 0, 2)
        n = np.cross(p1 - p0, p2 - p0)
        n /= (n * n).sum(1, keepdims=True).clip(1e-22)
        s = (n * np.cross(q - p0, p2 - p0)).sum(1)
        t = (n * np.cross(p1 - p0, q - p0)).sum(1)
        weights = np.column_stack((1 - s - t, s, t)).clip(0, 1)
        err = samples - q
        weights[np.linalg.norm(err, axis=1) > length[tri].mean(1)] = 0
        mass = np.bincount(tri.ravel(), weights.ravel(), minlength=len(x))
        grad = np.zeros_like(x)
        np.add.at(
            grad, tri.ravel(), (weights[:, :, None] * err[:, None, :]).reshape(-1, 3)
        )
        delta = 0.72 * grad / (mass[:, None] + 0.15) + 0.32 * rigid / degree
        straight = np.zeros_like(x)
        np.add.at(straight, m, x[left] + x[right] - 2 * x[m])
        straight -= normals * (straight * normals).sum(1, keepdims=True)
        delta += 0.095 * straight
        if field is not None and field.controls is not None:
            # Direct the tangent redistribution toward overloaded cells.
            corners = x[faces]
            center = corners.mean(1)
            diag = np.cross(
                corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]
            )
            mass = np.linalg.norm(diag, axis=1) * (
                1 + field.cfg["gain"] * field.samples(x).max(1)[faces].mean(1)
            )
            logmass = np.log(mass.clip(1e-15))
            mean = np.bincount(a, np.repeat(logmass, 4)) / degree[:, 0]
            excess = (np.repeat(logmass, 4) - mean[a]).clip(-1.0, 1.0)
            pull = np.zeros_like(x)
            np.add.at(pull, a, excess[:, None] * (np.repeat(center, 4, axis=0) - x[a]))
            pull -= normals * (pull * normals).sum(1, keepdims=True)
            delta += 0.65 * pull / degree
        delta[~movable] = 0
        dx = x + delta - rest
        dx = 0.5 * (dx + dx[remap] * [-1, 1, 1])
        x = (
            rest
            + dx
            * np.minimum(1, 0.26 * length / np.linalg.norm(dx, axis=1).clip(1e-15))[
                :, None
            ]
        )
    base[ids] = x
    return base
