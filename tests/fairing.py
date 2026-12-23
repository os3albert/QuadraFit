# SPDX-License-Identifier: GPL-3.0-or-later
"""Stress the final pass separately on an open, bent quad sleeve."""

import sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import bmesh
import bpy
from mathutils.bvhtree import BVHTree

if hasattr(bpy.context.scene, "quadrafit"):
    from bl_ext.user_default.quadrafit import adaptive, symmetry, facial
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "quadrafit"))
    import adaptive, symmetry, facial


def bend(points, degrees):
    # Circular neutral axis, straight ends, sections normal to the tangent.
    if not degrees:
        return points
    x, y, z = points.T
    radius = 0.72 / np.radians(degrees)
    arc = np.clip(z, -0.36, 0.36)
    angle = arc / radius
    rest = z - arc
    return np.column_stack(
        (
            x,
            radius - (radius - y) * np.cos(angle) + rest * np.sin(angle),
            (radius - y) * np.sin(angle) + rest * np.cos(angle),
        )
    )


def check(p, faces, size):
    q = p[faces]
    edges = q - np.roll(q, 1, axis=1)
    turns = np.cross(edges, np.roll(edges, -1, axis=1))
    normals = turns.sum(1)
    assert ((turns * normals[:, None, :]).sum(2) > 0).all()
    # Temporary caps only for the signed volume integral.
    capped = faces.tolist() + [
        list(range(size - 1, -1, -1)),
        list(range(len(p) - size, len(p))),
    ]
    tree = BVHTree.FromPolygons(p.tolist(), capped)
    assert not any(
        a < b and not set(capped[a]).intersection(capped[b])
        for a, b in tree.overlap(tree)
    )
    tris = np.array(
        [
            [poly[0], poly[j], poly[j + 1]]
            for poly in capped
            for j in range(1, len(poly) - 1)
        ]
    )
    a, b, c = p[tris].transpose(1, 0, 2)
    vol = (a * np.cross(b, c)).sum() / 6
    assert vol > 0
    return vol, np.linalg.norm(normals, axis=1)


def sleeve(axis):
    count = 20
    i, j = np.indices((29, count)).reshape(2, -1)
    theta = 2 * np.pi * j / count
    # Deliberately corrugate the rows without changing the cylindrical surface.
    z = (i - 14) / 14 + 0.015 * np.cos(4 * theta) * np.sin(i * 1.35)
    p = np.column_stack(
        (
            np.round(0.21 * np.cos(theta), 9),
            np.round(0.21 * np.sin(theta), 9),
            np.round(z, 9),
        )
    )
    p = p.astype(np.float32).astype(float)
    ring = np.arange(len(p)).reshape(-1, count)
    nxt = np.roll(ring, -1, axis=1)
    f = np.stack([ring[:-1], nxt[:-1], nxt[1:], ring[1:]], axis=2).reshape(-1, 4)
    mesh = bpy.data.meshes.new("Sleeve")
    xyz = np.roll(p, axis, axis=1)
    mesh.from_pydata(xyz.tolist(), [], f.tolist())
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.normal_update()
    try:
        pairs = None
        if axis >= 0:
            pairs = symmetry.Pairs.from_indices(
                list(bm.verts), facial.mirror_indices(xyz, axis), axis
            )
        grid = adaptive.Grid(bm, SimpleNamespace(cfg={"sharp": False}), pairs)
        protected = np.zeros(len(p), bool)
        protected[ring[3]] = True
        before = grid.points()
        old = {"cost": 0}
        grid.score(old)
        proposed = grid.fair_positions(protected, 6, pairs)
        for v, co in zip(grid.verts, proposed):
            v.co = co
        bm.normal_update()
        after = grid.points()
        new = {"cost": 0}
        grid.score(new)
        assert np.array_equal(
            before[protected | grid.border], after[protected | grid.border]
        )
        assert new["flow_angle"] < 0.5 * old["flow_angle"]
        assert new["spacing_error"] < old["spacing_error"]
        assert new["spacing_p95"] < old["spacing_p95"]
        assert new["flow_p95"] < 0.7 * old["flow_p95"]
        if pairs:
            assert np.array_equal(
                facial.mirror_indices(before, axis), facial.mirror_indices(after, axis)
            )
        print("Rows", axis, old, new)
        after = np.roll(after, -axis, axis=1)
        for name, points in [("before", p), ("after", after)]:
            v0, a0 = check(points, f, count)
            for degrees in (30, 60, 90):
                posed = bend(points, degrees)
                vol, areas = check(posed, f, count)
                print(
                    "Bend",
                    axis,
                    name,
                    degrees,
                    round(float(vol / v0), 5),
                    round(float((areas / a0).min()), 4),
                )
                assert abs(vol / v0 - 1) < 0.01 and (areas / a0).min() > 0.45
    finally:
        bm.free()
        bpy.data.meshes.remove(mesh)


for axis in (-1, 0, 1, 2):
    sleeve(axis)
print("Flow and flexion passed", bpy.app.version_string)
