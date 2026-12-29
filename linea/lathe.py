# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a quad lattice from a verified chain of full circular cross sections."""

import numpy as np
from facial import disk
from weave import norm, dot, corners


def trace(p, t, axis):
    # Work in a right-handed local frame. A round bounding box is insufficient:
    # each non-polar section needs a complete edge cycle and full connecting strips.
    u, v, z = np.roll(p, 2 - axis, axis=1).T
    r = np.hypot(u, v)
    if np.max(r) < 1.0e-6 or abs(np.ptp(u) - np.ptp(v)) > 1.0e-5:
        return
    flat = np.column_stack((r, z))
    order = np.lexsort((r, np.rint(z / 2.0e-6)))
    cuts = np.r_[True, norm(np.diff(flat[order], axis=0)) > 4.0e-6]
    groups = np.empty(len(p), int)
    groups[order] = np.cumsum(cuts) - 1
    n = int(groups.max() + 1)
    if n * 6 > len(p) or n < 2:
        return
    # Reject UV splits, partial slices, non-uniform angles, decoration and cuts.
    count = np.bincount(groups)
    idx = order[cuts]
    ring = r[idx] > 1.0e-5
    if (count[ring] < 12).any() or (count[~ring] != 1).any():
        return
    if np.ptp(z) < 1.0e-6:
        return
    a = np.arctan2(v, u)
    sort = np.lexsort((a, groups))
    after = np.roll(sort, -1)
    last = count.cumsum() - 1
    after[last] = sort[last + 1 - count]
    delta = (a[after] - a[sort]) % (2 * np.pi)
    expected = 2 * np.pi / count[groups[sort]]
    if np.any((np.abs(delta / expected - 1) > 0.01) & ring[groups[sort]]):
        return
    coords = np.column_stack([np.bincount(groups, x) / count for x in (r, z)])
    if norm(flat - coords[groups]).max() > 4.0e-6:
        return
    # Check that every ring really bounds an unbroken band. Reject caps
    # whose triangles connect non-adjacent vertices at different levels.
    lo, hi = groups[t].min(1), groups[t].max(1)
    if np.any((groups[t] != lo[:, None]) & (groups[t] != hi[:, None])):
        return
    edge = t.ravel()
    other = np.roll(t, -1, 1).ravel()
    keys = np.minimum(edge, other) * np.int64(len(p)) + np.maximum(edge, other)
    unique, counts = np.unique(keys, return_counts=True)
    if counts.max() > 2:
        return
    rim = unique[counts == 1]
    circular = ring[groups[sort]]
    around = (np.minimum(sort, after) * np.int64(len(p)) + np.maximum(sort, after))[
        circular
    ]
    if not np.isin(around, unique).all() or not np.isin(rim, around).all():
        return
    links = [[] for _ in range(n)]
    solid = np.zeros(n, bool)
    arcs, qty = np.unique(np.column_stack((lo, hi)), axis=0, return_counts=True)
    for (i, j), m in zip(arcs, qty):
        if i == j:
            if m != count[i] - 2:
                return
            solid[i] = True
        else:
            if m != count[i] * ring[i] + count[j] * ring[j]:
                return
            links[i].append(j)
            links[j].append(i)
    ends = [i for i, line in enumerate(links) if len(line) == 1]
    if any(len(line) not in (1, 2) for line in links) or len(ends) not in (0, 2):
        return
    cyclic = not ends
    path = [ends[0] if ends else 0]
    seen = set(path)
    while len(path) < n:
        nxt = next((k for k in links[path[-1]] if k not in seen), None)
        if nxt is None:
            return
        path.append(nxt)
        seen.add(nxt)
    if any(solid[i] or not ring[i] for i in (path if cyclic else path[1:-1])):
        return
    line = coords[path]
    if cyclic:
        if len(rim):
            return
        line = np.vstack((line, line[0]))
    else:
        if len(rim) != sum(count[i] for i in ends if ring[i] and not solid[i]):
            return
        if solid[path[0]]:
            line = np.vstack(([0, line[0, 1]], line))
        if solid[path[-1]]:
            line = np.vstack((line, [0, line[-1, 1]]))
    # Positive signed volume for closed surfaces, positive radial normals
    # on an open cylinder.
    if np.sum((line[:-1, 0] + line[1:, 0]) ** 2 * np.diff(line[:, 1])) < 0:
        line = line[::-1]
    return line, cyclic


