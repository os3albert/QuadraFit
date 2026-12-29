# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic row and pose test on an open synthetic elbow."""

import sys
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linea"))
from weave import Net, corners, dot, unit, tangent

n = 24
v = []
f = []
for j in range(33):
    for i in range(n):
        theta = 2 * np.pi * i / n
        z = (j - 16) * 0.12
        if j not in (0, 32):
            theta += 0.052 * np.cos(j * 2.7) * np.sin(theta * 5)
            z += 0.018 * np.cos(i * 2 * np.pi * 7 / n) * np.cos(j)
        v.append([0.46 * np.cos(theta), 0.46 * np.sin(theta), z])
        if j:
            a = (j - 1) * n + i
            b = (j - 1) * n + (i + 1) % n
            f.append([a, b, b + n, a + n])
p = np.array(v)
q = np.array(f, dtype=np.int64)
g = Net(p, q)
assert len(g.rows[1]) == 2 * n * 31


def turn(x, net):
    a, m, b = net.rows
    normals = net.normals(x)[m]
    u, w = (unit(tangent(x[i] - x[m], normals)) for i in (a, b))
    degrees = np.degrees(np.arccos((-dot(u, w)).clip(-1, 1)))
    return np.array([degrees.mean(), np.percentile(degrees, 95)])


s = g.safe(p, g.smooth(p, 14))
assert np.array_equal(s[g.rim], p[g.rim])
before, after = turn(p, g), turn(s, g)
print("LINEA_ROW", before, after)
assert (after < before * 0.5).all()
s, q = g.divide(s)
net = Net(s, q)
assert len(q) == 3072 and np.all(net.degree[~net.rim] == 4)
assert np.all((net.links == 1) | (net.links == 2))


def pose(x, amount):
    # Bend the axis on a circular arc with radius above the sleeve radius.
    k = np.radians(amount) / 3.84
    u, v, z = x.T
    radius = 1 / k - u
    return np.column_stack((1 / k - radius * np.cos(k * z), v, radius * np.sin(k * z)))


for amount in [30, 60, 90]:
    x = pose(s, amount)
    c, e = corners(x, q)
    assert (dot(c, c.sum(axis=1)[:, None]) > 0).all()
    # Compare each face against the transported rest normal.
    rest = unit(corners(s, q)[0].sum(1))
    phi = np.radians(amount) * s[q, 2].mean(1) / 3.84
    u, v, w = rest.T
    expected = np.stack(
        (u * np.cos(phi) + w * np.sin(phi), v, w * np.cos(phi) - u * np.sin(phi)),
        axis=1,
    )
    assert (dot(c, expected[:, None]) > 0).all()
    tree = BVHTree.FromPolygons(x.tolist(), q.tolist())
    assert not any(i < j and set(q[i]).isdisjoint(q[j]) for i, j in tree.overlap(tree))
    print("LINEA_BEND", amount, turn(x, net), float((e / corners(s, q)[1]).min()))
print("LINEA_FLOW_PASS")
