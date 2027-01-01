# SPDX-License-Identifier: GPL-3.0-or-later
"""Marked garment borders, circular quad strips and texture sampling after remeshing."""

from pathlib import Path
import sys

import bpy
import bmesh
import numpy as np

ctx = bpy.context
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(ctx.scene, "quadrafit"):
    from bl_ext.user_default import quadrafit, quadrazone as zone, quadraclean as clean
else:
    import quadrafit
    import quadrazone as zone
    import quadraclean as clean

    for package in (quadrafit, zone, clean):
        package.register()


def trace(obj, index):
    assert ctx.object == obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    bm = bmesh.from_edit_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.faces[index].select_set(True)
    bm.faces.active = bm.faces[index]
    assert bpy.ops.object.qf_patches() == {"FINISHED"}
    preview = ctx.object
    bands = sorted(
        (length + 1, bool(closed))
        for length, closed in zip(preview["qf_strips"], preview["qf_closed"])
    )
    assert bpy.ops.object.qf_patches() == {"FINISHED"}
    assert ctx.object == obj and ctx.mode == "EDIT_MESH"
    bpy.ops.object.mode_set(mode="OBJECT")
    return bands


def marks(mesh):
    # Compare endpoints as well as counts, since edges are renumbered by extraction.
    layer = mesh.attributes.get("qf_flow")
    return {
        tuple(sorted(tuple(mesh.vertices[v].co) for v in edge.vertices)): (
            edge.use_seam,
            edge.use_edge_sharp,
            layer.data[edge.index].value if layer else 0,
        )
        for edge in mesh.edges
    }


def check_bands():
    bpy.ops.mesh.primitive_torus_add(major_segments=48, minor_segments=12)
    watch = ctx.object
    bands = trace(watch, 1)
    assert bands == [(12, True), (48, True)]
    print("Watch bezel", bands)
    # Open tube with two longitudinal UV seams. Each half is one sleeve panel.
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, end_fill_type="NOTHING")
    sleeve = ctx.object
    for e in sleeve.data.edges:
        if all(abs(sleeve.data.vertices[v].co.x) < 1e-5 for v in e.vertices):
            e.use_seam = True
    assert sum(e.use_seam for e in sleeve.data.edges) == 2
    assert trace(sleeve, 2) == [(1, False), (12, False)]
    ctx.scene.quadrafit.patch_seams = False
    assert trace(sleeve, 2) == [(1, False), (24, True)]
    ctx.scene.quadrafit.patch_seams = True


def check_marks():
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=16, y_subdivisions=10)
    panel = ctx.object
    mesh = panel.data
    guide = mesh.attributes.new(name="qf_flow", type="INT", domain="EDGE")
    for e in mesh.edges:
        a, b = [mesh.vertices[i].co for i in e.vertices]
        if max(abs(a.x), abs(b.x)) < 1e-5:
            e.use_seam = True
        if max(abs(a.x - 0.5), abs(b.x - 0.5)) < 1e-5:
            e.use_edge_sharp = True
        if max(abs(a.y), abs(b.y)) < 1e-5:
            guide.data[e.index].value = 1
    original = marks(mesh)
    assert np.sum(list(original.values()), axis=0).tolist() == [10, 10, 16]
    for partial in (False, True):
        mask = np.array([not partial or f.center.y > -0.4 for f in mesh.polygons])
        zone.select(panel, mask)
        assert bpy.ops.object.qz_extract() == {"FINISHED"}
        piece = ctx.object
        result = marks(piece.data)
        assert result == {key: original[key] for key in result}
        if not partial:
            assert result == original
            print("Panel marks", np.sum(list(result.values()), axis=0).tolist())
            seed = next(f.index for f in piece.data.polygons if f.center.x < -0.75)
            assert trace(piece, seed) == [(8, False), (10, False)]
            assert bpy.ops.object.qc_copy(relax=True) == {"FINISHED"}
            assert marks(ctx.object.data) == original
            assert bpy.ops.object.qc_original() == {"FINISHED"}
        assert bpy.ops.object.qz_back() == {"FINISHED"}
        assert marks(panel.data) == original


