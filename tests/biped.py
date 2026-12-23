# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a synthetic doll, fit charts, evaluate real deformations and check cleanup."""
import json
from pathlib import Path
import sys

import bmesh
import bpy
import numpy as np

ctx = bpy.context
if not hasattr(ctx.scene,"quadrafit"):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import quadrafit
    quadrafit.register()

sys.path.insert(0,str(Path(__file__).resolve().parent))
from doll import create_doll

src = create_doll()
verts = len(src.data.vertices)
assert bpy.ops.object.qf_preset(mode='BIPED') == {'FINISHED'}
cfg = ctx.scene.quadrafit
cfg.thumb = False
cfg.target = 14500
assert cfg.method == 'BIPED' and not cfg.batch
assert bpy.ops.object.quadrafit() == {'FINISHED'}
out = ctx.object
assert out != src and out.get("qf_source") == src and len(src.data.vertices) == verts
rig = out["qf_rig"]
assert len(rig.data.bones) == 16
stats = json.loads(out["quadrafit_stats"])["best"]
print("ANATOMY",stats,flush=True)
assert stats["output"] == [1,2,0] and stats["poles"] < 100
assert not stats["intersections"] and not stats["folds"]
assert stats["rings"]["knee.L"] == 5 and stats["rings"]["elbow.R"] == 5
assert stats["rings"]["eye.L"] >= 3 and stats["rings"]["mouth"] >= 3
assert len(out.data.shape_keys.key_blocks) == 9
assert all(1 <= len(v.groups) <= 4 and abs(sum(g.weight for g in v.groups)-1)<1e-5
           for v in out.data.vertices)
bm = bmesh.new()
bm.from_mesh(out.data)
assert all(e.is_contiguous for e in bm.edges)
assert all(len(f.verts)==4 for f in bm.faces)
assert all(v.is_manifold for v in bm.verts)
assert all(len(v.link_edges)==4 for v in bm.verts if out.data.attributes["qf_rings"].data[v.index].value)
# Every anatomical circuit must have one unique signed label. Longitudinal
# connections between adjacent rings must not look like guided ring edges.
layer = bm.verts.layers.int["qf_rings"]
labels = {v[layer] for v in bm.verts if v[layer]}
assert len(labels) == sum(stats["rings"].values())
assert stats["rings"]["neck"] == 6
assert stats["rings"]["shoulder.L"] == stats["rings"]["shoulder.R"] == 4
for v in bm.verts:
    if v[layer]:
        assert sum(e.other_vert(v)[layer] == v[layer] for e in v.link_edges) == 2
bm.free()
assert bpy.ops.object.qf_patches() == {"FINISHED"}
assert ctx.object["qf_face_paths"] == sum(i < 0 for i in labels)
assert bpy.ops.object.qf_patches() == {"FINISHED"}
assert ctx.object == out
pose = rig.pose.bones["forearm.L"]
pose.rotation_euler.x = .55
ctx.view_layer.update()
coords = np.array([v.co[:] for v in out.evaluated_get(ctx.evaluated_depsgraph_get()).data.vertices])
assert np.max(np.linalg.norm(coords-np.array([v.co[:] for v in out.data.vertices]),axis=1)) > .08
assert .4 < out.data.shape_keys.key_blocks["QF · forearm.L"].value < .6
before = len(bpy.data.objects),len(bpy.data.meshes),len(bpy.data.shape_keys)
assert bpy.ops.object.qf_pose_check() == {'FINISHED'}
assert before == (len(bpy.data.objects),len(bpy.data.meshes),len(bpy.data.shape_keys))
assert abs(pose.rotation_euler.x-.55)<1e-6 and ctx.object == out
report = json.loads(out["qf_pose_report"])
print("POSES",report,flush=True)
assert len(report)==8 and report[0]["hits"]==0 and report[1]["maximum"] > 1.01
assert all(r["minimum"]>0 for r in report)
assert not any(r["hits"] or r["concave"] or r["extreme"] for r in report)
assert bpy.ops.object.qf_rings() == {"FINISHED"}
assert ctx.mode == "EDIT_MESH" and out.data.total_vert_sel > 100
bpy.ops.object.mode_set(mode="OBJECT")
assert bpy.ops.object.qf_pose() == {'FINISHED'} and ctx.mode=='POSE'
bpy.ops.object.mode_set(mode='OBJECT')
print("Biped and deformation tests passed")

# A prominent nose and a shallow mouth are not approximated by the sphere
# above. Verify the tip in object coordinates and both widened shoulder rims.
bpy.ops.object.select_all(action='DESELECT')
ctx.view_layer.objects.active = src
src.hide_set(False)
src.select_set(True)
for v in src.data.vertices:
    x,y,z = v.co
    if z > .46 and y < -.10:
        v.co.y -= float(.088*np.exp(-((x/.052)**2)-((z-.665)/.047)**2))
src.data.update()
assert bpy.ops.object.quadrafit() == {"FINISHED"}
out = ctx.object
def tip(obj):
    return min(v.co.y for v in obj.data.vertices if v.co.z > .55)
print("Projected nose", tip(src), tip(out))
assert abs(tip(src)-tip(out)) < .01
assert not any(r["hits"] or r["concave"] or r["extreme"] for r in json.loads(out["qf_pose_report"]))
assert bpy.ops.object.qf_patches() == {"FINISHED"}
assert ctx.object["qf_face_paths"] == 12
assert bpy.ops.object.qf_patches() == {"FINISHED"}
print("Profile fit and ring checks passed")
