# SPDX-License-Identifier: GPL-3.0-or-later
"""Replace only single-valued, disk-like facial regions with structured annuli."""

import numpy as np
from mathutils.bvhtree import BVHTree
import facial
from weave import corners, dot, norm


class Features:
    def __init__(self, tree, points):
        self.tree = tree
        self.points = points
        self.near = points[:, 1].min() - 1
        self.mouth = None
        try:
            head = facial.Head(
                tree,
                points,
                dict(
                    eye_spacing=0.095,
                    eye_height=0.734,
                    lip_height=0.565,
                    lip_curve=0.06,
                ),
            )
            if not head.socket:
                raise ValueError("Orbite incerte")
            self.width = head.width
            self.eye = np.array(head.eye) + self.width * np.array([0.055, 0.012])
            self.limit = head.limit
            self.bend = head.bend
            self.mouth = np.array(head.lips)
            self.nose = np.array(head.nose)
        except ValueError:
            # A separate skull can have a recessed nasal opening. Look for
            # two enclosed depressions, not a protruding nose or a mouth.
            w, d, h = np.ptp(points, axis=0)
            if not 0.56 * h < w < 1.38 * h or not 0.42 * h < d < 1.5 * h:
                raise
            self.width = w * 0.5
            top = points[:, 2].max()
            heights = top - h * np.linspace(0.30, 0.60, 41)
            x = np.linspace(0.23, 0.54, 9)
            depth = np.array(
                [
                    [[self.y(sign * self.width * i, j) for i in x] for j in heights]
                    for sign in (-1, 1)
                ]
            )
            peaks = depth.mean(2).argmax(1)
            if np.ptp(peaks) > 4 or min(peaks) < 6 or max(peaks) > 34:
                raise ValueError("Orbite non allineate")
            z = heights[round(peaks.mean())]
            self.eye = np.array([0.38 * self.width, z])
            self.limit = points[:, 1].min() + 0.65 * d
            self.bend = 0
        # Both sockets need depth evidence on the original. Reject masks
        # that would project through a hole to the back of the head.
        for sign in (1, -1):
            x, z = self.eye * [sign, 1]
            y = self.y(x, z)
            top = self.y(x, z + 0.20 * self.width)
            bottom = self.y(x, z - 0.19 * self.width)
            if y >= self.limit or y - 0.5 * (top + bottom) < 0.012 * self.width:
                raise ValueError("Orbite non riconosciute")
            if self.mouth is None and (
                y - max(self.y(x + u * self.width, z) for u in (-0.26, 0.26))
                < 0.035 * self.width
            ):
                raise ValueError("Orbite aperte")

    def y(self, x, z):
        hit = self.tree.ray_cast((x, self.near, z), (0, 1, 0))[0]
        if hit is None:
            raise ValueError("Contorno non campionabile")
        return hit.y


def fit_depth(x, faces, points, fixed):
    # A damped least-squares fit restricted to depth. No tangential sliding
    # across an eye or lip. Use all three barycentric weights at each sample.
    tri = faces[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3)
    anchor = x.copy()
    for _ in range(10):
        tree = BVHTree.FromPolygons(x.tolist(), tri.tolist(), all_triangles=True)
        hits = [tree.find_nearest(t) for t in points]
        pos = np.array([h[0][:] for h in hits])
        ids = tri[[h[2] for h in hits]]
        a, b, c = x[ids].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        n /= dot(n, n).clip(1.0e-19)[:, None]
        u = dot(n, np.cross(pos - a, c - a))
        v = dot(n, np.cross(b - a, pos - a))
        weights = np.stack((1 - u - v, u, v), axis=1).clip(0, 1)
        mass = np.bincount(ids.ravel(), weights.ravel(), minlength=len(x))
        step = np.bincount(
            ids.ravel(),
            (weights * (points[:, 1] - pos[:, 1])[:, None]).ravel(),
            minlength=len(x),
        )
        x[fixed:, 1] += (0.72 * step / (mass + 0.1) + 0.055 * (anchor[:, 1] - x[:, 1]))[
            fixed:
        ]


