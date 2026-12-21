# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a curved limb and check manual and automatic quad topology."""
import json
from pathlib import Path
import sys
from math import cos, sin, tau

import bpy
import bmesh
from mathutils import Vector

ctx = bpy.context
if not hasattr(ctx.scene, "quadrafit"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import quadrafit
    quadrafit.register()
else:
    import bl_ext.user_default.quadrafit as quadrafit
from_module = quadrafit.drawing
cfg = ctx.scene.quadrafit
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=80)
src = ctx.object
src.name = "01 • Scultura"
for v in src.data.vertices:
    x,y,z = v.co
    breadth = 0.63 + 0.09*sin(z*7) - 0.1*z
    v.co = (x*breadth + 0.26*z*z, y*breadth*0.9, z*2.15)
src.data.update()
ctx.view_layer.update()
sculpt = from_module.Sculpt(src, ctx.evaluated_depsgraph_get())
strokes = [sculpt.section(Vector((0,-1,z)), Vector((0,0,1))) for z in (-1.6,-1,-0.5,0,0.65,1.3,1.65)]
strokes[1].reverse()
cfg.segments = 24
cfg.rows = 4
guides = from_module.store_guides(ctx, src, strokes, True)
obj = from_module.create_patch(ctx, guides, sculpt)
assert len(obj.data.polygons) == 24*4*6
assert len(obj.data.vertices) == 24*25
assert len(obj.data.uv_layers.active.data) == 24*24*4
assert obj["qf_peak"] < 0.01
assert obj.hide_render and not src.hide_render
bpy.ops.object.qf_render()
assert src.hide_render and not obj.hide_render
bpy.ops.object.qf_render()
bpy.ops.object.qf_compare()
assert src.hide_get() and obj.display_type == 'SOLID'
bpy.ops.object.qf_compare()
assert not src.hide_get()
bm = bmesh.new()
bm.from_mesh(obj.data)
assert all(v.is_boundary or len(v.link_edges) == 4 for v in bm.verts)
assert sum(e.is_boundary for e in bm.edges) == 48
bm.free()
assert bpy.ops.object.qf_edit_strokes() == {'FINISHED'}
assert ctx.mode == 'EDIT_CURVE'
bpy.ops.object.mode_set(mode='OBJECT')
assert bpy.ops.object.qf_rebuild() == {'FINISHED'}
rebuilt = ctx.object
assert len(rebuilt.data.polygons) == 576
print("Wrapped patch", rebuilt["qf_peak"], flush=True)

# Open patch on the visible surface and concentric guides near an eye.
def visible(x,z):
    return sculpt.tree.ray_cast(Vector((x,-3,z)), Vector((0,1,0)))[0]

rows = [[visible(i/100, z) for i in range(-24,25)] for z in (-0.5,0,0.5)]
points, faces, uv, _ = from_module.build(sculpt, rows, False, 12, 6, 2)
assert len(faces) == 144 and len(points) == 169
eye = [[visible(r*cos(t*tau/64), 0.6*r*sin(t*tau/64)) for t in range(64)]
       for r in (0.1, 0.19, 0.26)]
points, faces, uv, _ = from_module.build(sculpt, eye, True, 24, 2, 1)
assert len(faces) == 96
try:
    from_module.build(sculpt, [eye[0], eye[0]], True, 24, 2, 1)
except ValueError:
    pass
else:
    raise AssertionError("Overlapping guides accepted")

cfg.attempts = 2
cfg.target = 900
cfg.hide = False
cfg.method = 'AUTO'
from_module.select(ctx, src)
assert bpy.ops.object.quadrafit() == {'FINISHED'}
result = ctx.object
report = json.loads(result["quadrafit_stats"])
print("Organic benchmark", report["history"], flush=True)
for method in ('Sezioni','QuadriFlow'):
    choices = [item for item in report["history"] if item.get("method") == method and "cost" in item]
    assert choices, method
    best = min(choices, key=lambda x:x["cost"])
    print("BENCHMARK", method, best["faces"], best["poles"], best["rms"], best["peak"])
assert not report["best"]["changed"]
assert report["best"]["rms"] < 0.005
assert all(len(p.vertices)==4 for p in result.data.polygons)
assert result.hide_render and not src.hide_render
print("Organic tests passed")

if "--demo" in sys.argv:
    src.location.x = -1.95
    result.location.x = 1.95
    result.name = "03 • Retopologia completa"
    rebuilt.name = "02 • Sezioni disegnate"
    rebuilt.display_type = 'SOLID'
    rebuilt.show_in_front = False
    for o, color in [(src,(0.57,0.65,0.72,1)),(rebuilt,(1,0.55,0.12,1)),(result,(0.12,0.72,0.61,1))]:
        o.color = color
        o.hide_render = False
        o.show_wire = True
        o.show_all_edges = True
    # Keep the original in place relative to the editable annotation curves.
    guides.name = "Guide modificabili"
    for area in ctx.screen.areas:
        if area.type == 'VIEW_3D':
            space = area.spaces.active
            space.shading.color_type = 'OBJECT'
            space.overlay.show_floor = False
            space.overlay.show_axis_x = False
            space.overlay.show_axis_y = False
            space.overlay.show_cursor = False
            space.overlay.show_outline_selected = False
            space.region_3d.view_rotation = (0.7071068,0.7071068,0,0)
            space.region_3d.view_perspective = 'ORTHO'
            space.region_3d.view_distance = 6.4
    path = Path(__file__).resolve().parents[1] / "dist" / "QuadraFit-organico.blend"
    path.parent.mkdir(exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
