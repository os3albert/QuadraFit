# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the actual quad grid. Keep preview colours off the production mesh."""

from collections import deque
import bmesh
import bpy
import numpy as np
from .parts import array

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


def strips(mesh, width, seed=None, respect_seams=True):
    """Transport a local grid frame across shared edges, stopping at sharp turns."""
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
    good = (
        (size[a] == 4)
        & (size[b] == 4)
        & (material[a] == material[b])
        & (np.sum(normals[a] * normals[b], axis=1) > 0.55)
    )
    twin = np.full(len(ids), -1, int)
    twin[i[good]] = j[good]
    twin[j[good]] = i[good]
    if not np.any(size == 4):
        raise ValueError("Servono quad. Esegui prima la retopologia")
    rgb = np.tile(np.array([0.18, 0.18, 0.20, 1], np.float32), (len(size), 1))
    labels = np.full(len(size), -1, int)
    offsets = ((1, 0), (0, 1), (-1, 0), (0, -1))
    patches = 0
    for root in np.flatnonzero(size == 4):
        if labels[root] >= 0:
            continue
        queue = deque([(root, 0, 0, 0)])
        claimed = set()
        members = []
        exclude = set()
        while queue:
            face, x, y, turn = queue.popleft()
            if labels[face] != -1 or (x, y) in claimed:
                continue
            members.append(face)
            claimed.add((x, y))
            labels[face] = -2
            for side in range(4):
                t = twin[start[face] + side]
                if t < 0:
                    continue
                neighbor = owner[t]
                if labels[neighbor] >= 0:
                    exclude.add(int(labels[neighbor]))
                    continue
                d = (side + turn) % 4
                dx, dy = offsets[d]
                xx, yy = x + dx, y + dy
                if -width // 2 < xx <= width // 2 and -width // 2 < yy <= width // 2:
                    queue.append((neighbor, xx, yy, (d + 2 - (t - start[neighbor])) % 4))
        candidates = [(patches + k) % len(PALETTE) for k in range(len(PALETTE))]
        color = next((k for k in candidates if k not in exclude), candidates[0])
        rgb[members] = PALETTE[color]
        labels[members] = color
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
    groups = mesh.attributes.get("qf_face_rings")
    if seed is None and groups and groups.domain == "FACE" and groups.data_type == "INT":
        tags = array(groups.data,"value")
        for group, color in enumerate(((.06,.7,.65),(.06,.7,.65),(.92,.26,.4))):
            selected = (tags > group*10) & (tags < (group+1)*10) & (size == 4)
            rgb[selected,:3] = np.asarray(color) * np.where(tags[selected,None]%2,1.,.75)
    return rgb[owner], patches, int((size != 4).sum()), counts, closed


class OBJECT_OT_qf_patches(bpy.types.Operator):
    bl_idname = "object.qf_patches"
    bl_label = "Patch e flussi"
    bl_options = {"UNDO"}
    bl_description = (
        "Colora una copia temporanea. In Edit Mode evidenzia i due flussi del quad attivo"
    )

    @classmethod
    def poll(cls, ctx):
        return (
            ctx.object
            and ctx.object.type == "MESH"
            and (
                ctx.mode == "OBJECT" or (ctx.mode == "EDIT_MESH" and len(ctx.objects_in_mode) == 1)
            )
        )

    def execute(self, ctx):
        obj = ctx.object
        space = ctx.space_data if ctx.space_data and ctx.space_data.type == "VIEW_3D" else None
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
            colors, n, other, counts, closed = strips(
                obj.data, cfg.patch_width, seed, cfg.patch_seams
            )
        except ValueError as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        if seed is not None:
            bpy.ops.object.mode_set(mode="OBJECT")
        mesh = obj.data.copy()
        view = bpy.data.objects.new("QuadraFit · Analisi", mesh)
        try:
            attr = mesh.color_attributes.new(name="QF_Patch", type="BYTE_COLOR", domain="CORNER")
            attr.data.foreach_set("color", colors.ravel())
            mesh.color_attributes.active_color = attr
            mesh.update()
            ctx.collection.objects.link(view)
            view.matrix_world = obj.matrix_world.copy()
            view["qf_view_src"] = obj
            view["qf_edit"] = seed is not None
            view["qf_groups"] = n
            view["qf_nonquad"] = other
            if counts:
                view["qf_strips"] = counts
                view["qf_closed"] = closed
            view.show_wire = view.show_all_edges = True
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