def check_separated():
    p = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    mesh = bpy.data.meshes.new("Panels")
    mesh.from_pydata(
        p + [(x + 1, y, z) for x, y, z in p], [], [(0, 1, 2, 3), (4, 5, 6, 7)]
    )
    mesh.update()
    e = next(e for e in mesh.edges if set(e.vertices) == {1, 2})
    e.use_seam = True
    guide = mesh.attributes.new(name="qf_flow", type="INT", domain="EDGE")
    guide.data[e.index].value = 1
    obj = bpy.data.objects.new("Panels", mesh)
    ctx.collection.objects.link(obj)
    clean.activate(ctx, obj)
    for protect, n in [(True, 8), (False, 6)]:
        ctx.scene.quadrazone.seams = protect
        ctx.scene.quadraclean.protect_seams = protect
        zone.select(obj, np.ones(2, bool))
        assert bpy.ops.object.qz_extract() == {"FINISHED"}
        part = ctx.object.data
        assert len(part.vertices) == n
        assert sum(e.use_seam for e in part.edges) == 1
        assert sum(i.value for i in part.attributes["qf_flow"].data) == 1
        assert bpy.ops.object.qz_back() == {"FINISHED"}
        assert bpy.ops.object.qc_copy() == {"FINISHED"}
        assert len(ctx.object.data.vertices) == n
        assert bpy.ops.object.qc_original() == {"FINISHED"}
        assert len(mesh.vertices) == 8
    ctx.scene.quadrazone.seams = True
    ctx.scene.quadraclean.protect_seams = True


def check_color():
    red = [1.0, 0.0, 0.0]
    blue = [0.0, 0.0, 1.0]
    texels = np.array([[red, blue], [red, blue]])
    sample = clean.atlas.sample
    for mode, expected in [
        ("REPEAT", [blue, red, blue, red]),
        ("EXTEND", [red, red, blue, blue]),
        ("MIRROR", [red, red, blue, blue]),
        ("CLIP", [[0.0, 0.0, 0.0], red, blue, [0.0, 0.0, 0.0]]),
    ]:
        coords = np.array([[x, 0.5] for x in (-0.25, 0.25, 0.75, 1.25)])
        for interpolation in ("Closest", "Linear"):
            assert np.allclose(sample(texels, coords, mode, interpolation), expected)
    assert np.allclose(
        sample(texels, np.array([[0.45, 0.5]]), "EXTEND", "Closest"), [red]
    )
    assert np.allclose(
        sample(texels, np.array([[0.45, 0.5]]), "EXTEND", "Linear"), [[0.6, 0, 0.4]]
    )
    assert np.allclose(sample(texels, np.array([[0, 0.5]]), "REPEAT"), [[0.5, 0, 0.5]])
    bpy.ops.mesh.primitive_cube_add()
    src = ctx.object
    mat = bpy.data.materials.new("Seam colour")
    mat.use_nodes = True
    src.data.materials.append(mat)
    nodes = mat.node_tree.nodes
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    tex = nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.new("Two colours", width=2, height=2)
    tex.image = img
    tex.extension = "EXTEND"
    img.pixels.foreach_set(np.array([1, 0, 0, 1, 0, 0, 1, 1] * 2, np.float32))
    img.update()
    mat.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
    uv = src.data.uv_layers.active
    uv.uv.foreach_set(
        "vector", np.tile(np.array([0.0, 0.5], np.float32), len(src.data.loops))
    )
    # Leave the blue working map open. Both Voxel operators must keep
    # sampling the red render layer even after the evaluated mesh changes.
    uv.active_render = True
    working = src.data.uv_layers.new(name="Working")
    working.uv.foreach_set(
        "vector", np.tile(np.array([1.0, 0.5], np.float32), len(src.data.loops))
    )
    src.data.uv_layers.active_index = 1
    assert src.data.uv_layers[0].active_render
    src.data.update()
    cfg = ctx.scene.quadraclean
    cfg.resolution = "512"
    cfg.voxels = 48
    assert bpy.ops.object.qc_texture(voxel=True) == {"FINISHED"}
    image = ctx.object.data.materials[0].node_tree.nodes.active.image
    buf = np.empty(512 * 512 * 4, np.float32)
    image.pixels.foreach_get(buf)
    rgb = buf.reshape(-1, 4)[:, :3]
    sampled = rgb[rgb.max(1) > 0.01]
    print(
        "EXTEND",
        "pixels",
        len(sampled),
        "median",
        np.median(sampled, axis=0),
        "blue",
        int((sampled[:, 2] > 0.01).sum()),
        flush=True,
    )
    assert len(sampled) > 100000 and np.allclose(sampled, red)
    if hasattr(ctx.scene, "quadratexture"):
        clean.activate(ctx, src)
        settings = ctx.scene.quadratexture
        settings.resolution = "512"
        settings.voxels = 48
        assert bpy.ops.object.qt_texture(voxel=True) == {"FINISHED"}
        output = ctx.object.data.materials[0].node_tree.nodes.active.image
        second = np.empty_like(buf)
        output.pixels.foreach_get(second)
        rgb = second.reshape(-1, 4)[:, :3]
        assert (rgb[:, 0] > 0.99).sum() > 100000 and rgb[:, 2].max() == 0
        print("Standalone sampler passed")


