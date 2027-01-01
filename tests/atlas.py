# SPDX-License-Identifier: GPL-3.0-or-later
"""Test separate and integrated colour recovery and the two grid directions."""

import sys
from pathlib import Path
import bpy
import bmesh
import numpy as np

ctx = bpy.context
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if not hasattr(ctx.scene, "quadraclean"):
    import quadraclean

    quadraclean.register()
if not hasattr(ctx.scene, "quadrafit"):
    import quadrafit

    quadrafit.register()

bpy.ops.mesh.primitive_grid_add(x_subdivisions=20, y_subdivisions=12)
grid = ctx.object
assert bpy.ops.object.qf_patches() == {"FINISHED"}
view = ctx.object
assert view["qf_groups"] > 1 and view["qf_nonquad"] == 0 and view.hide_render
assert len(view.data.color_attributes) > 0
assert bpy.ops.object.qf_patches() == {"FINISHED"}
assert ctx.object == grid and not grid.data.color_attributes
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_mode(type="FACE")
bm = bmesh.from_edit_mesh(grid.data)
bm.faces.ensure_lookup_table()
bm.faces.active = bm.faces[110]
assert bpy.ops.object.qf_patches() == {"FINISHED"}
assert sorted(ctx.object["qf_strips"]) == [11, 19]
assert bpy.ops.object.qf_patches() == {"FINISHED"}
assert grid.mode == "EDIT"
bpy.ops.object.mode_set(mode="OBJECT")

bpy.ops.mesh.primitive_cube_add()
src = ctx.object
mat = bpy.data.materials.new("Test")
mat.use_nodes = True
src.data.materials.append(mat)
nodes = mat.node_tree.nodes
shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
tex = nodes.new("ShaderNodeTexImage")
img = bpy.data.images.new("source", width=16, height=16)
tex.image = img
tex.interpolation = "Cubic"
rgb = np.array([0.24, 0.47, 0.86, 1], np.float32)
img.pixels.foreach_set(np.tile(rgb, 16 * 16))
img.update()
mat.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
cfg = ctx.scene.quadraclean
cfg.resolution = "512"
cfg.voxels = 48
assert bpy.ops.object.qc_texture(voxel=True) == {"FINISHED"}
copy = ctx.object
assert copy != src and src.hide_get() and len(src.data.polygons) == 6
assert len(copy.data.polygons) > 50 and copy.hide_render and copy.data.uv_layers.active


def check(out):
    image = out.data.materials[0].node_tree.nodes.active.image
    assert image.packed_file and image != img
    buf = np.empty(512 * 512 * 4, np.float32)
    image.pixels.foreach_get(buf)
    assert (np.max(abs(buf.reshape(-1, 4) - rgb), axis=1) < 0.01).mean() > 0.45


check(copy)
while copy.data.uv_layers:
    copy.data.uv_layers.remove(copy.data.uv_layers[0])
cfg.reference = src
assert bpy.ops.object.qc_texture() == {"FINISHED"}
check(ctx.object)
assert not copy.data.uv_layers and len(copy.data.polygons) == len(ctx.object.data.polygons)
if hasattr(ctx.scene, "quadratexture"):
    ctx.scene.quadratexture.resolution = "512"
    assert bpy.ops.object.qt_texture() == {"FINISHED"}
    check(ctx.object)
    print("Standalone texture passed")
print("Atlas and quad strip tests passed", bpy.app.version_string)