def knots(line, n):
    # Progressive chord refinement. Preserve sharp turns before dividing
    # long, almost straight intervals. Work with arc length, not just height.
    radius = line[:, 0].max()
    size = (line[1:, 0] + line[:-1, 0]) * 0.5
    scale = (radius / size.clip(0.15 * radius)) ** 0.78
    arc = np.r_[0, (norm(np.diff(line, axis=0)) * scale).cumsum()]

    def at(s):
        return np.array([np.interp(s, arc, x) for x in line.T]).T

    target = arc[-1] / n
    import heapq

    queue = []

    def add(a, b):
        x, y = at(a), at(b)
        s = arc[(arc > a + target * 0.16) & (arc < b - target * 0.16)]
        deviation = 0
        split = 0.5 * (a + b)
        if len(s):
            d = at(s) - x
            u = y - x
            err = norm(d - np.clip(d @ u / max(1.0e-18, u @ u), 0, 1)[:, None] * u)
            k = err.argmax()
            deviation = err[k]
            if deviation > max(0.004 * (b - a), 0.015 * target):
                split = s[k]
        heapq.heappush(queue, (-max(b - a, 27 * deviation), a, b, split))

    add(0, arc[-1])
    while len(queue) < n:
        _, a, b, c = heapq.heappop(queue)
        add(a, c)
        add(c, b)
    return at(sorted([item[1] for item in queue] + [arc[-1]]))


def build(line, cyclic, target, axis):
    caps = [i for i in (0, -1) if not cyclic and line[i, 0] < 1.0e-5]
    length = norm(np.diff(line, axis=0)).sum()
    radius = line[:, 0].max()
    # Reserve a small disk at the poles. A single high-valence fan would
    # interrupt every meridian. A rectangular Coons grid leaves four corners.
    ends = {}
    for i in caps:
        a = line if i == 0 else line[::-1]
        stop = np.flatnonzero(np.diff(a[:, 0]) <= 1.0e-7)
        j = stop[0] if len(stop) else len(a) - 1
        if not j:
            raise ValueError("Profilo rientrante al polo")
        ends[i] = a[: j + 1]
        cut = min(0.32 * radius, 0.76 * a[j, 0])
        point = [cut, np.interp(cut, a[: j + 1, 0], a[: j + 1, 1])]
        b = np.vstack((point, a[np.flatnonzero(a[:, 0] > cut)[0] :]))
        line = b if i == 0 else b[::-1]
    length = norm(np.diff(line, axis=0)).sum()
    if length <= 0:
        raise ValueError("Profilo vuoto")
    best = None
    for m in range(8, min(512, target // 3) + 1, 8):
        rows = round((target - len(caps) * (m // 4) ** 2) / m)
        if rows < (8 if cyclic else 2) or rows > 2048:
            continue
        real = m * rows + len(caps) * (m // 4) ** 2
        err = abs(real / target - 1)
        if err > 0.12:
            continue
        aspect = 2 * np.pi * radius * 0.50 / m / (length / rows)
        cost = abs(np.log(aspect)) + 5 * err
        if best is None or cost < best[0]:
            best = cost, m, rows
    if best is None:
        raise ValueError("Budget insufficiente")
    _, m, rows = best
    profile = knots(line, rows)
    if cyclic:
        profile = profile[:-1]
    theta = np.arange(m) * 2 * np.pi / m - np.pi / 2
    circle = np.stack((np.cos(theta), np.sin(theta)), axis=1)
    circle[np.abs(circle) < 1.0e-12] = 0
    xyz = np.empty((len(profile), m, 3))
    xyz[:, :, :2] = profile[:, 0, None, None] * circle
    xyz[:, :, 2] = profile[:, 1, None]
    p = xyz.reshape(-1, 3)
    ids = np.arange(len(p)).reshape(-1, m)
    after = np.roll(ids, -1, 1)
    q = np.stack((ids, after, np.roll(after, -1, 0), np.roll(ids, -1, 0)), axis=2)[
        :rows
    ].reshape(-1, 4)
    for i in caps:
        ring = ids[i]
        interior, faces = disk(ring, p[ring, :2], m // 4, m // 4)
        faces = np.where(faces > ring[-1], faces + len(p) - 1 - ring[-1], faces)
        p = np.vstack(
            (p, np.column_stack((interior, np.interp(norm(interior), *ends[i].T))))
        )
        q = np.vstack((q, faces if i == -1 else faces[:, ::-1]))
    p = np.roll(p, axis - 2, axis=1)
    return p, q, m, rows


def solve(p, t, target, mirror):
    for axis in (2, 1, 0):
        if mirror == axis:
            continue
        profile = trace(p, t, axis)
        if profile is not None:
            v, f, m, n = build(*profile, target, axis)
            turns, d = corners(v, f)
            if (dot(turns, turns.sum(axis=1)[:, None]) <= 0).any():
                continue
            if (d.max(1) / d.min(1) > 6).mean() > 0.04:
                continue
            return v, f, m, n
