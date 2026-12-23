# SPDX-License-Identifier: GPL-3.0-or-later
"""Build concentric facial strips inside existing all-quad disk boundaries."""

import numpy as np


def border(faces):
    edges = set()
    for a, b in zip(faces.ravel(), np.roll(faces, -1, axis=1).ravel()):
        if (b, a) in edges:
            edges.remove((b, a))
        else:
            edges.add((a, b))
    n = len(edges)
    if (
        n < 12
        or n > 160
        or n % 2
        or len(set(faces.ravel())) - (4 * len(faces) + n) // 2 + len(faces) != 1
    ):
        return None
    next_id = dict(edges)
    if len(next_id) != n:
        return None
    loop = [min(next_id)]
    for _ in range(n - 1):
        nxt = next_id.get(loop[-1])
        if nxt is None or nxt == loop[0]:
            return None
        loop.append(nxt)
    if next_id.get(loop[-1]) != loop[0]:
        return None
    return np.array(loop)


def ellipse(n, rx, rz):
    # Approximate equal arc length samples from bottom center counterclockwise.
    t = np.linspace(-np.pi / 2, 1.5 * np.pi, 1025)
    pts = np.column_stack((rx * np.cos(t), rz * np.sin(t)))
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    a = np.interp(np.arange(n) * length[-1] / n, length, t)
    return np.column_stack((rx * np.cos(a), rz * np.sin(a)))


def disk(ring, coords, w, h):
    # Coons patch bounded by four arcs of the inner contour.
    ids = np.full((h + 1, w + 1), -1, dtype=int)
    start = w // 2
    for j in range(w + 1):
        ids[0, j] = (j - start) % len(ring)
        ids[h, j] = (w + h + w - j - start) % len(ring)
    for i in range(h + 1):
        ids[i, 0] = (-i - start) % len(ring)
        ids[i, w] = (w + i - start) % len(ring)
    top, bottom = coords[ids[-1]], coords[ids[0]]
    left, right = coords[ids[:, 0]], coords[ids[:, -1]]
    inside = []
    for i in range(1, h):
        for j in range(1, w):
            u, v = j / w, i / h
            q = (1 - v) * bottom[j] + v * top[j]
            q += (1 - u) * (left[i] - (1 - v) * bottom[0] - v * top[0]) + u * (
                right[i] - (1 - v) * bottom[-1] - v * top[-1]
            )
            ids[i, j] = len(ring) + len(inside)
            inside.append(q)
    ids = np.r_[ring, np.arange(ring[-1] + 1, ring[-1] + 1 + len(inside))][ids]
    return np.array(inside), np.column_stack(
        [a.ravel() for a in (ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1])]
    )


