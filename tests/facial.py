# SPDX-License-Identifier: GPL-3.0-or-later
"""Check real ring adjacency, not just colors or reported loop counts."""

from pathlib import Path
import bpy, sys, numpy as np, json, bmesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from doll import create_doll

from mathutils.bvhtree import BVHTree


def stress(points, quads, tags):
    # Drive a partial squint and a corner lift from the generated patch bounds.
    # Include the one-ring transition and check contacts against the entire body.
    q = points[quads]
    u = q - np.roll(q, 1, axis=1)
    n = np.cross(u, np.roll(u, -1, axis=1)).sum(axis=1)
    for group in (0, 10, 20):
        surface = quads[(tags > group) & (tags < group + 10)]
        ids = np.unique(surface)
        p = points[ids]
        xz = p[:, [0, 2]]
        x, z = ((xz - 0.5 * (xz.max(0) + xz.min(0))) / (0.5 * np.ptp(xz, axis=0))).T
        delta = np.zeros_like(points)
        if group == 20:
            delta[ids, 2] = 0.16 * np.ptp(p, axis=0)[2] * x**2 * np.exp(-2 * z**2)
        else:
            delta[ids, 2] = (
                -0.28 * np.ptp(p, axis=0)[2] * z * np.exp(-2 * (x * x + z * z))
            )
        active = (delta[quads, 2] != 0).any(1)
        for t in (0.5, 1.0):
            posed = points + t * delta
            q = posed[quads[active]]
            u = q - np.roll(q, 1, axis=1)
            turns = np.cross(u, np.roll(u, -1, axis=1))
            normals = turns.sum(1)
            folds = ((turns * normals[:, None, :]).sum(2) <= 0).any(1)
            ratio = (normals * n[active]).sum(1) / (n[active] ** 2).sum(1)
            tree = BVHTree.FromPolygons(posed.tolist(), quads.tolist())
            hits = sum(
                1
                for a, b in tree.overlap(tree)
                if a < b and not set(quads[a]).intersection(quads[b])
            )
            print(
                "Pose", group, t, round(float(ratio.min()), 3), int(folds.sum()), hits
            )
            assert ratio.min() > 0.25 and not folds.any() and not hits


ctx = bpy.context
if not hasattr(ctx.scene, "quadrafit"):
    import quadrafit

    quadrafit.register()
src = create_doll()
for v in src.data.vertices:
    x, y, z = v.co
    if z > 0.46 and y < -0.10:
        nose = 0.073 * np.exp(-((x / 0.05) ** 2) - ((z - 0.65) / 0.05) ** 2)
        brow = 0.024 * np.exp(
            -(((abs(x) - 0.098) / 0.063) ** 2) - ((z - 0.79) / 0.04) ** 2
        )
        lips = 0.018 * np.exp(
            -((x / 0.09) ** 4) - ((z - 0.575 - 0.013 * (x / 0.09) ** 2) / 0.013) ** 2
        )
        v.co.y -= float(nose + brow - lips)
src.data.update()
bpy.ops.object.qf_preset(mode="CHARACTER")
cfg = ctx.scene.quadrafit
cfg.mirror = "x"
cfg.attempts = 1
cfg.target = 10000
assert bpy.ops.object.quadrafit() == {"FINISHED"}
out = ctx.object

best = json.loads(out["quadrafit_stats"])["best"]
print("Facial result", best, flush=True)
assert best["facial"]["eye"] >= 3 and best["facial"]["mouth"] >= 3
assert (
    best["folds"] == best["intersections"] == 0 and best["original"] == best["output"]
)
assert set(best["facial_rms"]) == {"eye", "eye_neg_x", "mouth", "nose"}
assert all(new <= old + 0.00001 for old, new in best["facial_rms"].values())
# Check the actual finished grid, including the transitions around the rings.
baseline = best["fairing"]["before"]
assert best["flow_angle"] < baseline["flow_angle"]
assert best["flow_p95"] <= baseline["flow_p95"]
assert best["seam_angle"] <= baseline["seam_angle"] + 0.001
mesh = out.data
coords = {tuple(v.co): v.index for v in mesh.vertices}
mirror = [coords[(-v.co.x, v.co.y, v.co.z)] for v in mesh.vertices]
faces = {tuple(sorted(f.vertices)) for f in mesh.polygons}
assert all(len(f) == 4 and tuple(sorted(mirror[i] for i in f)) in faces for f in faces)
bm = bmesh.new()
bm.from_mesh(mesh)
assert all(e.is_contiguous for e in bm.edges)
layer = bm.faces.layers.int["qf_face_rings"]
for offset, key in [(0, "eye"), (10, "eye"), (20, "mouth")]:
    for value in range(offset + 1, offset + 1 + best["facial"][key]):
        group = {f for f in bm.faces if f[layer] == value}
        assert len(group) >= 12
        face = next(iter(group))
        seen = set()
        while face not in seen:
            seen.add(face)
            across = [
                i
                for i, e in enumerate(face.edges)
                if all(g in group for g in e.link_faces)
            ]
            assert len(across) == 2 and across[1] - across[0] == 2
            neighbors = {g for i in across for g in face.edges[i].link_faces}
            face = next(iter(neighbors - seen), face)
        assert seen == group
