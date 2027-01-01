# SPDX-License-Identifier: GPL-3.0-or-later
"""Dual graph of mesh faces. NumPy only, including connected components."""

from collections import deque

import numpy as np


def components(n, a, b):
    # Hook larger roots to smaller roots and compress each forest in parallel.
    labels = np.arange(n, dtype=np.int32)
    while len(a):
        u, v = labels[a], labels[b]
        np.minimum.at(labels, np.maximum(u, v), np.minimum(u, v))
        while True:
            p = labels[labels]
            if np.array_equal(labels, p):
                break
            labels = p
        keep = labels[a] != labels[b]
        a, b = a[keep], b[keep]
    return labels


def diffuse(values, a, b, steps):
    degree = 1 + np.bincount(a, minlength=len(values)) + np.bincount(b, minlength=len(values))
    for _ in range(steps):
        values = (
            values
            + np.bincount(a, values[b], minlength=len(values))
            + np.bincount(b, values[a], minlength=len(values))
        ) / degree
    return values


def spread(mask, a, b):
    grow = mask.copy()
    grow[a[mask[b]]] = True
    grow[b[mask[a]]] = True
    return grow


class Graph:
    def __init__(self, xyz, loops, lengths, materials, blocked, weld=True):
        self.n = len(lengths)
        self.lengths = lengths
        self.starts = starts = np.cumsum(lengths) - lengths
        self.face = face = np.repeat(np.arange(self.n, dtype=np.int32), lengths)
        if weld:
            unique, idx = np.unique(xyz, axis=0, return_inverse=True)
            self.vertex = idx.ravel()[loops].astype(np.int32)
        else:
            unique = xyz
            self.vertex = loops
        self.xyz = unique
        v = self.vertex
        end = np.roll(v, -1)
        end[starts + lengths - 1] = v[starts]
        keys = np.minimum(v, end).astype(np.int64) * len(xyz) + np.maximum(v, end)
        order = keys.argsort()
        k = keys[order]
        paired = k[1:] == k[:-1]
        valid = paired & ~np.r_[False, paired[:-1]] & ~np.r_[paired[1:], False]
        i, j = order[:-1][valid], order[1:][valid]
        take = (face[i] != face[j]) & ~blocked[i] & ~blocked[j]
        i, j = i[take], j[take]
        self.a = a = face[i]
        self.b = b = face[j]
        self.material = materials[a] != materials[b]
        origin = unique[v[starts]][face]
        normal = np.add.reduceat(np.cross(unique[v] - origin, unique[end] - origin), starts, axis=0)
        area = np.linalg.norm(normal, axis=1)
        self.area = area * 0.5
        normal /= np.maximum(area[:, None], 1e-30)
        self.angle = np.degrees(
            np.arccos(np.clip(np.einsum("ij,ij->i", normal[a], normal[b]), -1, 1))
        )
        # Log density reduces the influence of isolated slivers on a uniform grid.
        log = -np.log(np.maximum(area / lengths, 1e-30))
        self.log = diffuse(log, a, b, 4)
        lo, hi = np.percentile(self.log, [10, 95])
        self.heat = np.clip((self.log - lo) / max(np.log(2), hi - lo), 0, 1)
        self.contrast = abs(self.log[a] - self.log[b])

    def partition(self, threshold=0.68, angle=25, gap=3, materials=True):
        a, b = self.a, self.b
        hard = (self.angle >= angle) if angle < 180 else np.zeros(len(a), bool)
        if materials:
            hard |= self.material
        limits = hard.copy()
        barrier = np.zeros(self.n, bool)
        if threshold < 1:
            barrier = self.heat >= threshold
            edge = self.contrast > np.log(1.0 + 2.0 * threshold)
            hard |= edge
        # A narrow corridor between two ridges can leak into the next panel.
        if gap:
            barrier[a[hard]] = True
            barrier[b[hard]] = True
            for _ in range(gap - 1):
                barrier = spread(barrier, a, b)
        free = ~(barrier[a] | barrier[b] | hard)
        labels = components(self.n, a[free], b[free])
        counts = np.bincount(labels, minlength=self.n)
        minima = max(3, min(256, self.n // 1500)) if gap else 1
        core = ~barrier & (counts[labels] >= minima)
        if not core.any():
            core = ~barrier
        # An entire island behind a material cut, seam or fold can be
        # denser than the global threshold. Restore only fully dense panels.
        # A ridge embedded in a larger panel must still act as a barrier.
        if threshold < 1 and barrier.any():
            panel = components(self.n, a[~limits], b[~limits])
            sparse = np.bincount(panel[self.heat < threshold], minlength=self.n)
            dense = sparse[panel] == 0
            if dense.any():
                internal = dense[a] & dense[b] & ~hard
                fallback = components(self.n, a[internal], b[internal])
                labels[dense] = fallback[dense]
                core[dense] = True
        # Assign the dense border to the nearest surviving region. Work on
        # only unresolved links, excluding seams and material discontinuities.
        if not core.any():
            plain = (
                ~hard & (self.heat[a] < threshold) & (self.heat[b] < threshold)
                if threshold < 1
                else ~hard
            )
            return components(self.n, a[plain], b[plain]), np.ones(self.n, bool)
        if gap:
            # Filling the margin must respect the same crease and material
            # cuts as seed growth, including a flap narrower than the margin.
            a, b = a[~limits], b[~limits]
            for _ in range(128):
                keep = ~(core[a] & core[b])
                a, b = a[keep], b[keep]
                left = core[a] & ~core[b]
                right = core[b] & ~core[a]
                if not left.any() and not right.any():
                    break
                labels[b[left]] = labels[a[left]]
                labels[a[right]] = labels[b[right]]
                core[b[left]] = True
                core[a[right]] = True
            else:
                # Long dense hems can exceed the vectorized wave budget.
                # Finish by graph distance, visiting each residual link once.
                # The links have already been cut at protected boundaries.
                pending = ~(core[a] & core[b])
                adj = {}
                for i, j in zip(a[pending].tolist(), b[pending].tolist()):
                    adj.setdefault(i, []).append(j)
                    adj.setdefault(j, []).append(i)
                queue = deque(i for i in adj if core[i])
                while queue:
                    seed = queue.popleft()
                    for face in adj[seed]:
                        if not core[face]:
                            core[face] = True
                            labels[face] = labels[seed]
                            queue.append(face)
            # A whole panel may be inside the margin. Restore its fallback
            # components just as for a mesh with no core anywhere.
            if (~core).any():
                missing = ~core
                if threshold < 1:
                    missing &= self.heat < threshold
                a, b = self.a, self.b
                free = ~hard & missing[a] & missing[b]
                isolated = components(self.n, a[free], b[free])
                labels[missing] = isolated[missing]
                core[missing] = True
        return labels, core

    def enclosed(self, mask, percent=10, materials=True, angle=180):
        """Find complete islands of missed faces without crossing a protected edge."""
        a, b = self.a, self.b
        # A crease is an exposed side, just like a marked seam. Filtering
        # it here also prevents support from a neighbouring garment panel.
        keep = self.angle < angle if angle < 180 else np.ones(len(a), bool)
        if materials:
            keep &= ~self.material
        a, b = a[keep], b[keep]
        # Label both sides separately. A gap must have a selected neighbour
        # and a valid neighbour across every side of every face. Missing links
        # include open rims, non-manifold overlaps, hidden faces and marked seams.
        same = mask[a] == mask[b]
        group = components(self.n, a[same], b[same])
        degree = np.bincount(a, minlength=self.n) + np.bincount(b, minlength=self.n)
        exposed = np.zeros(self.n, bool)
        exposed[group[degree != self.lengths]] = True
        i, j = a[~same], b[~same]
        outside = group[np.where(mask[i], j, i)]
        inside = group[np.where(mask[i], i, j)]
        area = np.bincount(group, weights=self.area, minlength=self.n)
        # A closed shell has no intrinsic exterior. Limit each gap relative
        # to its bordering selection, never the area of another garment.
        support = np.zeros(self.n)
        np.maximum.at(support, outside, area[inside])
        fill = ~exposed & (support > 0) & (area > 0) & (area <= support * (percent / 100.0))
        added = ~mask & fill[group]
        return added, int(np.count_nonzero(fill))

    def region(self, seed, *params):
        labels, core = self.partition(*params)
        if not core[seed]:
            raise ValueError("Clic sul bordo denso. Scegli una zona più liscia o alza la soglia")
        return (labels == labels[seed]) & core
