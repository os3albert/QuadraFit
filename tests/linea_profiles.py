# SPDX-License-Identifier: GPL-3.0-or-later
"""Procedural revolved piece and socket tests, no external assets required."""

import numpy as np
from pathlib import Path
import sys
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dist" / "linea"))
import worker, lathe, contours


def piece(m=96):
    shape = np.array(
        [
            [0.46, 0],
            [0.46, 0.06],
            [0.43, 0.09],
            [0.43, 0.22],
            [0.45, 0.24],
            [0.45, 0.27],
            [0.4, 0.31],
            [0.32, 0.32],
            [0.27, 0.34],
            [0.22, 0.39],
            [0.17, 0.48],
            [0.13, 0.62],
            [0.115, 0.83],
            [0.11, 1],
            [0.11, 1.08],
            [0.20, 1.08],
            [0.21, 1.12],
            [0.21, 1.16],
            [0.09, 1.16],
            [0.09, 1.24],
            [0.14, 1.25],
            [0.18, 1.29],
            [0.21, 1.36],
            [0.21, 1.43],
            [0.19, 1.51],
            [0.15, 1.58],
            [0.09, 1.67],
            [0.06, 1.74],
            [0.085, 1.78],
            [0.085, 1.83],
            [0.065, 1.86],
            [0.04, 1.88],
            [0.02, 1.89],
        ]
    )
    a = np.arange(m) * 2 * np.pi / m
    p = np.array(
        [[r * np.cos(t), r * np.sin(t), z] for r, z in shape for t in a]
        + [[0, 0, 0], [0, 0, 1.89]]
    )
    f = []
    for i in range(len(shape) - 1):
        for j in range(m):
            s = i * m + j
            t = i * m + (j + 1) % m
            f.extend([(s, t, t + m), (s, t + m, s + m)])
    for j in range(m):
        s = j + (len(shape) - 1) * m
        t = (j + 1) % m
        f.extend([(len(p) - 2, t, j), (s, (len(shape) - 1) * m + t, len(p) - 1)])
    return p, np.array(f)


def face(m, n):
    # A closed synthetic head with paired orbital depressions. No open holes.
    u = np.arange(m) * 2 * np.pi / m
    a = np.arange(1, n) * np.pi / n
    z = np.repeat(-np.cos(a), m)
    x, y = (np.outer(np.sin(a), s).ravel() for s in (np.cos(u), np.sin(u)))
    x *= 0.78 - 0.16 * np.maximum(-z, 0)
    front = y < 0
    y += front * (
        0.32 * np.exp(-(((abs(x) - 0.30) / 0.177) ** 2) - ((z - 0.105) / 0.151) ** 2)
        + 0.18 * np.exp(-((x / 0.105) ** 2) - ((z + 0.14) / 0.16) ** 2)
        - 0.085 * np.exp(-(((abs(x) - 0.32) / 0.27) ** 2) - ((z - 0.321) / 0.088) ** 2)
    )
    p = np.column_stack((x, y * 0.82, z))
    grid = np.arange(len(p)).reshape(-1, m)
    after = np.roll(grid, -1, 1)
    q = np.stack((grid[:-1], after[:-1], after[1:], grid[1:]), axis=2).reshape(-1, 4)
    return p, q


def run():
    p, t = piece()
    x = (p - 0.5 * (p.min(0) + p.max(0))) / np.linalg.norm(np.ptp(p, axis=0))
    for k in (0, 1, 2):
        a = np.roll(x, k, 1)
        v, q, _, edges, count, layout = worker.lathe_candidate(a, t, 1600, -1)
        assert count == 45 and len(q) == 1600 and len(edges) == 1440
        assert worker.manifold(v, q) == 2 and sum(np.bincount(q.ravel()) != 4) == 8
        assert np.allclose(v[edges[:, 0], (2 + k) % 3], v[edges[:, 1], (2 + k) % 3])
    # Never turn a chipped piece, a slit or an unstitched sheet into a solid.
    chipped = x.copy()
    chipped[-490, 0] += 0.016
    assert lathe.solve(chipped, t, 1600, -1) is None
    assert lathe.solve(x, t[1:], 1600, -1) is None
    assert lathe.solve(x, t, 1600, 2) is None
    src, quad = face(164, 98)
    tree = BVHTree.FromPolygons(src.tolist(), quad.tolist())
    base, f = face(64, 46)
    pts, faces, rows = contours.apply(base, f, tree, src, -1, 4000, worker.check)
    assert len(rows) >= 4
    edges = worker.verified_edges(pts, faces, rows)
    assert len(edges) == sum(map(len, rows))
    assert all(len(set(line)) == len(line) for line in rows)
    # A path crossing a corner is not a structural edge loop.
    try:
        worker.verified_edges(pts, faces, [faces[0]])
    except ValueError:
        pass
    else:
        raise AssertionError("A face perimeter was mistaken for a loop")
    print("LINEA_PROFILES_PASS", len(rows), len(edges))


if __name__ == "__main__":
    run()
