# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the actual quad grid. Keep preview colours off the production mesh."""

import json
import time
import bmesh
import bpy
import numpy as np
from .parts import array
from .paths import principal

PALETTE = np.array(
    [
        (0.08, 0.68, 0.64, 1),
        (0.98, 0.50, 0.20, 1),
        (0.38, 0.60, 0.97, 1),
        (0.77, 0.85, 0.25, 1),
        (0.91, 0.26, 0.38, 1),
        (0.62, 0.44, 0.89, 1),
        (0.95, 0.79, 0.38, 1),
        (0.26, 0.76, 0.44, 1),
    ],
    dtype=np.float32,
)


def strips(mesh, width, seed=None, respect_seams=True, details=None, mirror_axis=None):
    """Trace principal edges in Object Mode or both active strips in Edit Mode."""
    size = array(mesh.polygons, "loop_total")
    start = array(mesh.polygons, "loop_start")
    ids = array(mesh.loops, "edge_index")
    normals = array(mesh.polygons, "normal", 3, np.float32)
    material = array(mesh.polygons, "material_index")
    owner = np.repeat(np.arange(len(size)), size)
    degree = np.bincount(ids, minlength=len(mesh.edges))
    protected = array(mesh.edges, "use_edge_sharp", dtype=np.bool_)
    if respect_seams:
        protected |= array(mesh.edges, "use_seam", dtype=np.bool_)
    edge = np.flatnonzero((degree == 2) & ~protected)
    first = (degree.cumsum() - degree)[edge]
    order = ids.argsort()
    i, j = order[first], order[first + 1]
    a, b = owner[i], owner[j]
    smooth = np.sum(normals[a] * normals[b], axis=1) > 0.55
    rings = mesh.attributes.get("qf_rings")
    if rings and rings.domain == "POINT" and rings.data_type == "INT":
        labels = array(rings.data, "value")
        if (labels < 0).any():  # Signed per-circuit labels from Bipede FK.
            pair = labels[array(mesh.edges, "vertices", 2)[edge]]
            smooth |= (pair[:, 0] != 0) & (pair[:, 0] == pair[:, 1])
    good = (
        (size[a] == 4)
        & (size[b] == 4)
        & (material[a] == material[b])
        & smooth
    )
    twin = np.full(len(ids), -1, int)
    twin[i[good]] = j[good]
    twin[j[good]] = i[good]
    if not np.any(size == 4):
        raise ValueError("Servono quad. Esegui prima la retopologia")
    rgb = np.tile(np.array([0.18, 0.18, 0.20, 1], np.float32), (len(size), 1))
    groups = mesh.attributes.get("qf_face_rings")
    tags = (
        array(groups.data, "value")
        if groups and groups.domain == "FACE" and groups.data_type == "INT"
        else None
    )
    cuts = np.zeros(len(mesh.edges), bool)
    if seed is None:
        barriers = protected.copy()
        barriers[edge[material[a] != material[b]]] = True
        kinds, paths = principal(
            mesh, width, size, start, owner, ids, twin, tags, mirror_axis, barriers
        )
        cuts = kinds > 0
        if details is not None:
            details.update(kinds=kinds, paths=paths)
    # Grow regions inside the main flow network. Smaller faces of the same
    # connected cell stay together even if Blender renumbers the polygons.
    regions = np.full(len(size), -1, np.int32)
    patches = 0
    if seed is None:
        fences = (twin < 0) | cuts[ids]
        if tags is not None:
            fences |= tags[owner] != tags[owner[twin]]
        palette = np.full(len(size), -1, np.int32)
        corners = np.bincount(owner, weights=fences, minlength=len(size))
        quads = np.flatnonzero(size == 4)
        across = np.full(len(ids), -1, int)
        across[i] = b
        across[j] = a
        for root in quads[np.argsort(-corners[quads], kind="stable")]:
            if regions[root] >= 0:
                continue
            members = [root]
            regions[root] = patches
            exclude = set()
            # A large open region with no through paths still needs local
            # patches. Cap growth without cutting a tagged facial strip.
            limit = (
                len(size) if tags is not None and tags[root] > 0 else 4 * width * width
            )
            for face in members:
                for side in range(start[face], start[face] + 4):
                    neighbor = across[side]
                    if neighbor < 0:
                        continue
                    if palette[neighbor] >= 0:
                        exclude.add(int(palette[neighbor]))
                    if (
                        not fences[side]
                        and regions[neighbor] < 0
                        and len(members) < limit
                    ):
                        regions[neighbor] = patches
                        members.append(neighbor)
            candidates = [(patches + k) % len(PALETTE) for k in range(len(PALETTE))]
            color = next((k for k in candidates if k not in exclude), candidates[0])
            rgb[members] = PALETTE[color]
            palette[members] = color
            patches += 1
    counts, closed = [], []
    if seed is not None:
        if not 0 <= seed < len(size) or size[seed] != 4:
            raise ValueError("Attiva una faccia a quattro lati")
        rgb[:, :3] *= 0.33
        for direction, color in enumerate(((1, 0.12, 0.02, 1), (0.04, 0.78, 1, 1))):
            # A quad strip follows opposite edges. A closed circuit returns
            # to its initial directed side. Do not walk it a second time.
            visited = set()
            band = {seed}
            circuit = False
            for side in (direction, direction + 2):
                initial = loop = start[seed] + side
                while loop not in visited and twin[loop] >= 0:
                    visited.add(loop)
                    opposite = twin[loop]
                    f = owner[opposite]
                    band.add(f)
                    rgb[f] = color
                    loop = start[f] + (opposite - start[f] + 2) % 4
                if loop == initial and twin[initial] >= 0:
                    circuit = True
                    break
            # The original public property excludes the active white quad.
            counts.append(len(band) - 1)
            closed.append(int(circuit))
        rgb[seed] = (1, 1, 1, 1)
    if details is not None:
        details.update(regions=regions)
    if seed is None and tags is not None:
        for group, color in enumerate(
            ((0.06, 0.7, 0.65), (0.06, 0.7, 0.65), (0.92, 0.26, 0.4))
        ):
            selected = (tags > group * 10) & (tags < (group + 1) * 10) & (size == 4)
            rgb[selected, :3] = np.asarray(color) * np.where(
                tags[selected, None] % 2, 1.0, 0.75
            )
    return rgb[owner], patches, int((size != 4).sum()), counts, closed


