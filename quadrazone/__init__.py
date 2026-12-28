# SPDX-License-Identifier: GPL-3.0-or-later
"""Interactive region selection on the base cage with optional QuadraFit handoff."""

import bpy
import bmesh
import numpy as np
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty, PointerProperty
from bpy_extras import view3d_utils
from mathutils.bvhtree import BVHTree
from .regions import Graph


class QZSettings(bpy.types.PropertyGroup):
    accumulate: BoolProperty(
        name="Mantieni selezione",
        default=True,
        description="Aggiungi ogni clic alle facce esistenti, anche dopo aver cambiato le impostazioni",
    )
    threshold: FloatProperty(
        name="Soglia densità",
        default=0.68,
        min=0,
        max=1,
        description="Alza per superare fasce più fitte. 1 disattiva la barriera di densità",
    )
    angle: FloatProperty(
        name="Piega minima (°)",
        default=25,
        min=1,
        max=180,
        description="Blocca il passaggio sulle pieghe marcate. 180 disattiva il limite",
    )
    gap: IntProperty(
        name="Chiudi interruzioni",
        default=3,
        min=0,
        max=8,
        description="Espansione delle barriere in file di facce. Zero per fermarsi prima della fascia densa",
    )
    weld: BoolProperty(
        name="Collega bordi coincidenti",
        default=True,
        description="Per GLB divisi alle UV. La copia unisce i vertici in posizioni identiche",
    )
    materials: BoolProperty(name="Separa materiali", default=True)
    seams: BoolProperty(
        name="Rispetta cuciture UV",
        default=True,
        description="Blocca la selezione e la saldatura sui tagli manuali segnati con Mark Seam",
    )
    hole_percent: FloatProperty(
        name="Area foro max (%)",
        default=10,
        min=0.01,
        max=100,
        precision=2,
        description="Area di ogni zona mancante rispetto alla selezione adiacente",
    )
    auto_fill: BoolProperty(
        name="Recupera facce interne",
        default=True,
        description="Prima della retopologia include nella copia le facce mancanti entro Area foro max",
    )
    piece: StringProperty(name="Nome parte", default="Zona")


def array(items, key, dtype=np.int32, width=1):
    values = np.empty(len(items) * width, dtype)
    items.foreach_get(key, values)
    return values if width == 1 else values.reshape(-1, width)


def geometry(obj, cfg):
    if obj.mode == "EDIT":
        obj.update_from_editmode()
    mesh = obj.data
    if not mesh.polygons:
        raise ValueError("Scegli una mesh con facce")
    xyz = array(mesh.vertices, "co", np.float32, 3)
    loops = array(mesh.loops, "vertex_index")
    lengths = array(mesh.polygons, "loop_total")
    hidden = array(mesh.polygons, "hide", np.bool_)
    blocked = np.repeat(hidden, lengths)
    if cfg.seams:
        blocked |= array(mesh.edges, "use_seam", np.bool_)[array(mesh.loops, "edge_index")]
    world = xyz.astype(np.float64) @ np.asarray(obj.matrix_world.to_3x3()).T
    graph = Graph(world, loops, lengths, array(mesh.polygons, "material_index"), blocked, cfg.weld)
    return graph, xyz, loops, lengths, hidden


def select(obj, mask):
    if obj.mode != "EDIT":
        for other in bpy.context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.mesh.select_all(action="DESELECT")
    bm = bmesh.from_edit_mesh(obj.data)
    bm.faces.index_update()
    for f in bm.faces:
        if mask[f.index] and not f.hide:
            f.select_set(True)
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)