bm.free()
stress(
    np.array([v.co[:] for v in mesh.vertices]),
    np.array([p.vertices[:] for p in mesh.polygons]),
    np.array([a.value for a in mesh.attributes["qf_face_rings"].data]),
)
# Existing harsh mask above remains an independent stress test.
assert bpy.ops.object.qf_expressions() == {"FINISHED"}
assert not bpy.ops.object.qf_expressions.poll()
keys = mesh.shape_keys.key_blocks
assert len(keys) == 4 and all(k.value == 0 for k in list(keys)[1:])
base, plus, minus, smile = [np.array([p.co[:] for p in k.data]) for k in keys]
assert np.array_equal(base, np.array([v.co[:] for v in mesh.vertices]))
assert np.allclose(plus[mirror], minus * [-1, 1, 1], atol=2e-6)
assert np.allclose(smile[mirror], smile * [-1, 1, 1], atol=2e-6)
edges = np.array([e.vertices[:] for e in mesh.edges])
length = lambda v: np.linalg.norm(v[edges[:, 1]] - v[edges[:, 0]], axis=1)
rest = length(base)
for i, pose in enumerate((plus, minus, smile)):
    assert np.array_equal(pose[:, :2], base[:, :2])
    assert np.max(pose[:, 2] - base[:, 2]) > 1e-4
    keys[i + 1].value = 1
deps = ctx.evaluated_depsgraph_get()
evaluated = out.evaluated_get(deps)
coords = np.array([v.co[:] for v in evaluated.data.vertices])
assert np.allclose(coords, plus + minus + smile - 2 * base, atol=1e-6)
ratio = length(coords) / rest
print("Expression keys", ratio.min(), ratio.max())
assert ratio.min() >= 0.50 and ratio.max() <= 1.50
for key in list(keys)[1:]:
    key.value = 0
ctx.view_layer.update()

assert bpy.ops.object.qf_patches() == {"FINISHED"}
assert ctx.object.data.color_attributes.active_color.name.startswith("QF_Patch")
preview = ctx.object.data
assert (
    ctx.object["qf_face_paths"] == 2 * best["facial"]["eye"] + best["facial"]["mouth"]
)
colors = preview.color_attributes.active_color.data
for face, tag in zip(mesh.polygons, mesh.attributes["qf_face_rings"].data):
    if tag.value:
        base = np.array((0.06, 0.7, 0.65) if tag.value < 20 else (0.92, 0.26, 0.4))
        expected = base * (1 if tag.value % 2 else 0.75)
        assert np.allclose(colors[face.loop_start].color[:3], expected, atol=0.006)
assert bpy.ops.object.qf_patches() == {"FINISHED"} and ctx.object == out
assert not mesh.color_attributes
assert bpy.ops.object.qf_preset(mode="OPTIMAL") == {"FINISHED"} and not cfg.face_loops
# A sphere has no usable head profile. Its valid grid must survive.
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4)
cfg.mirror = "x"
cfg.face_loops = True
cfg.target = 500
cfg.attempts = 1
assert bpy.ops.object.quadrafit() == {"FINISHED"}
fallback = json.loads(ctx.object["quadrafit_stats"])["best"]
assert "facial_skip" in fallback and "qf_face_rings" not in ctx.object.data.attributes
print("Facial rings passed", bpy.app.version_string)