def fit_depth(xyz, polygons, source, width, movable, smooth_factor=0.045):
    """Fit local depth by distributing sample residuals to triangle corners."""
    from mathutils.bvhtree import BVHTree

    idx, inverse = np.unique(polygons, return_inverse=True)
    quads = inverse.reshape(-1, 4)
    indices = quads[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3)
    p = xyz[idx].copy()
    anchor = p.copy()
    samples = source[:: max(1, (len(source) + 3499) // 3500)]
    samples = samples.copy()
    samples[:, 0] = abs(samples[:, 0])
    left = np.roll(quads, 1, axis=1).ravel()
    i = quads.ravel()
    for _ in range(14):
        target = BVHTree.FromPolygons(p.tolist(), indices.tolist(), all_triangles=True)
        hits = [target.find_nearest(t) for t in samples]
        if any(hit[0] is None for hit in hits):
            raise ValueError("Campionamento del volto incompleto")
        tri = indices[[hit[2] for hit in hits]]
        q = np.array([hit[0][:] for hit in hits])
        delta = samples - q
        a, b, c = p[tri].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        n /= np.maximum((n * n).sum(axis=1, keepdims=True), 1e-22)
        u = (n * np.cross(q - a, c - a)).sum(axis=1)
        v = (n * np.cross(b - a, q - a)).sum(axis=1)
        weights = np.column_stack((1 - u - v, u, v)).clip(0, 1)
        mass = np.bincount(tri.ravel(), weights.ravel(), minlength=len(p))
        grad = np.bincount(
            tri.ravel(), (weights * delta[:, 1, None]).ravel(), minlength=len(p)
        )
        change = grad / (mass + 0.05 * mass.mean())
        smooth = np.bincount(i, p[left, 1]) / np.bincount(i) - p[:, 1]
        free = movable[idx] & (p[:, 0] >= 0)
        grad_z = np.bincount(
            tri.ravel(), (weights * delta[:, 2, None]).ravel(), minlength=len(p)
        )
        dz = p[:, 2] - anchor[:, 2]
        laplace_z = np.bincount(i, dz[left]) / np.bincount(i) - dz
        p[free, 2] += np.clip(
            0.24 * grad_z / (mass + 0.05 * mass.mean()) - 0.28 * dz + 0.35 * laplace_z,
            -0.007 * width,
            0.007 * width,
        )[free]
        p[free, 1] += np.clip(
            0.85 * change + smooth_factor * smooth + 0.01 * (anchor[:, 1] - p[:, 1]),
            -0.09 * width,
            0.09 * width,
        )[free]
    xyz[idx, 1:] = p[:, 1:]


class Head:
    """Upright full body with the face toward local -Y. All distances in solver space."""

    def __init__(self, tree, points, cfg):
        self.tree = tree
        self.points = points
        self.near = float(points[:, 1].min() - 1)
        top = points[:, 2].max()
        height = np.ptp(points[:, 2])
        skull = points[points[:, 2] > top - 0.09 * height]
        if len(skull) < 64:
            raise ValueError("Sommità della testa non riconosciuta")
        width = float(np.quantile(abs(skull[:, 0]), 0.98))
        if (
            not 0.045 * height < width < 0.165 * height
            or np.ptp(points[:, 0]) < 3 * width
        ):
            raise ValueError("Verifica figura intera e asse Z")
        self.width = width
        heights = np.linspace(top - 1.95 * width, top - 0.84 * width, 161)
        depths = np.array([self.depth(0, z) for z in heights])
        peak = int(np.argmin(depths))
        nose = heights[peak]
        side = self.depth(0.41 * width, nose)
        if (
            peak < 5
            or peak > 155
            or not 0.1 * width < side - depths[peak] < 0.8 * width
        ):
            raise ValueError("Naso non identificato verso −Y")
        self.nose = (0.0, nose)
        self.eye = (
            cfg["eye_spacing"] * 4.2 * width,
            nose + (0.45 + 4 * (cfg["eye_height"] - 0.734)) * width,
        )
        self.lips = (0.0, nose - (0.31 - 4 * (cfg["lip_height"] - 0.565)) * width)
        # A long projecting nose can put the nominal eye line on the brow.
        # Seek a consistent recessed band on three vertical profiles. Keep
        # the artist's sliders as offsets from that local reference.
        self.socket = False
        rows = np.linspace(.18, .60, 22)
        traces = np.array([[self.depth(x*width, nose+t*width) for t in rows]
                           for x in (.30,.36,.42)])
        peaks = traces.argmax(axis=1)
        if (np.ptp(peaks) <= 5 and np.all((peaks >= 3) & (peaks < 18))
                and np.min(traces.max(1)-traces[:, -1]) > .035*width
                and np.median(traces.max(1)-traces[:, 0]) > .022*width):
            self.socket = True
            offset = float(np.median(rows[peaks]))
            self.eye = (cfg["eye_spacing"] * 3.55 * width,
                        nose + (offset + 4*(cfg["eye_height"]-.734))*width)
            # Locate the crease between the lips using the recessed peak
            # below the tip. Ignore the sides of the nostrils.
            z = np.linspace(-.46,-.26,21)
            profile = np.mean([[self.depth(x*width,nose+t*width) for t in z]
                               for x in (.04,.10,.16)],axis=0)
            i = int(profile.argmax())
            if 1 < i < len(z)-2:
                self.lips = (0.,nose + (.5*(z[i]-.31)+4*(cfg["lip_height"]-.565))*width)
        self.bend = cfg["lip_curve"] * width
        self.limit = depths[peak] + 0.78 * width
        self.nose_limit = depths[peak] + 0.38 * width

    def depth(self, x, z):
        hit = self.tree.ray_cast((abs(x), self.near, z), (0, 1, 0))[0]
        if hit is None:
            raise ValueError("Profilo del volto incompleto")
        return hit.y

    def samples(self, center, extent):
        p = self.points
        region = ((p[:, 0] - center[0]) / extent[0]) ** 2 + (
            (p[:, 2] - center[1]) / extent[1]
        ) ** 2
        # A frontal ellipse can also contain teeth or a recessed mouth.
        # Evaluate the projecting nose separately from these deeper points.
        cutoff = self.nose_limit if center == self.nose else self.limit
        local = p[(region < 1) & (p[:, 1] < cutoff)]
        if len(local) < 24:
            raise ValueError("Dettaglio insufficiente sul volto")
        return local[:: max(1, (len(local) + 4095) // 4096)]


def regularize(f, sel, radial, front, mouth, v):
    # A boundary vertex retains its exterior faces and gains two strip faces.
    degree = np.bincount(f.ravel(), minlength=len(v))
    inside = np.bincount(f[sel].ravel(), minlength=len(v))
    # Only trade faces close to the fitted ellipse, and keep mirrored lips paired.
    near = np.flatnonzero(front & (abs(radial - 1) < 0.14))
    if len(near) > 200 or not sel.any() or sel.sum() > 4096:
        return sel
    candidates = [[i] for i in near]
    if mouth:
        reflected = mirror_indices(v)
        match = {tuple(sorted(f[i])): i for i in near}
        candidates = [
            [i, j]
            for i in near
            if (j := match.get(tuple(sorted(reflected[f[i]])), -1)) > i
        ]

    def cost(idx, m):
        d = degree[idx]
        return np.where(m == d, 0, np.where(m == 0, d != 4, abs(d - m - 2))).sum()

    for group in sorted(candidates, key=lambda group: abs(radial[group[0]] - 1)):
        idx, count = np.unique(f[group], return_counts=True)
        changed = inside[idx] + (-1 if sel[group[0]] else 1) * count
        if cost(idx, changed) >= cost(idx, inside[idx]):
            continue
        sel[group] = ~sel[group]
        if border(f[sel]) is None:
            sel[group] = ~sel[group]
        else:
            inside[idx] = changed
    return sel


def make_patch(v, f, head, center, extent, mouth):
    _, z = center
    bend = head.bend
    rx, rz = extent
    c = v[f].mean(axis=1)
    local = c[:, [0, 2]] - center
    if mouth:
        local[:, 1] -= bend * np.minimum((local[:, 0] / (0.75 * rx)) ** 2, 1)
    sel = (np.sum((local / extent) ** 2, axis=1) < 1) & (c[:, 1] < head.limit)
    if sel.sum() > 4096:
        raise ValueError("Regione del volto troppo estesa")
    sel = regularize(
        f, sel, np.linalg.norm(local / extent, axis=1), c[:, 1] < head.limit, mouth, v
    )
    rim = border(f[sel])
    if rim is None:
        raise ValueError("Il contorno del volto non è un disco regolare")
    n = len(rim)
    origin = v[rim][:, [0, 2]] - center
    if mouth:
        k = np.argmin(np.where(abs(origin[:, 0]) < 1e-6, origin[:, 1], np.inf))
        if np.count_nonzero(origin[:, 0] == 0) != 2 or origin[(k + n // 2) % n, 0] != 0:
            raise ValueError("Giunzione della bocca irregolare")
    else:
        if np.min(v[rim, 0]) <= 0:
            raise ValueError("Occhi troppo vicini")
        k = np.argmin(np.linalg.norm(origin - [0, -rz], axis=1))
    rim = np.roll(rim, -k)
    origin = np.roll(origin, -k, axis=0)
    for _ in range(3 if mouth else 2):
        origin = 0.5 * origin + 0.25 * (
            np.roll(origin, 1, axis=0) + np.roll(origin, -1, axis=0)
        )
    rim_coords = origin + center
    if mouth:
        keep = np.clip((origin[:, 1] / rz - 0.65) * 4, 0, 1) * np.clip(
            2 - abs(origin[:, 0]) / (0.3 * rx), 0, 1
        )
        origin += 0.45 * keep[:, None] * (v[rim][:, [0, 2]] - rim_coords)
        rim_coords = origin + center
        origin[:, 1] -= bend * np.minimum((origin[:, 0] / (0.75 * rx)) ** 2, 1)
    v[rim, 0] = rim_coords[:, 0]
    v[rim, 2] = rim_coords[:, 1]
    for i in rim:
        a, _, b = v[i]
        v[i, 1] = 0.3 * v[i, 1] + 0.7 * head.depth(a, b)
    if mouth:
        v[rim[[0, n // 2]], 0] = 0
        v[rim[: n // 2 : -1]] = v[rim[1 : n // 2]] * [-1, 1, 1]
    w = round((0.395 if mouth else 0.31) * n / 2) * 2
    h = n // 2 - w
    if h < 2:
        w -= 2
        h += 2
    inner = ellipse(n, rx * (0.72 if mouth else 0.59), rz * (0.21 if mouth else 0.34))
    # Three vertices of a corner quad lie on the same ellipse. On a flat
    # lip arc their turn can vanish during a smile. Round the four corners
    # slightly outwards in proportion to the local segment length.
    for index in (w//2, w//2+h, -w//2, -w//2-h):
        a,b,c = inner[index-1], inner[index], inner[(index+1)%n]
        chord = c-a
        length = np.linalg.norm(chord)
        outside = np.array([chord[1],-chord[0]]) / max(length,1e-12)
        lift = max(0., .065*length-(b-.5*(a+c))@outside)
        inner[index] += lift*outside
    count = min(8, max(3, round(n / 10)))
    rings = []
    faces = []
    prev = rim
    ideal = ellipse(n, rx, rz) if head.socket else None
    for step in range(1, count + 1):
        a = step / count
        line = (1 - a) * origin + a * inner
        if head.socket:
            # Ease angular irregularity away from the fixed exterior seam.
            line += (ideal-origin) * (.86*a*(1-a))
        cur = len(v) + (step - 1) * n + np.arange(n)
        faces.extend(np.column_stack((prev, np.roll(prev, -1), np.roll(cur, -1), cur)))
        rings.append(line)
        prev = cur
    cap, polys = disk(prev, inner, w, h)
    coords = np.concatenate(rings + [cap])
    if mouth:
        coords[:, 1] += bend * np.minimum((coords[:, 0] / (0.75 * rx)) ** 2, 1)
    verts = []
    for a, b in coords + center:
        if abs(a) < 1e-7 * rx:
            a = 0.0
        verts.append([a, head.depth(a, b), b])
    verts = np.array(verts)
    polygons = np.vstack([faces, polys])
    # Smooth depths only.
    xyz = np.vstack([v, verts])
    last = xyz[len(v) :, 1].copy()
    i, j = polygons.ravel(), np.roll(polygons, -1, axis=1).ravel()
    for _ in range(2 if mouth else 1):
        m = (
            np.bincount(i, xyz[j, 1], minlength=len(xyz))[len(v) :]
            / np.bincount(i, minlength=len(xyz))[len(v) :]
        )
        xyz[len(v) :, 1] = 0.7 * last + 0.1 * xyz[len(v) :, 1] + 0.2 * m
    verts = xyz[len(v) :]
    if mouth:
        src = head.points
        src = src[
            (abs(src[:, 0]) < rx) & (abs(src[:, 2] - z) < rz) & (src[:, 1] < head.limit)
        ]
        if len(src) < 24:
            raise ValueError("Pochi campioni sulle labbra")
        xx = np.linspace(0, inner[:, 0].max(), 12)
        dep = []
        for i in xx:
            row = src[
                (abs(abs(src[:, 0]) - i) < 0.09 * rx)
                & (
                    abs(src[:, 2] - z - bend * min((i / (0.75 * rx)) ** 2, 1))
                    < 0.45 * rz
                )
            ]
            front = head.depth(i, z + 0.62 * rz)
            row = row[(row[:, 1] < front + 1.15 * rx)]
            dep.append(np.percentile(row[:, 1], 95) if len(row) else front)
        dep = np.convolve(np.pad(dep, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
        cap = verts[count * n :].reshape(h - 1, w - 1, 3)
        for t, line in enumerate(cap, 1):
            depth = np.interp(abs(line[:, 0]), xx, dep)
            weight = np.sin(np.pi * t / h) ** 2 * np.clip(
                (1 - abs(line[:, 0]) / xx[-1]) * 4, 0, 1
            )
            line[:, 1] += weight * np.clip(depth - line[:, 1], 0, 0.7 * rx)

        fit_depth(xyz, polygons, src, rx, np.arange(len(xyz)) >= len(v))
        for i in range(count):
            for j in range(1, n // 2):
                verts[i * n + n - j] = verts[i * n + j] * [-1, 1, 1]
        cap = verts[count * n :].reshape(h - 1, w - 1, 3)
        cap[:, : w // 2 - 1] = cap[:, : w // 2 - 1 : -1] * [-1, 1, 1]

    # Label every strip separately for inspection. The innermost cap is a disk.
    labels = np.r_[
        np.repeat(np.arange(1, count + 1), n), np.full(len(polys), count + 1)
    ]
    return sel, verts, polygons, labels, count


def mirror_indices(v, axis=0):
    coords = {tuple(x): i for i, x in enumerate(v)}
    if len(coords) != len(v):
        raise ValueError("Vertici sovrapposti")
    reflected = v.copy()
    reflected[:, axis] *= -1
    try:
        return np.array([coords[tuple(x)] for x in reflected])
    except KeyError as exc:
        raise ValueError("Simmetria incompleta") from exc


def apply(points, faces, head):
    v = points.copy()
    f = faces
    mirror = mirror_indices(v)
    bands = np.zeros(len(f), np.int32)
    counts = {}
    for mouth, center, ext in [
        (False, head.eye, (0.255, 0.189) if head.socket else (0.29, 0.24)),
        (True, head.lips, (0.515, 0.176)),
    ]:
        sel, verts, polys, labels, count = make_patch(
            v, f, head, center, np.array(ext) * head.width, mouth
        )
        if np.any(bands[sel]):
            raise ValueError("Contorni del volto sovrapposti")
        if not mouth:
            pos = np.flatnonzero(v[:, 0] > 0)
            v[mirror[pos]] = v[pos] * [-1, 1, 1]
            reflected = {tuple(sorted(face)) for face in mirror[f[sel]]}
            other = np.array([tuple(sorted(face)) in reflected for face in f])
            if other.sum() != sel.sum() or (sel & other).any():
                raise ValueError("Occhi non speculari")
            sel |= other
            remap = np.r_[mirror, np.arange(len(verts)) + len(v) + len(verts)]
            polys = np.vstack([polys, remap[polys[:, ::-1]]])
            verts = np.vstack([verts, verts * [-1, 1, 1]])
            labels = np.r_[labels, labels + 10]
            counts["eye"] = count
        else:
            labels += 20
            counts["mouth"] = count
        v = np.vstack([v, verts])
        f = np.vstack([f[~sel], polys])
        bands = np.r_[bands[~sel], labels.astype(np.int32)]
    ids, inv = np.unique(f, return_inverse=True)
    v = v[ids]
    f = inv.reshape(-1, 4)
    # Refit the nose separately after moving its neighboring lip boundary.
    region = np.linalg.norm(v[:, [0, 2]] - head.nose, axis=1) / head.width
    movable = (region < 0.27) & (v[:, 1] < head.nose_limit)
    movable[f[bands > 0]] = False
    local = f[movable[f].any(axis=1)]
    if len(local):
        mirror = mirror_indices(v)
        samples = head.samples(head.nose, np.array((0.23, 0.23)) * head.width)
        fit_depth(v, local, samples, 0.29 * head.width, movable, 0.005)
        pos = np.flatnonzero(movable & (v[:, 0] > 0))
        v[mirror[pos]] = v[pos] * [-1, 1, 1]
    if not np.isfinite(v).all():
        raise ValueError("Coordinate del volto non valide")
    return v, f, bands, counts