# Draw only on the active inspection copy. The cache contains no scene objects.
_handle = None
_cache = {}
LINE_COLORS = {
    1: (1.0, 0.51, 0.035, 1),
    2: (0.04, 0.84, 1.0, 1),
    3: (1.0, 0.16, 0.52, 1),
}


def draw_paths():
    import gpu
    from gpu_extras.batch import batch_for_shader

    ctx = bpy.context
    view = ctx.active_object
    if (
        not view
        or view.type != "MESH"
        or view.mode != "OBJECT"
        or not view.get("qf_view_src")
    ):
        return
    if (
        view.get("qf_layer") not in {"FLOW", "BOTH"}
        or not ctx.space_data.overlay.show_overlays
        or not view.visible_get(viewport=ctx.space_data)
    ):
        return
    mesh = view.data
    key = (mesh.as_pointer(), view.get("qf_token"), len(mesh.edges))
    if _cache.get("key") != key:
        layer = mesh.attributes.get(view["qf_path_attr"])
        if not layer or layer.domain != "EDGE" or layer.data_type != "INT":
            return
        kind = array(layer.data, "value")
        edges = array(mesh.edges, "vertices", 2)
        points = array(mesh.vertices, "co", 3, np.float32)
        normals = array(mesh.vertices, "normal", 3, np.float32)
        # Lift the lines slightly to keep them visible over Blender's wire grid.
        length = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1)
        scale = np.full(len(points), np.inf)
        np.minimum.at(scale, edges.ravel(), np.repeat(length, 2))
        points += normals * (np.where(np.isfinite(scale), scale, 0) * 0.023)[:, None]
        shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
        batches = [
            (
                k,
                batch_for_shader(
                    shader, "LINES", {"pos": points}, indices=edges[kind == k]
                ),
            )
            for k in LINE_COLORS
            if (kind == k).any()
        ]
        _cache.update(key=key, batches=batches, shader=shader)
    shader = _cache["shader"]
    previous = gpu.state.depth_test_get()
    mask = gpu.state.depth_mask_get()
    try:
        gpu.state.depth_test_set("LESS_EQUAL")
        gpu.state.depth_mask_set(False)
        with gpu.matrix.push_pop():
            gpu.matrix.multiply_matrix(view.matrix_world)
            shader.bind()
            shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
            for outline in (True, False):
                for kind, batch in _cache["batches"]:
                    shader.uniform_float(
                        "lineWidth", (3.3 if kind != 2 else 2.5) + (2 if outline else 0)
                    )
                    shader.uniform_float(
                        "color",
                        (0.012, 0.025, 0.04, 1) if outline else LINE_COLORS[kind],
                    )
                    batch.draw(shader)
    finally:
        gpu.state.depth_mask_set(mask)
        gpu.state.depth_test_set(previous)


