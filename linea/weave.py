# SPDX-License-Identifier: GPL-3.0-or-later
"""Coarse-to-fine quad fitting. All distances are in units of the source diagonal."""

import numpy as np
from mathutils.bvhtree import BVHTree


def norm(v):
    return np.sqrt(np.einsum("...i,...i->...", v, v))


def unit(v):
    return v / norm(v).clip(1e-14)[..., None]


def dot(x, y):
    return np.einsum("...i,...i->...", x, y)


def tangent(v, n):
    return v - n * dot(v, n)[..., None]


def bounded(d, r):
    return d * np.minimum(1, r / norm(d).clip(1e-15))[:, None]


def gather(idx, values, n):
    return np.column_stack([np.bincount(idx, v, minlength=n) for v in values.T])


def corners(p, q):
    b = p[q]
    e = b - np.roll(b, 1, 1)
    return np.cross(e, np.roll(e, -1, 1)), norm(e)


class Net:
    def __init__(self, p, q, axis=-1):
        self.q = q
        self.n = n = len(p)
        self.axis = axis
        if axis >= 0:
            # One side drives its partner even after reprojection.
            ids = {tuple(x): i for i, x in enumerate(p)}
            other = p.copy()
            other[:, axis] *= -1
            if len(ids) != n:
                raise ValueError("Punti sovrapposti")
            self.twin = np.array([ids.get(tuple(x), -1) for x in other])
            if (self.twin < 0).any():
                raise ValueError("Corrispondenza speculare incompleta")
            self.neg = p[:, axis] < 0
            self.mid = p[:, axis] == 0
        self.i = i = q.ravel()
        j = np.roll(q, -1, 1).ravel()
        edge, inverse, count = np.unique(
            np.minimum(i, j) * np.int64(n) + np.maximum(i, j),
            return_inverse=True,
            return_counts=True,
        )
        self.a = a = edge // n
        self.b = b = edge % n
        self.eid = inverse.ravel().reshape(-1, 4)
        self.links = count
        self.rim = np.zeros(n, bool)
        self.rim[a[count == 1]] = True
        self.rim[b[count == 1]] = True
        self.degree = np.bincount(i, minlength=n)
        # Walk the face across each edge. At a four-valent vertex the two
        # remaining sides continue one another, irrespective of angle.
        order = np.argsort(inverse.ravel())
        two = order[(count.cumsum() - count)[count == 2]]
        idx = order[np.searchsorted(inverse.ravel()[order], inverse.ravel()[two]) + 1]
        prev = np.roll(q, 1, 1).ravel()
        far = np.roll(q, -2, 1).ravel()
        left, m, right = (
            np.r_[prev[two], prev[idx]],
            np.r_[i[two], i[idx]],
            np.r_[far[idx], far[two]],
        )
        ok = (self.degree[m] == 4) & ~self.rim[m] & (left < right)
        self.rows = left[ok], m[ok], right[ok]
        self.scale = np.full(n, np.inf)
        length = norm(p[a] - p[b])
        np.minimum.at(self.scale, a, length)
        np.minimum.at(self.scale, b, length)
        if not np.isfinite(self.scale).all() or self.scale.min() < 1.0e-10:
            raise ValueError("Spigolo degenere")

    def sync(self, p):
        if self.axis >= 0:
            p[self.mid, self.axis] = 0
            pos = self.twin[self.neg]
            p[pos, self.axis] = np.maximum(p[pos, self.axis], 0.04 * self.scale[pos])
            p[self.neg] = p[pos]
            p[self.neg, self.axis] *= -1
        return p

    def normals(self, p):
        v = p[self.q]
        d = np.cross(v[:, 2] - v[:, 0], v[:, 3] - v[:, 1])
        return unit(gather(self.i, d.repeat(4, axis=0), self.n))

    def divide(self, p):
        # Shared edge/face points create uninterrupted rows. Keep original
        # boundary segments and never split one face without its neighbour.
        q, i, n = self.q, self.i, self.n
        face = p[q].mean(1)
        mid = (p[self.a] + p[self.b]) * 0.5
        e = self.eid
        avg = gather(e.ravel(), face.repeat(4, axis=0), len(mid)) / self.links[:, None]
        edge = np.where(self.links[:, None] == 2, (avg + mid) * 0.5, mid)
        k = self.degree[:, None].clip(1)
        centers = gather(i, face.repeat(4, axis=0), n) / k
        sides = gather(i, mid[e.ravel()], n) / k
        points = p + (centers + 2 * sides - 3 * p) / k
        points[self.rim] = p[self.rim]
        points = self.sync(points)
        if self.axis >= 0:
            # Mirror by incidence, avoiding roundoff from reversed face order.
            lookup = {tuple(c): j for j, c in enumerate(np.sort(q, axis=1))}
            twins = np.array([lookup[tuple(c)] for c in np.sort(self.twin[q], axis=1)])
            neg = face[:, self.axis] < 0
            face[neg] = face[twins[neg]]
            face[neg, self.axis] *= -1
            u, v = self.twin[self.a], self.twin[self.b]
            mirrored = np.minimum(u, v) * np.int64(n) + np.maximum(u, v)
            other = np.searchsorted(self.a * n + self.b, mirrored)
            neg = edge[:, self.axis] < 0
            edge[neg] = edge[other[neg]]
            edge[neg, self.axis] *= -1
            edge[other == np.arange(len(edge)), self.axis] = 0
        v = np.vstack((points, edge, face))
        rings = np.stack(
            [
                q,
                e + n,
                np.repeat(np.arange(len(q))[:, None] + n + len(edge), 4, axis=1),
                np.roll(e, 1, 1) + n,
            ],
            axis=2,
        )
        faces = rings.reshape(-1, 4)
        linear = np.vstack((p, mid, face))
        child = Net(linear, faces, self.axis)
        return child.safe(linear, v), faces

    def distribute(self, p, samples):
        # Estimate local sculpt sampling at the scale of a cell, then diffuse
        # along edges only. Avoid coupling nearby but disconnected surfaces.
        tree = BVHTree.FromPolygons(p.tolist(), self.q.tolist())
        ids = [
            tree.find_nearest(t)[2] for t in samples[:: max(1, len(samples) // 100000)]
        ]
        a, b = self.a, self.b
        mass = np.bincount(self.q[ids].ravel(), minlength=len(p)) / self.degree
        if self.axis >= 0:
            mass[self.neg] = mass[self.twin[self.neg]]
        n = self.normals(p)
        bend = norm(n[a] - n[b])

        def avg(x, y):
            return (
                np.bincount(a, x, minlength=self.n)
                + np.bincount(b, y, minlength=self.n)
            ) / self.degree

        weight = (mass / mass.mean()).clip(0.15, 8) * (1 + 4 * avg(bend, bend))
        for _ in range(3):
            weight = 0.5 * weight + 0.5 * avg(weight[b], weight[a])
        return (weight / weight.mean()).clip(0.35, 7) ** 0.6

    def smooth(self, p, steps, samples=None, finish=False):
        l, m, r = self.rows
        x = p.copy()
        q = self.q
        scale = self.scale
        # Edge sizing in the normal field. Concentrate rows in bends.
        h, k = self.a, self.b
        normals = self.normals(p)
        curvature = norm(normals[h] - normals[k]).clip(0, 1.15)
        density = np.sqrt(1 + 8 * curvature**2)
        pressure = self.distribute(p, samples) if samples is not None else None
        for step in range(steps):
            n = self.normals(x)
            left, right = (tangent(x[a] - x[m], n[m]) for a in (l, r))
            u, w = unit(left), unit(right)
            span = unit(w - u)
            cross = (w + u) * scale[m, None]
            if finish:
                # Give the longest tail of kinks extra weight without
                # changing the topological pair at a regular vertex.
                cross *= (0.86 + 0.44 * np.minimum(norm(w + u) / 0.14, 1))[:, None]
            # Project the turn residual onto each neighbouring tangent
            # plane. Penalize unequal row intervals separately.
            move = gather(
                m,
                (0.161 if finish else 0.145) * cross
                + 0.095 * span * (norm(right) - norm(left))[:, None],
                self.n,
            )
            move -= 0.042 * (gather(l, cross, self.n) + gather(r, cross, self.n))
            # Diagonal targets fit the closest square in each face plane.
            cell = x[q]
            a, b = cell[:, 2] - cell[:, 0], cell[:, 3] - cell[:, 1]
            axis = unit(np.cross(a, b))
            err = (a + np.cross(axis, b)) * 0.25
            rot = np.cross(axis, err)
            move += (
                0.20
                * gather(
                    self.i,
                    np.stack((err, -rot, -err, rot), axis=1).reshape(-1, 3),
                    self.n,
                )
                / self.degree[:, None]
            )
            pull = (x[k] - x[h]) * (density - 1)[:, None]
            # Extra tension only on edges at risk of pinching.
            lengths = norm(x[h] - x[k])
            average = (
                np.bincount(h, lengths, minlength=self.n)
                + np.bincount(k, lengths, minlength=self.n)
            ) / np.maximum(1, self.degree * 1.0)
            relative = lengths / np.maximum(1.0e-10, (average[h] + average[k]) * 0.5)
            tension = ((relative - relative.clip(0.78, 1.30)) / relative.clip(0.3))[
                :, None
            ] * (x[k] - x[h])
            move += (0.085 if finish else 0.225) * (
                gather(h, tension, self.n) - gather(k, tension, self.n)
            )
            move += (0.006 if finish else 0.068) * (
                gather(h, pull, self.n) - gather(k, pull, self.n)
            )
            if pressure is not None:
                wave = (pressure[k] - pressure[h]) / (pressure[k] + pressure[h])
                drag = (x[k] - x[h]) * wave[:, None]
                move += 0.115 * (gather(h, drag, self.n) + gather(k, drag, self.n))
            move = tangent(move - 0.012 * (x - p), n)
            move[self.rim] = 0
            x = self.sync(p + bounded(x - p + move, 0.58 * scale))
        return x

    def safe(self, p, trial):
        q = self.q
        old, l = corners(p, q)
        n = unit(old.sum(1))
        old_sine = dot(old, n[:, None]) / (l * np.roll(l, -1, 1)).clip(1e-16)
        f = q.tolist()
        delta = trial - p
        for _ in range(16):
            x = self.sync(p + delta)
            turns, d = corners(x, q)
            signed = dot(turns, n[:, None])
            bad = (
                signed < np.minimum(0.27, 0.75 * old_sine) * d * np.roll(d, -1, 1)
            ).any(1)
            bad |= (dot(turns, turns.sum(1)[:, None]) <= 0).any(1)
            if not bad.any():
                tree = BVHTree.FromPolygons(x.tolist(), f)
                for i, j in tree.overlap(tree):
                    if i < j and set(f[i]).isdisjoint(f[j]):
                        bad[i] = bad[j] = True
            if not bad.any():
                return x
            ids = np.unique(q[bad])
            if _ >= 5:
                ids = np.unique(q[np.isin(q, ids).any(1)])
            if self.axis >= 0:
                ids = np.unique(np.r_[ids, self.twin[ids]])
            delta[ids] *= 0.5 if _ < 5 else 0
        return p

    def conform(self, p, tree, samples, steps=4):
        # Bidirectional surface fit. Sample the source even where no output
        # vertex lands on a small convex feature. Accumulate in the normal
        # direction of each corner to retain the spacing of the rows.
        q = self.q
        tri = q[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3)
        tris = tri.tolist()
        x = p.copy()
        n = self.normals(p)
        radius = self.scale
        if self.axis >= 0:
            samples = samples[samples[:, self.axis] >= 0]
        samples = samples[:: max(1, (len(samples) + 89999) // 90000)]
        anchor = np.array([tree.find_nearest(t)[0][:] for t in p])
        for step in range(steps):
            output = BVHTree.FromPolygons(x.tolist(), tris, all_triangles=True)
            hits = [output.find_nearest(s) for s in samples]
            t = tri[[h[2] for h in hits]]
            pos = np.array([h[0][:] for h in hits])
            a, b, c = x[t].transpose(1, 0, 2)
            normal = np.cross(b - a, c - a)
            normal /= dot(normal, normal).clip(1e-22)[:, None]
            u = dot(normal, np.cross(pos - a, c - a))
            v = dot(normal, np.cross(b - a, pos - a))
            weights = np.column_stack((1 - u - v, u, v)).clip(0, 1)
            err = samples - pos
            weights[norm(err) > 1.25 * radius[t].mean(1)] = 0
            h = dot(n[t], err[:, None, :])
            total = np.bincount(t.ravel(), weights.ravel(), minlength=len(x))
            grad = np.bincount(t.ravel(), (weights * h).ravel(), minlength=len(x))
            move = 0.76 * grad / (total + 0.15) + 0.22 * dot(anchor - x, n)
            move[self.rim] = 0
            x = self.sync(p + bounded(x - p + move[:, None] * n, 0.72 * radius))
        return x
