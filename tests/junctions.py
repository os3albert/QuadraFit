# SPDX-License-Identifier: GPL-3.0-or-later
"""Check signed X pairing, locks and flow on three artificial bands."""

from pathlib import Path
import sys
from types import SimpleNamespace

import bmesh
import bpy
import numpy as np

if hasattr(bpy.context.scene, "quadrafit"):
    from bl_ext.user_default.quadrafit import adaptive, junctions
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from quadrafit import adaptive, junctions

mesh = bpy.data.meshes.new("Three bands")
width = 25
points = [
    (x, 0, z + 0.22 * (-1) ** (x + z)) for z in range(-5, 6) for x in range(-12, 13)
]
faces = [
    (i, i + 1, i + 1 + width, i + width) for i in range(width * 10) if (i + 1) % width
]
mesh.from_pydata(points, [], faces)
mesh.update()
bm = bmesh.new()
bm.from_mesh(mesh)
bm.normal_update()
grid = adaptive.Grid(bm, SimpleNamespace(cfg={"sharp": False}), None)
base = grid.points()
x, _, z = base[grid.faces].mean(axis=1).T
bands = np.select([x > 4, x < -4, abs(x) < 3], [1, 11, 21], default=0)
bands[abs(z) > 3] = 0
mirror = np.arange(len(points)).reshape(-1, width)[:, ::-1].ravel()
locks = np.zeros(len(points), bool)
locks[width * 5 + 4] = True
before = junctions.flow_quality(grid, bands)
move = junctions.proposal(grid, bands, mirror, locks)
assert not move[locks | locks[mirror] | grid.border].any()
assert not move[np.abs(base[:, 2]) > 3.5].any()
assert np.array_equal(move[mirror], move * [-1, 1, 1])
assert np.linalg.norm(move, axis=1).max() <= 2.01
for v, p in zip(grid.verts, base + 0.045 * move):
    v.co = p
bm.normal_update()
after = junctions.flow_quality(grid, bands)
assert (after < before).all(), (before, after)
try:
    junctions.flow_quality(grid, bands % 10)
except ValueError:
    pass
else:
    raise AssertionError("Missing bands accepted")
bm.free()
print("Junctions", before.round(3), after.round(3), bpy.app.version_string)