check_bands()
check_marks()
check_separated()
check_color()


def check_flap_and_maps():
    # 12 panels, fold at x=10, two faces of return.
    coords = np.array(
        [(min(i, 10), j, max(i - 10, 0)) for i in range(13) for j in (0, 1)], float
    )
    q = np.array([[2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1] for i in range(12)])
    g = zone.Graph(
        coords, q.ravel(), np.full(12, 4), np.zeros(12, int), np.zeros(48, bool)
    )
    assert np.array_equal(g.region(1, 1, 35, 3), np.arange(12) < 10)
    assert np.array_equal(g.region(11, 1, 35, 3), np.arange(12) >= 10)
    assert g.region(1, 1, 180, 3).all()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.mesh.primitive_cube_add()
    src = bpy.context.object
    me = src.data
    uv = me.uv_layers
    uv.active.name = "Display"
    uv.new(name="Color")
    uv["Color"].active_render = True
    uv.active_index = 0
    for l in uv["Display"].data:
        l.uv = (0.25, 0.5)
    for l in uv["Color"].data:
        l.uv = (0.75, 0.5)
    mat = bpy.data.materials.new("a")
    mat.use_nodes = True
    me.materials.append(mat)
    img = bpy.data.images.new("source", width=2, height=1)
    img.pixels.foreach_set(np.array([1, 0, 0, 1, 0, 1, 0, 1], np.float32))
    img.update()
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest"
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    mat.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
    tgt = src.copy()
    tgt.data = me.copy()
    bpy.context.collection.objects.link(tgt)
    bpy.context.view_layer.objects.active = tgt
    src.select_set(False)
    tgt.select_set(True)
    clean.atlas.unwrap(tgt.data, 128)
    out, _ = clean.atlas.bake(src, me, tgt, 128)

    r, g, b = out[:, :3].sum(0)
    print("Render UV", r, g, b)
    assert r == b == 0 and g > 1000
    tex.interpolation = "Cubic"
    smooth, _ = clean.atlas.bake(src, me, tgt, 128)
    visible = out[:, 1] > 0.99
    assert np.allclose(smooth[visible, :3], [1/3, 2/3, 0], atol=1.e-6)
    print("Cubic atlas", visible.sum(), smooth[visible, :3].mean(0))
    tex.interpolation = "Closest"
    # Leave an earlier Principled node and its image connected to each other,
    # but only the second shader reaches the active output (via a reroute).
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    output = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    live = nodes.new("ShaderNodeBsdfPrincipled")
    live_tex = nodes.new("ShaderNodeTexImage")
    live_tex.image = img
    live_tex.interpolation = "Closest"
    uv_node = nodes.new("ShaderNodeUVMap")
    uv_node.uv_map = "Display"
    reroute = nodes.new("NodeReroute")
    links.new(uv_node.outputs["UV"], live_tex.inputs["Vector"])
    links.new(live_tex.outputs["Color"], live.inputs["Base Color"])
    links.new(live.outputs[0], reroute.inputs[0])
    links.new(reroute.outputs[0], output.inputs["Surface"])
    connected, _ = clean.atlas.bake(src, me, tgt, 128)
    r, g, b = connected[:, :3].sum(0)
    print("Connected shader", r, g, b)
    assert g == b == 0 and r > 1000
    # The active UV override and RGB feed can each cross several reroutes.
    for source, target in [(uv_node.outputs["UV"], live_tex.inputs["Vector"]),
                           (live_tex.outputs["Color"], live.inputs["Base Color"])]:
        for _ in range(2):
            via = nodes.new("NodeReroute")
            links.new(source, via.inputs[0])
            source = via.outputs[0]
        links.new(source, target)
        actual, _ = clean.atlas.bake(src, me, tgt, 128)
        assert np.array_equal(connected, actual)
        print("Rerouted atlas", target.name, "identical pixels", len(actual))
    links.new(live_tex.outputs["Alpha"], live.inputs["Base Color"])
    try:
        clean.atlas.sources(src, me, [0])
    except ValueError:
        pass
    else:
        raise AssertionError("Alpha mistaken for Color")
    links.new(shader.outputs[0], output.inputs["Surface"])
    nodes.remove(live_tex)
    nodes.remove(live)
    nodes.remove(uv_node)
    nodes.remove(reroute)
    # Override on just one material, reusing the same image.
    other = mat.copy()
    me.materials.append(other)
    for face in list(me.polygons)[:3]:
        face.material_index = 1
    nodes = other.node_tree.nodes
    tex = next(n for n in nodes if n.type == "TEX_IMAGE")
    mapping = nodes.new("ShaderNodeUVMap")
    mapping.uv_map = "Display"
    other.node_tree.links.new(mapping.outputs["UV"], tex.inputs["Vector"])
    me.update()
    mixed, _ = clean.atlas.bake(src, me, tgt, 128)
    r, g, b = mixed[:, :3].sum(0)
    print("Two maps", r, g, b)
    assert r > 500 and g > 500 and b == 0
    mapping.uv_map = "Unknown"
    try:
        clean.atlas.bake(src, me, tgt, 128)
    except ValueError as exc:
        assert "Unknown" in str(exc)
    else:
        raise AssertionError("Missing UV map silently replaced")
    assert uv.active.name == "Display" and uv["Color"].active_render


def check_folded_hole():
    bpy.ops.mesh.primitive_cube_add()
    obj = ctx.object
    for v in obj.data.vertices:
        v.co.z *= 0.1
    obj.data.update()
    mask = np.ones(6, bool)
    mask[next(p.index for p in obj.data.polygons if p.normal.x > 0.9)] = False
    zone.select(obj, mask)
    cfg = ctx.scene.quadrazone
    cfg.hole_percent = 10
    cfg.angle = 35
    status = bpy.ops.mesh.qz_fill()
    print("Folded fill", status, obj.data.total_face_sel)
    assert status == {"CANCELLED"} and obj.data.total_face_sel == 5
    cfg.angle = 180
    assert bpy.ops.mesh.qz_fill() == {"FINISHED"} and obj.data.total_face_sel == 6
    bpy.ops.object.mode_set(mode="OBJECT")


check_folded_hole()
check_flap_and_maps()
print("Seam regressions passed", bpy.app.version_string)