def register_draw():
    global _handle
    if not bpy.app.background and _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(
            draw_paths, (), "WINDOW", "POST_VIEW"
        )


def unregister_draw():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
    _cache.clear()


def set_layer(view, layer):
    mesh = view.data
    attr = mesh.color_attributes[
        view["qf_base_attr" if layer == "FLOW" else "qf_fill_attr"]
    ]
    mesh.color_attributes.active_color = attr
    view["qf_layer"] = layer
    mesh.update()


class OBJECT_OT_qf_layer(bpy.types.Operator):
    bl_idname = "object.qf_layer"
    bl_label = "Vista dei flussi"
    bl_options = {"UNDO"}
    layer: bpy.props.EnumProperty(
        items=[
            ("FLOW", "Flussi", "Solo percorsi principali"),
            ("BOTH", "Insieme", "Sovrapponi i percorsi alle patch"),
            ("PATCH", "Patch", "Solo regioni colorate"),
        ]
    )

    @classmethod
    def poll(cls, ctx):
        return (
            ctx.mode == "OBJECT"
            and ctx.object
            and ctx.object.get("qf_path_attr") is not None
        )

    def execute(self, ctx):
        set_layer(ctx.object, self.layer)
        if ctx.area:
            ctx.area.tag_redraw()
        return {"FINISHED"}


