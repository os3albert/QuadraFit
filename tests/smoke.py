# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/smoke.py"""
from pathlib import Path
import sys
import json
import bpy

ctx = bpy.context
installed = hasattr(ctx.scene, "quadrafit")
if not installed:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit
    quadrafit.register()

cfg = ctx.scene.quadrafit
cfg.attempts = 2


def check(target):
    cfg.target = target
    src = ctx.object
    original = src.data
    count = len(original.polygons)
    assert bpy.ops.object.quadrafit() == {'FINISHED'}
    out = ctx.object
    report = json.loads(out["quadrafit_stats"])
    best = report["best"]
    assert src != out and src.hide_get() == cfg.hide
    assert original == src.data and len(src.data.polygons) == count
    assert all(len(p.vertices) == 4 for p in out.data.polygons)
    assert best["cost"] == min(x["cost"] for x in report["history"] if "cost" in x)
    assert best["faces"] == len(out.data.polygons)
    assert abs(best["faces"] / target - 1) < 0.3
    assert best["rms"] < 0.01 and not best["changed"]
    assert not out.data.validate()
    print(src.name, count, best, flush=True)
    return out


bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5)
ctx.object.scale = (1, 1, 1.5)
out = check(500)
assert abs(out.dimensions.z - 3) < 0.1

bpy.ops.mesh.primitive_torus_add(major_segments=128, minor_segments=48)
src = ctx.object
for name in ("red", "blue"):
    src.data.materials.append(bpy.data.materials.new(name))
for f in src.data.polygons:
    f.material_index = int(f.center.x > 0)
out = check(1000)
assert set(p.material_index for p in out.data.polygons) == {0, 1}
assert list(out.data.materials) == list(src.data.materials)

cfg.hide = False
bpy.ops.mesh.primitive_grid_add(x_subdivisions=50, y_subdivisions=50)
check(1000)

bpy.ops.mesh.primitive_cube_add()
cfg.sharp = True
check(1000)

bpy.ops.mesh.primitive_cube_add()
ctx.object.modifiers.new("detail", 'SUBSURF').levels = 4
cfg.sharp = False
cfg.mirror = 'x'
out = check(800)
from mathutils.kdtree import KDTree
tree = KDTree(len(out.data.vertices))
for v in out.data.vertices:
    tree.insert(v.co, v.index)
tree.balance()
assert max(tree.find((-v.co.x, v.co.y, v.co.z))[2] for v in out.data.vertices) < 0.001

# Suzanne has disconnected eyes and open boundaries.
bpy.ops.mesh.primitive_monkey_add()
ctx.object.modifiers.new("detail", "SUBSURF").levels = 2
cfg.method = "CAGE"
cfg.mirror = "NONE"
out = check(4000)
assert json.loads(out["quadrafit_stats"])["best"]["method"] == "Gabbia"
cfg.method = "AUTO"

# Rejection must leave the scene untouched.
cfg.repair = False
mesh = bpy.data.meshes.new("Invalid")
mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0),(0,-1,0),(0,0,1)], [],
                 [(0,1,2),(1,0,3),(0,1,4)])
obj = bpy.data.objects.new("Invalid", mesh)
ctx.collection.objects.link(obj)
ctx.view_layer.objects.active = obj
before = len(bpy.data.objects)
try:
    bpy.ops.object.quadrafit()
except RuntimeError as err:
    assert "manifold" in str(err)
else:
    raise AssertionError("Invalid input accepted")
assert len(bpy.data.objects) == before and not obj.hide_get()
if not installed:
    quadrafit.unregister()
print("QuadraFit tests passed")