def copy_edge_marks(src, mesh, use):
    """Follow selected corners across the new edge numbering, including many-to-one joins."""
    source = array(src.loops, "edge_index")[use]
    target = array(mesh.loops, "edge_index")
    for name in ("use_seam", "use_edge_sharp"):
        marks = array(src.edges, name, np.bool_)[source]
        if marks.any():
            dest = np.zeros(len(mesh.edges), np.bool_)
            dest[target[marks]] = True
            mesh.edges.foreach_set(name, dest)
    guide = src.attributes.get("qf_flow")
    if guide and guide.domain == "EDGE" and guide.data_type == "INT":
        values = array(guide.data, "value")[source]
        if values.any():
            dest = np.zeros(len(mesh.edges), np.int32)
            np.maximum.at(dest, target, values)
            layer = mesh.attributes.new(name="qf_flow", type="INT", domain="EDGE")
            layer.data.foreach_set("value", dest)


def extract(ctx, obj, mask, cfg):
    """Preserve corner UV coordinates independently from geometric vertex welding."""
    src = obj.data
    if len(mask) != len(src.polygons) or not mask.any():
        raise ValueError("Seleziona le facce da estrarre")
    lengths = array(src.polygons, "loop_total")
    use = np.repeat(mask, lengths)
    indices = array(src.loops, "vertex_index")[use]
    coords = array(src.vertices, "co", np.float32, 3)
    verts, inverse = np.unique(indices, return_inverse=True)
    coords = coords[verts]
    if cfg.weld:
        # Keep the original identities at marked seams. One shared vertex
        # stays shared, two physically split panels stay apart.
        keys = coords
        if cfg.seams:
            seam = array(src.edges, "use_seam", np.bool_)
            if seam.any():
                locked = np.zeros(len(src.vertices), bool)
                locked[array(src.edges, "vertices", width=2)[seam]] = True
                keys = np.column_stack((coords, np.where(locked[verts], verts + 1, 0)))
        _, keep, group = np.unique(keys, axis=0, return_index=True, return_inverse=True)
        coords = coords[keep]
        inverse = group.ravel()[inverse.ravel()]
    mesh = bpy.data.meshes.new(cfg.piece.strip() or "Zona")
    piece = None
    try:
        mesh.vertices.add(len(coords))
        mesh.vertices.foreach_set("co", coords.ravel())
        mesh.loops.add(len(indices))
        mesh.loops.foreach_set("vertex_index", inverse.ravel().astype(np.int32))
        mesh.polygons.add(int(mask.sum()))
        size = lengths[mask]
        mesh.polygons.foreach_set("loop_start", np.cumsum(size, dtype=np.int32) - size)
        for slot in obj.material_slots:
            mesh.materials.append(slot.material)
        for prop, dt in (("material_index", np.int32), ("use_smooth", np.bool_)):
            mesh.polygons.foreach_set(prop, array(src.polygons, prop, dt)[mask])
        mesh.update(calc_edges=True)
        copy_edge_marks(src, mesh, use)
        for layer in src.uv_layers:
            dest = mesh.uv_layers.new(name=layer.name, do_init=False)
            dest.uv.foreach_set("vector", array(layer.uv, "vector", np.float32, 2)[use].ravel())
            dest.active_render = layer.active_render
        if src.uv_layers.active:
            mesh.uv_layers.active_index = src.uv_layers.active_index
        if mesh.validate():
            raise ValueError(
                "Facce non valide nella copia. Disattiva Collega bordi coincidenti o correggi la selezione"
            )
        piece = bpy.data.objects.new(mesh.name, mesh)
        ctx.collection.objects.link(piece)
        piece.matrix_world = obj.matrix_world.copy()
        piece["qz_source"] = obj
        piece.hide_render = True
        for other in ctx.selected_objects:
            other.select_set(False)
        obj.hide_set(True)
        piece.select_set(True)
        ctx.view_layer.objects.active = piece
        return piece
    except Exception:
        if piece:
            bpy.data.objects.remove(piece, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        raise


class OBJECT_OT_qz_pick(bpy.types.Operator):
    bl_idname = "object.qz_pick"
    bl_label = "Seleziona con clic"
    bl_options = {"UNDO", "BLOCKING"}
    heat: BoolProperty(default=False, options={"SKIP_SAVE"})
    handle = None

    @classmethod
    def poll(cls, ctx):
        return bool(
            ctx.object
            and ctx.object.type == "MESH"
            and ctx.mode in {"OBJECT", "EDIT_MESH"}
            and (ctx.mode != "EDIT_MESH" or len(ctx.objects_in_mode) == 1)
        )

    def invoke(self, ctx, event):
        if not ctx.area or ctx.area.type != "VIEW_3D":
            return {"CANCELLED"}
        try:
            self.obj = ctx.object
            self.area = ctx.area
            self.region = next(r for r in ctx.area.regions if r.type == "WINDOW")
            cfg = ctx.scene.quadrazone
            self.graph, self.xyz, loops, lengths, self.hidden = geometry(self.obj, cfg)
            self.threshold = cfg.threshold
            self.labels, self.core = self.graph.partition(
                self.threshold, cfg.angle, cfg.gap, cfg.materials
            )
            mesh = self.obj.data
            self.tris = array(mesh.loop_triangles, "vertices", width=3)
            self.parent = array(mesh.loop_triangles, "polygon_index")
            visible = ~self.hidden[self.parent]
            self.tris = self.tris[visible]
            self.parent = self.parent[visible]
            if not len(self.tris):
                raise ValueError("Nessuna faccia visibile")
            self.bvh = BVHTree.FromPolygons(
                self.xyz.tolist(), self.tris.tolist(), all_triangles=True
            )
            self.mask = (
                array(mesh.polygons, "select", np.bool_) & ~self.hidden
                if self.obj.mode == "EDIT"
                else np.zeros(len(lengths), bool)
            )
            self.angle, self.gap = cfg.angle, cfg.gap
            self.accumulate = cfg.accumulate
            self.actions = []
            self.batch = None
            self.update(ctx)
            self.handle = bpy.types.SpaceView3D.draw_handler_add(
                self.draw_mask, (), "WINDOW", "POST_VIEW"
            )
            ctx.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.cancel(ctx)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

    def commit_mask(self, mask):
        # Store *faces*, not seeds. Repartitioning must never replay old clicks.
        mask = mask & ~self.hidden
        if not np.array_equal(mask, self.mask):
            self.actions.append(np.packbits(self.mask))
            self.mask = mask

    def undo_mask(self):
        if self.actions:
            self.mask = np.unpackbits(self.actions.pop(), count=len(self.mask)).view(bool)

    def click(self, seed, remove, add):
        zone = (self.labels == self.labels[seed]) & self.core
        if remove:
            self.commit_mask(self.mask & ~zone)
        elif add or self.accumulate:
            self.commit_mask(self.mask | zone)
        else:
            self.commit_mask(zone)

    def update(self, ctx):
        import gpu
        from gpu_extras.batch import batch_for_shader

        count = int(self.mask.sum())
        self.batch = None
        if self.heat or count:
            self.shader = gpu.shader.from_builtin("SMOOTH_COLOR")
            keep = np.ones(len(self.parent), bool) if self.heat else self.mask[self.parent]
            ids = self.parent[keep]
            values = self.graph.heat[ids]
            colors = np.column_stack(
                (values, 0.55 * (1 - values), 0.96 * (1 - values), np.full(len(ids), 0.78))
            ).astype(np.float32)
            colors[self.mask[ids]] = (1, 0.38, 0.03, 0.87)
            self.batch = batch_for_shader(
                self.shader,
                "TRIS",
                {"pos": self.xyz[self.tris[keep].ravel()], "color": np.repeat(colors, 3, axis=0)},
            )
        self.status(ctx, count)

    def status(self, ctx, count=None):
        if count is None:
            count = int(self.mask.sum())
        mode = "aggiunge" if self.accumulate else "sostituisce"
        ctx.workspace.status_text_set(
            f"{count:,} facce · Clic {mode} · Ctrl toglie · +/− soglia {self.threshold:.2f} · "
            f"[ ] piega {self.angle:g}° · ↑↓ chiusura {self.gap} · H buchi · D mappa · Invio conferma · Esc"
        )
        self.area.tag_redraw()

    def draw_mask(self):
        import gpu

        if bpy.context.area != self.area or not self.batch:
            return
        prev = gpu.state.depth_test_get(), gpu.state.blend_get(), gpu.state.depth_mask_get()
        try:
            gpu.state.depth_test_set("LESS_EQUAL")
            gpu.state.depth_mask_set(False)
            gpu.state.blend_set("ALPHA")
            with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
                # Offset the overlay toward the camera by a fraction of clip depth.
                projection = gpu.matrix.get_projection_matrix()
                projection[2] = projection[2] - projection[3] * 0.000001
                gpu.matrix.load_projection_matrix(projection)
                gpu.matrix.multiply_matrix(self.obj.matrix_world)
                self.batch.draw(self.shader)
        finally:
            gpu.state.depth_test_set(prev[0])
            gpu.state.blend_set(prev[1])
            gpu.state.depth_mask_set(prev[2])

    def modal(self, ctx, event):
        if (
            event.type
            in {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE", "TRACKPADPAN", "TRACKPADZOOM"}
            or event.alt
        ):
            return {"PASS_THROUGH"}
        if event.value != "PRESS":
            return {"RUNNING_MODAL"}
        try:
            if event.type in {"ESC", "RIGHTMOUSE"}:
                self.cancel(ctx)
                return {"CANCELLED"}
            if event.type in {"RET", "NUMPAD_ENTER"}:
                self.cancel(ctx)
                if ctx.object != self.obj or len(self.obj.data.polygons) != len(self.mask):
                    raise ValueError("Oggetto cambiato. Ripeti la selezione")
                select(self.obj, self.mask)
                cfg = ctx.scene.quadrazone
                cfg.threshold, cfg.angle, cfg.gap = self.threshold, self.angle, self.gap
                return {"FINISHED"}
            if event.type == "D":
                self.heat = not self.heat
            elif event.type == "H":
                if self.mask.any():
                    cfg = ctx.scene.quadrazone
                    holes = self.graph.enclosed(self.mask, cfg.hole_percent, cfg.materials, self.angle)[0]
                    self.commit_mask(self.mask | holes)
            elif event.type == "BACK_SPACE":
                self.undo_mask()
            elif event.type in {"PLUS", "EQUAL", "NUMPAD_PLUS", "MINUS", "NUMPAD_MINUS",
                                "LEFT_BRACKET", "RIGHT_BRACKET", "UP_ARROW", "DOWN_ARROW"}:
                key = event.type
                if key in {"LEFT_BRACKET", "RIGHT_BRACKET"}:
                    self.angle = min(180, max(1, self.angle + (5 if key == "RIGHT_BRACKET" else -5)))
                elif key in {"UP_ARROW", "DOWN_ARROW"}:
                    self.gap = min(8, max(0, self.gap + (1 if key == "UP_ARROW" else -1)))
                else:
                    self.threshold = round(min(1, max(0, self.threshold + (-0.03 if "MINUS" in key else 0.03))), 2)
                self.labels, self.core = self.graph.partition(
                    self.threshold, self.angle, self.gap, ctx.scene.quadrazone.materials
                )
                # Only thresholds for the next pick changed. Reuse the GPU overlay.
                self.status(ctx)
                return {"RUNNING_MODAL"}
            elif event.type == "LEFTMOUSE":
                r = self.region
                xy = (event.mouse_x - r.x, event.mouse_y - r.y)
                if not (0 <= xy[0] < r.width and 0 <= xy[1] < r.height):
                    return {"RUNNING_MODAL"}
                rv = self.area.spaces.active.region_3d
                inv = self.obj.matrix_world.inverted()
                origin = inv @ view3d_utils.region_2d_to_origin_3d(
                    r, rv, xy, clamp=2 * self.obj.dimensions.length + rv.view_distance
                )
                direction = inv.to_3x3() @ view3d_utils.region_2d_to_vector_3d(r, rv, xy)
                hit = self.bvh.ray_cast(origin, direction.normalized())[2]
                if hit is None:
                    return {"RUNNING_MODAL"}
                seed = self.parent[hit]
                if not self.core[seed]:
                    self.report(
                        {"WARNING"},
                        "Clic sul bordo denso. Aumenta la soglia o scegli una zona liscia",
                    )
                    return {"RUNNING_MODAL"}
                self.click(seed, event.ctrl, event.shift)
            else:
                return {"RUNNING_MODAL"}
            self.update(ctx)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.cancel(ctx)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

    def cancel(self, ctx):
        if self.handle:
            bpy.types.SpaceView3D.draw_handler_remove(self.handle, "WINDOW")
            self.handle = None
        ctx.workspace.status_text_set(None)
        if ctx.area:
            ctx.area.tag_redraw()


class MESH_OT_qz_fill(bpy.types.Operator):
    bl_idname = "mesh.qz_fill"
    bl_label = "Seleziona buchi interni"
    bl_description = "Aggiunge le isole di facce circondate dalla selezione senza creare geometria"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, ctx):
        return ctx.mode == "EDIT_MESH" and len(ctx.objects_in_mode) == 1

    def execute(self, ctx):
        obj = ctx.object
        cfg = ctx.scene.quadrazone
        if not obj.data.total_face_sel:
            self.report({"WARNING"}, "Seleziona prima le facce attorno al buco")
            return {"CANCELLED"}
        try:
            graph, _, _, _, hidden = geometry(obj, cfg)
            mask = array(obj.data.polygons, "select", np.bool_) & ~hidden
            added, count = graph.enclosed(mask, cfg.hole_percent, cfg.materials, cfg.angle)
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if not count:
            self.report({"INFO"}, "Nessun buco entro il limite. Verifica area e bordi protetti")
            return {"CANCELLED"}
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.index_update()
        for f in bm.faces:
            if added[f.index] and not f.hide:
                f.select_set(True)
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        self.report({"INFO"}, f"Buchi selezionati · {count}   Facce aggiunte · {int(added.sum())}")
        return {"FINISHED"}


class OBJECT_OT_qz_extract(bpy.types.Operator):
    bl_idname = "object.qz_extract"
    bl_label = "Estrai copia"
    bl_options = {"UNDO"}
    remesh: BoolProperty(default=False, options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, ctx):
        return ctx.mode == "EDIT_MESH" and len(ctx.objects_in_mode) == 1

    def execute(self, ctx):
        src = ctx.object
        if self.remesh and not hasattr(getattr(ctx.scene, "quadrafit", None), "source_density"):
            self.report({"ERROR"}, "Attiva QuadraFit 0.8 o successivo")
            return {"CANCELLED"}
        if not src.data.total_face_sel:
            self.report({"ERROR"}, "Seleziona le facce da estrarre")
            return {"CANCELLED"}
        bpy.ops.object.mode_set(mode="OBJECT")
        try:
            mask = array(src.data.polygons, "select", np.bool_) & ~array(
                src.data.polygons, "hide", np.bool_
            )
            cfg = ctx.scene.quadrazone
            recovered = 0
            if (
                self.remesh
                and cfg.auto_fill
                and getattr(ctx.scene.quadrafit, "cap_mode", "OFF") != "OFF"
            ):
                graph = geometry(src, cfg)[0]
                added, recovered = graph.enclosed(mask, cfg.hole_percent, cfg.materials, cfg.angle)
                mask |= added
                del graph
            piece = extract(ctx, src, mask, cfg)
            if recovered:
                piece["qz_recovered"] = recovered
                piece["qz_added"] = int(added.sum())
                self.report(
                    {"INFO"}, f"Recuperati {recovered} buchi · {int(added.sum())} facce originali"
                )
        except Exception as exc:
            bpy.ops.object.mode_set(mode="EDIT")
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if self.remesh:
            try:
                result = bpy.ops.object.quadrafit("EXEC_DEFAULT", zone=True)
                if "CANCELLED" in result:
                    self.report({"WARNING"}, "Copia estratta. Verifica contorno e budget")
            except RuntimeError as exc:
                self.report({"WARNING"}, "Copia estratta · " + str(exc))
        return {"FINISHED"}


class OBJECT_OT_qz_back(bpy.types.Operator):
    bl_idname = "object.qz_back"
    bl_label = "Torna al modello"
    bl_options = {"UNDO"}

    def execute(self, ctx):
        obj = ctx.object
        part = obj if obj.get("qz_source") else obj.get("qf_source")
        source = part.get("qz_source") if part else None
        if not source or source.name not in ctx.view_layer.objects:
            return {"CANCELLED"}
        for item in ctx.selected_objects:
            item.select_set(False)
        obj.hide_set(True)
        part.hide_set(True)
        source.hide_set(False)
        source.select_set(True)
        ctx.view_layer.objects.active = source
        return {"FINISHED"}


class VIEW3D_PT_qz(bpy.types.Panel):
    bl_label = "QuadraZone"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "QuadraZone"

    def draw(self, ctx):
        lay = self.layout
        obj = ctx.object
        if not OBJECT_OT_qz_pick.poll(ctx):
            lay.label(text="Seleziona una sola mesh")
            return
        cfg = ctx.scene.quadrazone
        lay.prop(cfg, "accumulate")
        lay.prop(cfg, "threshold", slider=True)
        lay.prop(cfg, "angle")
        lay.prop(cfg, "gap")
        lay.prop(cfg, "weld")
        lay.prop(cfg, "materials")
        lay.prop(cfg, "seams")
        if obj.modifiers or obj.data.shape_keys:
            lay.label(text="Selezione sulla mesh di base", icon="INFO")
        resume = cfg.accumulate and obj.mode == "EDIT" and obj.data.total_face_sel
        lay.operator(
            "object.qz_pick", text="Continua selezione" if resume else "Seleziona con clic", icon="RESTRICT_SELECT_OFF"
        ).heat = False
        lay.operator("object.qz_pick", text="Mappa densità", icon="COLOR").heat = True
        lay.label(text="Clic aggiunge · Ctrl toglie" if cfg.accumulate else "Maiusc aggiunge · Ctrl toglie")
        lay.label(text="± soglia · [ ] piega · ↑↓ chiusura")
        lay.label(text="D mappa · H buchi · Invio conferma")
        lay.prop(cfg, "hole_percent")
        if obj.mode == "EDIT":
            lay.label(text=f"{obj.data.total_face_sel:,} facce selezionate")
            lay.operator("mesh.qz_fill", icon="FACESEL")
            lay.prop(cfg, "piece")
            lay.operator("object.qz_extract", text="Estrai copia").remesh = False
            fit = getattr(ctx.scene, "quadrafit", None)
            if hasattr(fit, "source_density"):
                if hasattr(fit, "cap_mode"):
                    lay.prop(fit, "cap_mode")
                    if fit.cap_mode != "OFF":
                        lay.prop(cfg, "auto_fill")
                        lay.prop(fit, "cap_size")
                lay.prop(fit, "target")
                lay.prop(fit, "source_density", slider=True)
                lay.operator(
                    "object.qz_extract", text="Estrai e retopologizza", icon="MOD_REMESH"
                ).remesh = True
                lay.label(text="Flusso organico · bordi aperti")
            else:
                lay.label(text="Retopologia con QuadraFit 0.8")
        elif obj.get("qz_source") or (obj.get("qf_source") and obj["qf_source"].get("qz_source")):
            lay.operator("object.qz_back", icon="LOOP_BACK")


classes = (
    QZSettings,
    OBJECT_OT_qz_pick,
    MESH_OT_qz_fill,
    OBJECT_OT_qz_extract,
    OBJECT_OT_qz_back,
    VIEW3D_PT_qz,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.quadrazone = PointerProperty(type=QZSettings)


def unregister():
    del bpy.types.Scene.quadrazone
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
