# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline regression. Supply -- image.png to also exercise installed TripoSR."""

from pathlib import Path
import sys
import tempfile

import bpy
import numpy as np

ctx = bpy.context
if hasattr(ctx.scene, "qf_ai"):
    from bl_ext.user_default.quadrafit import parts, refit
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit

    quadrafit.register()
    from quadrafit import parts, refit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from doll import create_doll


def rejected(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("Unexpected success")


assert parts.bone_part("mixamorig:LeftHandIndex1") == "HAND_L"
assert parts.bone_part("DEF-forearm.R.001") == "LOWER_ARM_R"
assert parts.bone_part("foot.L") == "FOOT_L"
src = create_doll()
mesh = src.data
before = parts.points(mesh)
uv = mesh.uv_layers.new(name="Skin")
coords = np.random.default_rng(42).random((len(mesh.loops), 2), dtype=np.float32)
uv.uv.foreach_set("vector", coords.ravel())
mesh.materials.append(bpy.data.materials.new("Skin"))
cfg = ctx.scene.qf_ai
cfg.part = "HEAD"
assert bpy.ops.object.qf_parts(action="DETECT") == {"FINISHED"}
labels = parts.labels_of(src)
assert set(labels) == set(parts.IDS.values())
head = labels == parts.IDS["HEAD"]
assert bpy.ops.object.qf_parts(action="SELECT") == {"FINISHED"}
assert np.array_equal(head, parts.choose(src, "CUSTOM"))
cfg.part = "BODY"
assert bpy.ops.object.qf_parts(action="ASSIGN") == {"FINISHED"}
bpy.ops.object.mode_set(mode="OBJECT")
assert (parts.labels_of(src)[head] == parts.IDS["BODY"]).all()
assert bpy.ops.object.qf_parts(action="DETECT") == {"FINISHED"}
assert bpy.ops.object.qf_parts(action="SPLIT") == {"FINISHED"}
pieces = [o for o in ctx.scene.objects if o.get("qf_segment_source") == src]
assert len(pieces) == 15
assert sum(len(o.data.polygons) for o in pieces) == len(mesh.polygons)
piece = ctx.object
assert piece.data.materials[0] == mesh.materials[0]
assert np.array_equal(
    parts.array(piece.data.uv_layers.active.uv, "vector", 2, np.float32),
    coords[np.repeat(head, parts.array(mesh.polygons, "loop_total"))],
)
target, selected = parts.split_selection(piece)
assert target == src and np.array_equal(selected, head)
subset = np.arange(int(head.sum())) % 2 == 0
assert np.array_equal(
    np.flatnonzero(parts.split_selection(piece, subset)[1]), np.flatnonzero(head)[::2]
)
saved = piece.data.vertices[0].co.copy()
piece.data.vertices[0].co.x += 0.01
rejected(parts.split_selection, piece)
piece.data.vertices[0].co = saved
if "--" in sys.argv:
    cfg.image = str(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
    cfg.resolution = "64"
    assert bpy.ops.object.qf_reconstruct() == {"FINISHED"}
    assert all(o.hide_get() for o in pieces) and not src.hide_get()
    candidate = ctx.object
    assert len(candidate.data.polygons) > 100 and candidate["qf_ai_target"] == src
else:
    assert bpy.ops.object.qf_ai_review(action="RETURN") == {"FINISHED"}
    assert ctx.object == src and not src.hide_get()
    with tempfile.TemporaryDirectory() as folder:
        job = Path(folder)
        verts = np.vstack((np.eye(3), -np.eye(3))).astype(np.float32)
        faces = np.array(
            [
                (0, 1, 2),
                (1, 3, 2),
                (3, 4, 2),
                (4, 0, 2),
                (1, 0, 5),
                (3, 1, 5),
                (4, 3, 5),
                (0, 4, 5),
            ],
            np.int32,
        )
        np.savez(job / "result.npz", verts=verts, faces=faces + 6, colors=np.abs(verts))
        rejected(refit.preview, ctx, job, src, head, "Test", "FRONT")
        np.savez(job / "result.npz", verts=verts, faces=faces, colors=np.abs(verts))
        candidate = refit.preview(ctx, job, src, head, "Test", "FRONT")
assert candidate.hide_render and candidate.data.color_attributes.get("TripoSR")
mesh.vertices[0].co.x += 0.01
rejected(refit.adapt, ctx, candidate, 0.2, 4)
mesh.vertices[0].co = before[0]
assert bpy.ops.object.qf_ai_review(action="FIT") == {"FINISHED"}
out = ctx.object
assert out.data != mesh and out["qf_ai_original"] == src
key = out.data.shape_keys.key_blocks[out["qf_ai_key"]]
after = parts.array(key.data, "co", 3, np.float32)
fixed = refit.vertex_indices(mesh, ~head)
assert np.array_equal(before[fixed], after[fixed]) and np.any(before != after)
assert mesh.shape_keys is None and np.array_equal(before, parts.points(mesh))
assert bpy.ops.object.qf_ai_review(action="RENDER") == {"FINISHED"}
assert src.hide_render and not out.hide_render
assert bpy.ops.object.qf_ai_review(action="RETURN") == {"FINISHED"}
assert ctx.object == src and not src.hide_render and out.hide_render
print("AI parts tests passed")
