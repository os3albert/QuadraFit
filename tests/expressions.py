# SPDX-License-Identifier: GPL-3.0-or-later
"""Control for facial probe v0.17, with a real graph halo and strain projection."""

from pathlib import Path
import sys

import bpy
import numpy as np

if hasattr(bpy.context.scene, "quadrafit"):
    from bl_ext.user_default.quadrafit import expressions as ex
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit

    quadrafit.register()
    from quadrafit import expressions as ex

for n in (4, 8, 12, 16):
    pad = n // 2
    side = 3 * n + 1
    p = np.array(
        [
            (2 * i / n, 0, j / n)
            for j in range(-n - pad, n + pad + 1)
            for i in range(-n - pad, n + pad + 1)
        ]
    )
    q = np.array(
        [
            [i, i + 1, i + side + 1, i + side]
            for i in range(len(p) - side)
            if i % side != side - 1
        ]
    )
    e = np.unique(
        np.sort(np.stack([q, np.roll(q, 1, 1)], axis=-1).reshape(-1, 2), axis=1), axis=0
    )
    center = p[q].mean(1)
    inside = (abs(center[:, 0]) < 2) & (abs(center[:, 2]) < 1)

    def lengths(v, e=e):
        return np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)

    rest = lengths(p)
    for group in (0, 20):
        tags = inside.astype(int) * (group + 1)
        counts = []
        for fade, limit in [(False, False), (True, False), (True, True)]:
            delta = ex.key_delta(p, e, q, tags, group, fade, limit)
            if not fade:
                raw = delta
            elif not limit:
                ids = np.unique(q[inside])
                assert np.array_equal(raw[ids], delta[ids])
            assert np.max(abs(delta)) > 0.90 * np.max(abs(raw))
            for t in (0.5, 1):
                v = p.copy()
                v[:, 2] += t * delta
                ratio = lengths(v) / rest
                bad = int(((ratio < 0.5) | (ratio > 1.5)).sum())
                if limit:
                    assert not bad
            counts.append(bad)
            print(
                "Probe",
                n,
                group,
                fade,
                limit,
                bad,
                round(ratio.min(), 4),
                round(ratio.max(), 4),
            )
        if n == 8:
            assert counts[0] == (10 if group else 16)
        assert counts[-1] == 0
        ex.validate(p, e, q, np.array([delta, delta * 0, delta * 0]))

# Endpoints alone look safe for an edge that reverses through zero.
points = np.array([[0, 0, 0], [0, 0, 1], [1, 0, 1], [1, 0, 0]], float)
try:
    ex.validate(
        points,
        np.array([[0, 1]]),
        np.array([[0, 1, 2, 3]]),
        np.array([[0, -2, -2, 0], [0] * 4, [0] * 4]),
    )
except ValueError as exc:
    assert "Compressione" in str(exc)
else:
    raise AssertionError("Undetected collapse inside the slider range")

# A stale label set must leave even the basis absent.
bpy.ops.mesh.primitive_cube_add()
obj = bpy.context.object
obj.data.attributes.new("qf_face_rings", "INT", "FACE")
assert bpy.ops.object.qf_expressions() == {"CANCELLED"} and obj.data.shape_keys is None
print("Facial probe passed", bpy.app.version_string)