def rings(p, q, head, center, extent, lip, paired):
    rx, rz = extent
    c = p[q].mean(1)
    bend = head.bend if lip else 0

    def arc(x):
        return bend * np.minimum((x / (0.75 * rx)) ** 2, 1)

    local = c[:, [0, 2]] - center
    local[:, 1] -= arc(local[:, 0])
    radius = norm(local / extent)
    front = c[:, 1] < head.limit
    sel = (radius < 1) & front
    if not 10 <= sel.sum() <= 1800:
        raise ValueError("Densità insufficiente")
    sel = facial.regularize(q, sel, radius, front, paired, p)
    rim = facial.border(q[sel])
    if rim is None:
        raise ValueError("Contorno non semplice")
    n = len(rim)
    origin = p[rim][:, [0, 2]] - center
    if not lip and (p[rim, 0] * np.sign(center[0]) <= 0).any():
        raise ValueError("Orbite sovrapposte")
    if paired:
        k = np.argmin(np.where(p[rim, 0] == 0, origin[:, 1], np.inf))
        if (p[rim, 0] == 0).sum() != 2 or p[rim[(k + n // 2) % n], 0] != 0:
            raise ValueError("Raccordo labiale")
    else:
        k = norm(origin - [0, -rz]).argmin()
    rim = np.roll(rim, -k)
    outer = np.roll(origin, -k, axis=0)
    outer[:, 1] -= arc(outer[:, 0])
    smooth = outer.copy()
    for _ in range(2):
        smooth = 0.5 * smooth + 0.25 * (np.roll(smooth, 1, 0) + np.roll(smooth, -1, 0))
    outer = 0.15 * outer + 0.85 * smooth
    ideal = facial.ellipse(n, rx, rz)
    inner = facial.ellipse(
        n, rx * (0.71 if lip else 0.56), rz * (0.25 if lip else 0.38)
    )
    w = round((0.39 if lip else 0.31) * n / 2) * 2
    h = n // 2 - w
    if h < 2:
        w -= 2
        h += 2
    for j in (w // 2, w // 2 + h, -w // 2, -w // 2 - h):
        a, b, c = inner[j - 1], inner[j], inner[(j + 1) % n]
        normal = np.array([c[1] - a[1], a[0] - c[0]])
        length = np.linalg.norm(normal)
        normal /= length
        inner[j] += max(0.0, 0.07 * length - normal @ (b - 0.5 * (a + c))) * normal
    count = min(9, max(3, round(n / 10)))
    strips = [outer]
    faces = []
    prev = np.arange(n)
    for i in range(1, count + 1):
        a = i / count
        strips.append(outer * (1 - a) + inner * a + (ideal - outer) * a * (1 - a) * 0.8)
        row = prev + n
        faces.append(np.stack((prev, np.roll(prev, -1), np.roll(row, -1), row), axis=1))
        prev = row
    inside, cap = facial.disk(prev, inner, w, h)
    coords = np.concatenate(strips + [inside])
    coords[:, 1] += arc(coords[:, 0])
    coords += center
    x = np.array([[a, head.y(a, b), b] for a, b in coords])
    x[:n, 1] = 0.4 * p[rim, 1] + 0.6 * x[:n, 1]
    faces = np.vstack(faces + [cap])
    source = head.points
    use = (norm((source[:, [0, 2]] - center) / extent) < 0.86) & (
        source[:, 1] < head.limit
    )
    if use.sum() < 24:
        raise ValueError("Pochi campioni")
    points = source[use]
    fit_depth(x, faces, points[:: max(1, len(points) // 2400)], n)
    if paired:
        # The cap and bands have an exact combinatorial reflection.
        twins = np.arange(len(x))
        twins[: (count + 1) * n] = np.concatenate(
            [i * n + (-np.arange(n)) % n for i in range(count + 1)]
        )
        twins[(count + 1) * n :] = (
            twins[(count + 1) * n :].reshape(h - 1, w - 1)[:, ::-1].ravel()
        )
        x = 0.5 * (x + x[twins] * [-1, 1, 1])
    link = np.r_[rim, np.arange(len(p), len(p) + len(x) - n)]
    v = p.copy()
    v[rim] = x[:n]
    return np.vstack((v, x[n:])), np.vstack((q[~sel], link[faces])), n, count, sel


def error(tree, samples):
    d = np.array([tree.find_nearest(a)[3] for a in samples])
    return np.array([np.sqrt(np.mean(d * d)), np.percentile(d, 95), max(d)])


def attempt(p, q, head, center, lip, symmetric):
    extent = np.array([0.51, 0.18] if lip else [0.255, 0.189]) * head.width
    s = head.points
    region = norm((s[:, [0, 2]] - center) / extent)
    near = (region < 1.32) & (s[:, 1] < head.limit)
    local = s[near]
    local = local[:: max(1, len(local) // 3600)]
    if len(local) < 40:
        return

    def neighbourhood(x, f):
        mask = (norm((x[:, [0, 2]] - center) / extent) < 1.9) & (x[:, 1] < head.limit)
        return f[mask[f].any(1)]

    old = error(BVHTree.FromPolygons(p.tolist(), neighbourhood(p, q).tolist()), local)
    best = None
    for size in [1.0, 0.92, 0.84, 1.08] if lip else [0.83, 0.91, 1.0, 1.14, 0.96, 0.87]:
        try:
            x, f, n, count, sel = rings(
                p, q, head, center, extent * size, lip, lip and symmetric
            )
            sub = neighbourhood(x, f)
            if not lip:
                front = (norm((x[:, [0, 2]] - center) / extent) < 1.28) & (
                    x[:, 1] < head.limit
                )
                movable = front.copy()
                if symmetric:
                    movable[x[:, 0] <= 0] = False
                ids, inv = np.unique(sub, return_inverse=True)
                order = np.argsort(movable[ids])
                indices = ids[order]
                mesh = np.argsort(order)[inv.reshape(-1, 4)]
                small = x[indices].copy()
                fit_depth(small, mesh, local, np.count_nonzero(~movable[indices]))
                x[indices] = small
            turns, length = corners(x, sub)
            if (dot(turns, turns.sum(1)[:, None]) <= 0).any():
                continue
            val = np.bincount(f.ravel())
            if np.any(
                (val > 5)
                & (
                    val
                    > np.pad(
                        np.bincount(q.ravel(), minlength=len(p)), (0, len(x) - len(p))
                    )
                )
            ):
                continue
            aspect = length.max(1) / length.min(1)
            now = error(BVHTree.FromPolygons(x.tolist(), sub.tolist()), local)
            score = now / np.maximum(old, 1.0e-9)
            if (
                score[0] >= 0.998
                or score[1] > 1.05
                or score[2] > 1.15
                or aspect.max() > 6
            ):
                continue
            cost = score @ [1, 0.3, 0.1] + 0.017 * sum(aspect > 3) + 0.0005 * len(sub)
            if best is None or cost < best[0]:
                best = cost, x, f, n, count, sel
        except ValueError:
            continue
    return best


def patch(p, q, head, center, lip, symmetric):
    found = attempt(p, q, head, center, lip, symmetric)
    if found is None:
        raise ValueError("Nessuna fascia più precisa")
    _, x, f, n, count, sel = found
    start = len(p)
    # Interior rings are real edge loops. The seam and the four turning
    # points of the central grid are deliberately not marked.
    loops = list(np.arange(start, start + (count - 1) * n).reshape(-1, n))
    if symmetric and not lip:
        mirror = facial.mirror_indices(p)
        pos = np.flatnonzero(p[:, 0] > 0)
        x[mirror[pos]] = x[pos] * [-1, 1, 1]
        other = {tuple(sorted(face)) for face in mirror[q[sel]]}
        mask = np.array([tuple(sorted(face)) in other for face in q])
        if (sel & mask).any() or sel.sum() != mask.sum():
            raise ValueError("Orbite incompatibili")
        extra = f[len(q) - sel.sum() :]
        twins = np.r_[mirror, np.arange(len(x), 2 * len(x) - start)]
        f = np.vstack([q[~(sel | mask)], extra, twins[extra[:, ::-1]]])
        x = np.vstack((x, x[start:] * [-1, 1, 1]))
        loops = loops + [twins[line] for line in loops]
    return x, f, loops


def apply(p, q, tree, samples, axis, target, check):
    head = Features(tree, samples)
    sym = axis == 0
    x, f, rows = patch(p, q, head, head.eye, False, sym)
    if not sym:
        x, f, left = patch(x, f, head, head.eye * [-1, 1], False, False)
        rows += left
    if head.mouth is not None:
        try:
            x, f, mouth = patch(x, f, head, head.mouth, True, sym)
            rows += mouth
        except ValueError:
            pass
    if len(f) > 1.2 * target:
        raise ValueError("Troppi quad")
    used, idx = np.unique(f, return_inverse=True)
    links = np.full(len(x), -1, dtype=int)
    links[used] = np.arange(len(used))
    x = x[used]
    f = idx.reshape(-1, 4)
    check(x, f)
    # Verify both rings and the seam on the compact, final graph.
    if sym:
        mirror = facial.mirror_indices(x)
        if set(map(tuple, np.sort(f, axis=1))) != set(
            map(tuple, np.sort(mirror[f], axis=1))
        ):
            raise ValueError("Cucitura incompleta")
    rows = [links[line] for line in rows]
    polished = polish(x, f, rows, axis, tree, samples)
    try:
        fidelity(head, p, q, polished, f)
        check(polished, f)
        x = polished
    except ValueError:
        fidelity(head, p, q, x, f)
    return x, f, rows


def polish(x, f, loops, axis, tree, samples):
    # Taper the correction out across neighbouring cells, leaving the
    # remainder of the mesh untouched. Each side is fitted independently
    # in free mode. Never let the underlying rings slide away entirely.
    from weave import Net

    net = Net(x, f, axis)
    ids = np.unique(np.concatenate(loops))
    weight = np.zeros(len(x))
    weight[ids] = 1
    for i in range(4):
        other = np.unique(f[(weight[f] > 0).any(1)])
        weight[other] = np.maximum(weight[other], 1 - i * 0.22)
    weight[ids] = 0.52
    a = net.safe(x, x + (net.smooth(x, 10, finish=True) - x) * weight[:, None])
    b = net.safe(a, a + (net.conform(a, tree, samples, 2) - a) * (weight > 0)[:, None])
    return net.safe(x, x + 0.76 * (b - x))


def fidelity(head, p, q, x, f):
    # Re-check all affected regions *after* joining and compacting the
    # graph. In X mode include the mirrored side, not just the fitted side.
    old = BVHTree.FromPolygons(p.tolist(), q.tolist())
    new = BVHTree.FromPolygons(x.tolist(), f.tolist())
    s = head.points
    zones = [(head.eye * sign, (0.31, 0.23)) for sign in ([1, 1], [-1, 1])]
    if head.mouth is not None:
        zones.extend([(head.mouth, (0.52, 0.19)), (head.nose, (0.22, 0.22))])
    for center, r in zones:
        mask = norm((s[:, [0, 2]] - center) / r) < head.width
        local = s[mask & (s[:, 1] < head.limit)]
        if len(local) < 24:
            raise ValueError("Campioni insufficienti")
        local = local[:: max(1, len(local) // 3600)]
        before = error(old, local)
        after = error(new, local)
        if (after > before * [1.04, 1.12, 1.20] + 1.0e-6).any():
            raise ValueError("Aderenza locale peggiorata")
