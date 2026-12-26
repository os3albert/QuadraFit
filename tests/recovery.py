# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
import bmesh
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ctx = bpy.context
if not hasattr(ctx.scene, "quadrafit"):
    import quadrafit as q

    q.register()
cfg = ctx.scene.quadrafit
bpy.ops.mesh.primitive_grid_add(x_subdivisions=36, y_subdivisions=18)
src = ctx.object
bm = bmesh.new()
bm.from_mesh(src.data)
bmesh.ops.delete(
    bm,
    geom=[
        f
        for f in bm.faces
        if any(
            (f.calc_center_median().x - a) ** 2 + f.calc_center_median().y ** 2 < 0.15**2
            for a in (-0.6, 0, 0.6)
        )
    ],
    context="FACES",
)
bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.18)
bmesh.ops.delete(
    bm,
    geom=[
        min(
            bm.faces,
            key=lambda f: (
                f.calc_center_median().x ** 2
                + (f.calc_center_median().y - 0.6) ** 2
                + f.calc_center_median().z ** 2
            ),
        )
    ],
    context="FACES",
)
print("EULER", len(bm.verts) - len(bm.edges) + len(bm.faces), flush=True)
bm.to_mesh(src.data)
bm.free()
cfg.target = 600
cfg.method = "QUAD"
cfg.mirror = "NONE"
cfg.attempts = 1
cfg.strict = True
cfg.rebuild = "OFF"
assert bpy.ops.object.quadrafit() == {"FINISHED"}
report = json.loads(ctx.object["quadrafit_stats"])
print("GENUS", report["best"], flush=True)
assert report["best"]["original"] == report["best"]["output"] == [1, -5, 1]
# A one-sided panel cannot be cut about its origin. Recovery must use the full part.
bpy.ops.mesh.primitive_grid_add(x_subdivisions=30, y_subdivisions=20)
panel = ctx.object
for v in panel.data.vertices:
    v.co.x += 4
panel.data.update()
cfg.mirror = "x"
cfg.target = 300
assert bpy.ops.object.quadrafit() == {"FINISHED"}
out = ctx.object
stats = json.loads(out["quadrafit_stats"])
assert stats["best"]["retry"] and stats["settings"]["mirror"] == "NONE"
assert stats["best"]["original"] == stats["best"]["output"] == [1, 1, 1]
assert min(v.co.x for v in out.data.vertices) > 2.8 and cfg.mirror == "x"
print("Open part recovery passed", bpy.app.version_string)

# A plant lamina, a watch bezel, a turned tool handle and an architectural block.
for preset, kind in [("LEAF", "leaf"), ("SOLID", "watch"), ("SOLID", "handle"), ("SOLID", "block")]:
    if kind == "leaf":
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=26, y_subdivisions=48)
        for v in ctx.object.data.vertices:
            v.co.x *= 0.38 * (1 - 0.94 * v.co.y**2)
            v.co.z = 0.25 * v.co.x**2 + 0.15 * v.co.y**2
    elif kind == "watch":
        bpy.ops.mesh.primitive_torus_add(major_segments=64, minor_segments=20)
    elif kind == "handle":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=32)
        for v in ctx.object.data.vertices:
            radius = 0.32 - 0.16 * v.co.z + 0.05 * v.co.z**2
            v.co.x *= radius
            v.co.y *= radius
    else:
        bpy.ops.mesh.primitive_cube_add()
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.subdivide(number_cuts=8)
        bpy.ops.object.mode_set(mode="OBJECT")
    src = ctx.object
    src.data.update()
    assert bpy.ops.object.qf_preset(mode=preset) == {"FINISHED"}
    cfg.target = 550
    cfg.attempts = 1
    assert bpy.ops.object.quadrafit() == {"FINISHED"}
    result = json.loads(ctx.object["quadrafit_stats"])["best"]
    print("SHAPE", kind, result["original"], result["output"], result["faces"], flush=True)
    assert result["original"] == result["output"]
    assert all(len(f.vertices) == 4 for f in ctx.object.data.polygons)
assert bpy.ops.object.qf_preset(mode="PANEL") == {"FINISHED"}
assert cfg.mirror == "NONE" and cfg.strict and cfg.method == "FLOW" and cfg.rebuild == "OFF"
print("Object presets passed")
