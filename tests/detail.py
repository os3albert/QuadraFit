# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic protrusion, socket, symmetry and rollback checks in Blender."""

from pathlib import Path
from types import SimpleNamespace
import sys

import bpy
import bmesh
import numpy as np
from mathutils.bvhtree import BVHTree

if hasattr(bpy.context.scene, "quadrafit"):
    from bl_ext.user_default.quadrafit import adaptive, detail, facial, profile_fit
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from quadrafit import adaptive, detail, facial, profile_fit

# Sample a narrow protrusion on a flat regular patch. No movement on the
# boundary or the explicitly pinned corner of the feature.
bpy.ops.mesh.primitive_grid_add(x_subdivisions=30, y_subdivisions=30)
bm = bmesh.new()
bm.from_mesh(bpy.context.object.data)
bm.normal_update()
g = adaptive.Grid(bm, SimpleNamespace(cfg={"sharp": False}), None)
base = g.points()
source = base.copy()
x, y = base[:, :2].T
source[:, 2] = 0.028 * np.exp(-((x / 0.105) ** 2 + (y / 0.15) ** 2))
tree = BVHTree.FromPolygons(source.tolist(), g.faces.tolist())
locked = (y < -0.08) & (x < -0.02)
fitted = detail.recover(g, tree, source, locked, None)
assert np.array_equal(fitted[locked | g.border], base[locked | g.border])
old = np.linalg.norm(base - source)
new = np.linalg.norm(fitted - source)
print("Protrusion residual", old, new)
assert new < 0.5 * old and np.array_equal(base, g.points())
# Present the same patch to the face solver, facing -Y. The labelled
# upper strip and its mirror must remain exact under the local fit.
for v in g.verts:
    v.co = (round(v.co.x, 5), 0, round(v.co.y, 5))
bm.normal_update()
base = g.points()
src = source[:, [0, 2, 1]] * [1, -1, 1]
mirror = facial.mirror_indices(base)
head = SimpleNamespace(nose=(0, 0), width=1.0, nose_limit=0.1, samples=lambda *_: src)
bands = (base[g.faces, 2].mean(1) > 0.18).astype(int)
result = profile_fit.fit(g, head, bands, mirror)
assert np.array_equal(result[g.faces[bands > 0]], base[g.faces[bands > 0]])
assert np.allclose(result[mirror], result * [-1, 1, 1], atol=1e-10)
assert np.array_equal(g.points(), base)
error = np.linalg.norm(result - src) / np.linalg.norm(base - src)
print("Relative nose residual", error)
assert error < 0.6
assert np.array_equal(profile_fit.fit(g, head, np.ones_like(bands), mirror), base)
# A density field must affect free vertices, while leaving the rings fixed.
field = SimpleNamespace(
    controls=True,
    cfg={"gain": 2.0},
    samples=lambda xyz: np.column_stack(
        (np.exp(-80 * (xyz[:, 0] ** 2 + xyz[:, 2] ** 2)), np.zeros(len(xyz)))
    ),
)
weighted = profile_fit.fit(g, head, bands, mirror, field)
assert not np.allclose(weighted, result)
assert np.array_equal(weighted[g.faces[bands > 0]], base[g.faces[bands > 0]])
assert np.allclose(weighted[mirror], weighted * [-1, 1, 1], atol=1e-10)
assert np.linalg.norm(weighted - src) < np.linalg.norm(base - src)
assert np.max(np.linalg.norm(weighted - base, axis=1)) <= 0.26 * (2 / 30) + 1e-5
bm.free()

# A concavity must be reverted without losing a valid distant displacement.
p = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
base = np.vstack([p, p + [3, 0, 0]])
candidate = base.copy()
candidate[2] = [0.1, 0.1, 0]
candidate[6, 2] = 0.15
q = np.arange(8).reshape(-1, 4)
fixed = detail.protect_contacts(base, candidate, q, None)
assert np.array_equal(fixed[:4], base[:4]) and fixed[6, 2] == 0.15
candidate = base.copy()
candidate[4:, 0] -= 2.5
candidate[4:, 2] = [-0.1, -0.1, 0.1, 0.1]
assert np.array_equal(detail.protect_contacts(base, candidate, q, None), base)


# A deep brow-to-cheek recess should override a fixed eye-to-nose ratio.
class Profile:
    def ray_cast(self, p, direction):
        x, _, z = p
        d = -0.25 - 0.08 * np.exp(-(((z - 0.7) / 0.04) ** 2) - (x / 0.04) ** 2)
        d += 0.035 * np.exp(-(((z - 0.765) / 0.032) ** 2)) * min(x / 0.05, 1.0)
        return (SimpleNamespace(y=d),)


points = np.array(
    [(x, 0, z) for x in np.linspace(-0.2, 0.2, 81) for z in np.linspace(0.85, 1.0, 15)]
    + [(1.0, 0.0, -1.0)]
)
settings = dict(eye_spacing=0.095, eye_height=0.734, lip_height=0.565, lip_curve=0.06)
head = facial.Head(Profile(), points, settings)
assert head.socket and abs(head.eye[1] - 0.765) < 0.008
raised = facial.Head(Profile(), points, dict(settings, eye_height=0.744))
assert abs(raised.eye[1] - head.eye[1] - 0.04 * head.width) < 1e-6
print("Surface and socket checks passed")