class OBJECT_OT_qf_patches(bpy.types.Operator):
    bl_idname = "object.qf_patches"
    bl_label = "Patch e flussi"
    bl_options = {"UNDO"}
    bl_description = "Colora una copia temporanea. In Edit Mode evidenzia i due flussi del quad attivo"

    @classmethod
    def poll(cls, ctx):
        return (
            ctx.object
            and ctx.object.type == "MESH"
            and (
                ctx.mode == "OBJECT"
                or (ctx.mode == "EDIT_MESH" and len(ctx.objects_in_mode) == 1)
            )
        )

    def execute(self, ctx):
        obj = ctx.object
        space = (
            ctx.space_data
            if ctx.space_data and ctx.space_data.type == "VIEW_3D"
            else None
        )
        if obj.get("qf_view_src"):
            source = obj["qf_view_src"]
            if source.name not in ctx.view_layer.objects:
                self.report({"WARNING"}, "Sorgente fuori dal livello di vista")
                return {"CANCELLED"}
            if obj.mode == "EDIT":
                bpy.ops.object.mode_set(mode="OBJECT")
            if space and "qf_shading" in obj:
                space.shading.color_type = obj["qf_color"]
                space.shading.type = obj["qf_shading"]
                space.overlay.show_overlays = obj["qf_overlay"]
                space.overlay.show_outline_selected = obj["qf_outline"]
            edit = obj["qf_edit"]
            mesh = obj.data
            _cache.clear()
            bpy.data.objects.remove(obj, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
            source.hide_set(False)
            source.select_set(True)
            ctx.view_layer.objects.active = source
            if edit:
                bpy.ops.object.mode_set(mode="EDIT")
            return {"FINISHED"}
        seed = None
        if ctx.mode == "EDIT_MESH":
            bm = bmesh.from_edit_mesh(obj.data)
            bm.faces.index_update()
            active = bm.faces.active
            if not active or not active.select or len(active.verts) != 4:
                self.report({"WARNING"}, "Seleziona un quad in modalità facce")
                return {"CANCELLED"}
            seed = active.index
            obj.update_from_editmode()
        try:
            cfg = ctx.scene.quadrafit
            details = {}
            mirror_axis = None
            try:
                mirror = (
                    json.loads(obj.get("quadrafit_stats", "{}"))
                    .get("settings", {})
                    .get("mirror")
                )
                if mirror in ("x", "y", "z"):
                    mirror_axis = "xyz".index(mirror)
            except (TypeError, ValueError, AttributeError):
                pass
            colors, n, other, counts, closed = strips(
                obj.data, cfg.patch_width, seed, cfg.patch_seams, details, mirror_axis
            )
        except ValueError as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        if seed is not None:
            bpy.ops.object.mode_set(mode="OBJECT")
        mesh = obj.data.copy()
        view = bpy.data.objects.new("QuadraFit · Analisi", mesh)
        try:
            attr = mesh.color_attributes.new(
                name="QF_Patch", type="BYTE_COLOR", domain="CORNER"
            )
            attr.data.foreach_set("color", colors.ravel())
            mesh.color_attributes.active_color = attr
            mesh.update()
            ctx.collection.objects.link(view)
            view.matrix_world = obj.matrix_world.copy()
            view["qf_view_src"] = obj
            view["qf_edit"] = seed is not None
            view["qf_groups"] = n
            view["qf_nonquad"] = other
            if seed is None:
                view["qf_fill_attr"] = attr.name
                path_attr = mesh.attributes.new("QF_Main", "INT", "EDGE")
                path_attr.data.foreach_set("value", details["kinds"])
                view["qf_path_attr"] = path_attr.name
                region = mesh.attributes.new("QF_Region", "INT", "FACE")
                region.data.foreach_set("value", details["regions"])
                view["qf_token"] = str(time.monotonic_ns())
                view["qf_cycles"] = sum(
                    int(closed) for _, closed, _ in details["paths"]
                )
                view["qf_open"] = len(details["paths"]) - view["qf_cycles"]
                view["qf_face_paths"] = sum(
                    kind == 3 for _, _, kind in details["paths"]
                )
                view["qf_rim"] = bool((details["kinds"] == 3).any())
                base = mesh.color_attributes.new(
                    name="QF_PatchFlow", type="BYTE_COLOR", domain="CORNER"
                )
                neutral = np.tile(
                    np.array([0.20, 0.29, 0.39, 1], np.float32), (len(colors), 1)
                )
                sizes = array(mesh.polygons, "loop_total")
                neutral[np.repeat(sizes != 4, sizes)] = (0.18, 0.18, 0.20, 1)
                tags = mesh.attributes.get("qf_face_rings")
                if tags and tags.domain == "FACE" and tags.data_type == "INT":
                    facial = np.repeat(
                        array(tags.data, "value") > 0,
                        array(mesh.polygons, "loop_total"),
                    )
                    neutral[facial] = colors[facial]
                base.data.foreach_set("color", neutral.ravel())
                view["qf_base_attr"] = base.name
                set_layer(view, "FLOW" if details["paths"] else "PATCH")
            if counts:
                view["qf_strips"] = counts
                view["qf_closed"] = closed
            view.show_all_edges = True
            view.show_wire = seed is not None or len(mesh.polygons) < 3500
            view.hide_render = True
            if space:
                view["qf_color"] = space.shading.color_type
                view["qf_shading"] = space.shading.type
                view["qf_overlay"] = space.overlay.show_overlays
                view["qf_outline"] = space.overlay.show_outline_selected
                space.shading.type = "SOLID"
                space.shading.color_type = "VERTEX"
                space.overlay.show_overlays = True
                space.overlay.show_outline_selected = False
            obj.hide_set(True)
            ctx.view_layer.objects.active = view
            # Keep the active preview deselected for neutral wire colours.
            view.select_set(False)
        except Exception:
            bpy.data.objects.remove(view, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            obj.hide_set(False)
            ctx.view_layer.objects.active = obj
            obj.select_set(True)
            if seed is not None:
                bpy.ops.object.mode_set(mode="EDIT")
            raise
        return {"FINISHED"}
