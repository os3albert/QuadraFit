# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression of both source eyes, long open panels and cubic filtering."""

from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

if hasattr(bpy.context.scene, "quadrafit"):
    from bl_ext.user_default import (
        quadrafit as fit,
        quadrazone as zone,
        quadraclean as clean,
    )
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit as fit, quadrazone as zone, quadraclean as clean
sys.path.insert(0, str(Path(fit.__file__).parent))
import engine


def eye_check():
    h = engine.facial.Head.__new__(engine.facial.Head)
    h.width = h.limit = h.nose_limit = 1.0
    h.eye, h.nose, h.lips = (0.4, 0.0), (0.0, -0.6), (0.0, -1.2)
    centers = [h.eye, (-0.4, 0.0), h.nose, h.lips]

    def surface(d):
        vs = [
            (x + i, d if k < 2 else 0, z + j)
            for k, (x, z) in enumerate(centers)
            for i, j in ((-0.18, -0.14), (0.18, -0.14), (0.18, 0.14), (-0.18, 0.14))
        ]
        return BVHTree.FromPolygons(
            vs, [list(range(i, i + 4)) for i in range(0, 16, 4)]
        )

    values = [-3, -2, -1, 1, 2, 3]
    trees = {k: surface(k / 1000) for k in values + [0]}
    missed = lost = safe = 0
    for a in range(-4, 5):
        for b in range(-4, 5):
            h.points = np.array(
                [
                    (x + i * 0.04, y / 1000, z + j * 0.03)
                    for (x, z), y in zip(centers, (a, b, 0, 0))
                    for i in range(-3, 4) for j in range(-3, 4)
                ]
            )
            protected = np.zeros(4, int)
            before = engine.face_errors(h, trees[0], protected)
            for k in values:
                after = engine.face_errors(h, trees[k])
                ok = all(after[t] <= before[t] + 0.00001 for t in before)
                expected = all(abs(v - k) <= abs(v) for v in (a, b))
                safe += expected
                missed += int(ok and not expected)
                lost += int(not ok and expected)
    print("Orbit test", safe, missed, lost, protected)
    return safe, missed, lost, protected.tolist()


def panel_check():
    n = 380
    x = np.r_[
        0, np.cumsum(np.where((np.arange(n) >= 40) & (np.arange(n) < 340), 0.01, 1))
    ]
    xyz = np.array([(u, v, 0.0) for u in x for v in (0.0, 1.0)])
    loops = (np.arange(n)[:, None] * 2 + [0, 2, 3, 1]).ravel()
    graph = zone.Graph(xyz, loops, np.full(n, 4), np.zeros(n), np.zeros(n * 4, bool))
    labels, active = graph.partition(0.68, 25, 3, True)
    print("Panel", n, "unresolved", sum(~active), "regions", len(set(labels[active])))
    return graph


def cubic_check():
    img = np.zeros((5, 5, 3))
    img[2, 2] = 1
    uv = (np.indices((5, 5))[::-1].reshape(2, -1).T + 0.5) / 5
    expected = np.outer([0, 1, 4, 1, 0], [0, 1, 4, 1, 0]) / 36
    result = clean.atlas.sample(img, uv, "EXTEND", "Cubic")[:, 0].reshape(5, 5)
    print("Cubic", result[2, 2], np.max(abs(result - expected)))
    return result, expected


eyes = eye_check()
panel = panel_check()
result, expected = cubic_check()
assert eyes == (82, 0, 0, [1, 1, 0, 1])
labels, active = panel.partition(0.68, 25, 3, True)
assert (
    active.all()
    and np.all(labels[:190] == labels[0])
    and np.all(labels[190:] == labels[-1])
)
assert labels[0] != labels[-1]
# A material break sits in the part previously unreachable from either side.
panel.material = np.maximum(panel.a, panel.b) == 175
labels, active = panel.partition(0.68, 25, 3, True)
assert active.all() and labels[174] != labels[175]
assert (labels == labels[0]).sum() == 175
assert np.allclose(result, expected)
assert np.array_equal(
    clean.atlas.sample(np.ones((1, 1, 3)), np.array([[0.5, 0.5]]), "REPEAT", "Cubic"),
    [[1, 1, 1]],
)
# A corner impulse contributes 2/3 per axis, plus 1/6 for replicated taps.
tex = np.zeros((4, 4, 3))
tex[0, 0] = 1
for mode, n in [("CLIP", 4), ("REPEAT", 4), ("EXTEND", 5), ("MIRROR", 5)]:
    assert np.allclose(
        clean.atlas.sample(tex, np.array([[0.125, 0.125]]), mode, "Cubic"), n * n / 36
    )
for mode, value in [("CLIP", 0), ("EXTEND", 1), ("REPEAT", 0), ("MIRROR", 1 / 36)]:
    assert np.allclose(
        clean.atlas.sample(tex, np.array([[-0.375, -0.375]]), mode, "Cubic"), value
    )
print("Bilateral, dense strip and cubic tests passed", bpy.app.version_string)
