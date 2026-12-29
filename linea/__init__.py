# SPDX-License-Identifier: GPL-3.0-or-later
"""Linea — one operation, one independent mesh."""

from pathlib import Path
import subprocess
import tempfile
import bpy
import numpy as np


class LINEA_Settings(bpy.types.PropertyGroup):
    target: bpy.props.IntProperty(
        name="Quad",
        description="Budget indicativo",
        min=200,
        max=100000,
        default=30000,
        step=100,
    )
    axis: bpy.props.EnumProperty(
        name="Simmetria",
        items=[("FREE", "Libera", "Conserva le differenze fra i lati")]
        + [
            (a, a, f"Rispecchia il lato +{a} locale al centro degli ingombri")
            for a in "XYZ"
        ],
        default="FREE",
    )


def snapshot(context, obj, folder):
    cfg = context.scene.linea
    scale = np.array([v.xyz.length for v in list(obj.matrix_world.col)[:3]])
    if scale.min() <= 0:
        raise ValueError("Scala nulla")
    source = obj.evaluated_get(context.evaluated_depsgraph_get())
    mesh = source.to_mesh()
    try:
        mesh.calc_loop_triangles()
        if not mesh.loop_triangles:
            raise ValueError("Seleziona una mesh con facce")
        p = np.empty(len(mesh.vertices) * 3, np.float32)
        t = np.empty(len(mesh.loop_triangles) * 3, np.int32)
        mesh.vertices.foreach_get("co", p)
        mesh.loop_triangles.foreach_get("vertices", t)
        ids, inv = np.unique(t, return_inverse=True)
        np.savez(
            folder / "input.npz",
            v=p.reshape(-1, 3)[ids],
            t=inv.reshape(-1, 3),
            target=cfg.target,
            axis="XYZ".find(cfg.axis),
            scale=scale,
        )
    finally:
        source.to_mesh_clear()


def display(context, source, folder):
    with np.load(folder / "result.npz") as result:
        p, q, proxy = result["v"], result["f"], bool(result["proxy"])
        loops, count, layout = (
            result["loops"],
            int(result["count"]),
            str(result["layout"]),
        )
    if source.name not in context.view_layer.objects or context.mode != "OBJECT":
        raise ValueError("Oggetto o modalità cambiati durante il calcolo")
    mesh = bpy.data.meshes.new(source.name + " · Linea")
    try:
        mesh.from_pydata(p.tolist(), [], q.tolist())
        if mesh.validate():
            raise ValueError("Mesh non valida")
        mesh.polygons.foreach_set("use_smooth", np.ones(len(q), dtype=bool))
        mesh.update()
        if count:
            keys = {tuple(sorted(e)) for e in loops}
            marks = mesh.attributes.new("linea_loops", "BOOLEAN", "EDGE")
            values = np.array(
                [tuple(sorted(e.vertices)) in keys for e in mesh.edges], bool
            )
            if values.sum() != len(keys):
                raise ValueError("Anelli incompleti")
            marks.data.foreach_set("value", values)
        out = bpy.data.objects.new(mesh.name, mesh)
        context.scene.collection.objects.link(out)
        out.matrix_world = source.matrix_world.copy()
        out.show_wire = out.show_all_edges = True
        out.color = (0.38, 0.68, 0.73, 1)
        out.hide_render = True
        out["linea_layout"] = layout
        out["linea_count"] = count
        out["linea_quads"] = len(q)
        out["linea_proxy"] = proxy
        for other in context.selected_objects:
            other.select_set(False)
        source.hide_set(True)
        out.select_set(True)
        context.view_layer.objects.active = out
    except Exception:
        bpy.data.meshes.remove(mesh, do_unlink=True)
        raise
    return len(q)


class LINEA_OT_retopology(bpy.types.Operator):
    bl_idname = "object.linea_retopology"
    bl_label = "Retopology"
    bl_description = "Crea una nuova mesh a quad. L’originale resta nella scena"
    bl_options = {"REGISTER", "UNDO"}
    _process = None
    _timer = None
    _temp = None
    _running = False
    _label = ""

    @classmethod
    def poll(cls, ctx):
        return (
            not cls._running
            and ctx.mode == "OBJECT"
            and ctx.object
            and ctx.object.type == "MESH"
        )

    def execute(self, ctx):
        try:
            self._source = ctx.object
            self._temp = tempfile.TemporaryDirectory(prefix="linea-")
            folder = Path(self._temp.name)
            snapshot(ctx, self._source, folder)
            args = [
                bpy.app.binary_path,
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "-t",
                "2",
                "--python-exit-code",
                "1",
                "-P",
                str(Path(__file__).with_name("worker.py")),
                "--",
                str(folder),
            ]
            self._process = subprocess.Popen(args, stdin=subprocess.DEVNULL)
            type(self)._running = True
            if bpy.app.background:
                self._process.wait()
                return self.finish_job(ctx)
            self._timer = ctx.window_manager.event_timer_add(0.3, window=ctx.window)
            ctx.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.cancel(ctx)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

    def finish_job(self, ctx):
        try:
            folder = Path(self._temp.name)
            if self._process.returncode != 0 or not (folder / "result.npz").exists():
                error = folder / "error"
                raise ValueError(
                    error.read_text(encoding="utf-8")
                    if error.exists()
                    else "Calcolo interrotto. Prova un altro budget"
                )
            count = display(ctx, self._source, folder)
            self.report({"INFO"}, f"Linea · {count} quad")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        finally:
            self.cancel(ctx)

    def modal(self, ctx, event):
        if event.type == "ESC":
            self.cancel(ctx)
            return {"CANCELLED"}
        if event.type == "TIMER":
            if self._process.poll() is not None:
                return self.finish_job(ctx)
            try:
                type(self)._label = (Path(self._temp.name) / "status").read_text(
                    encoding="utf-8"
                )
            except (OSError, UnicodeError):
                pass
            ctx.workspace.status_text_set(
                "Linea · " + type(self)._label + "  |  Esc · Annulla"
            )
            if ctx.area:
                ctx.area.tag_redraw()
        return {"PASS_THROUGH"}

    def cancel(self, ctx):
        if self._process and self._process.poll() is None:
            self._process.kill()
            self._process.wait()
        if self._temp:
            self._temp.cleanup()
            self._temp = None
        if self._timer:
            ctx.window_manager.event_timer_remove(self._timer)
            self._timer = None
            ctx.workspace.status_text_set(None)
        type(self)._running = False
        type(self)._label = ""
        if ctx.area:
            ctx.area.tag_redraw()


class LINEA_OT_select(bpy.types.Operator):
    bl_idname = "object.linea_select_loops"
    bl_label = "Seleziona anelli"
    bl_description = (
        "Entra in modifica sugli spigoli degli anelli verificati alla creazione"
    )
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, ctx):
        return (
            ctx.mode == "OBJECT"
            and ctx.object
            and ctx.object.type == "MESH"
            and "linea_loops" in ctx.object.data.attributes
        )

    def execute(self, ctx):
        obj = ctx.object
        mesh = obj.data
        marks = mesh.attributes["linea_loops"]
        if marks.domain != "EDGE" or marks.data_type != "BOOLEAN":
            return {"CANCELLED"}
        for o in ctx.selected_objects:
            if o != obj:
                o.select_set(False)
        obj.select_set(True)
        mesh.polygons.foreach_set("select", np.zeros(len(mesh.polygons), bool))
        mesh.vertices.foreach_set("select", np.zeros(len(mesh.vertices), bool))
        values = np.empty(len(mesh.edges), bool)
        marks.data.foreach_get("value", values)
        mesh.edges.foreach_set("select", values)
        ctx.tool_settings.mesh_select_mode = (False, True, False)
        bpy.ops.object.mode_set(mode="EDIT")
        return {"FINISHED"}


class LINEA_PT_panel(bpy.types.Panel):
    bl_label = "Linea"
    bl_category = "Linea"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, ctx):
        ui = self.layout
        cfg = ctx.scene.linea
        box = ui.column()
        box.enabled = not LINEA_OT_retopology._running
        box.prop(cfg, "target")
        box.row(align=True).prop(cfg, "axis", expand=True)
        box.label(
            text="Mantieni le asimmetrie"
            if cfg.axis == "FREE"
            else f"+{cfg.axis} locale → specchio al centro"
        )
        row = box.row()
        row.scale_y = 1.6
        row.operator("object.linea_retopology", icon="MOD_REMESH")
        if LINEA_OT_retopology._running:
            ui.label(text=LINEA_OT_retopology._label or "Preparazione…", icon="TIME")
            ui.label(text="Esc per annullare")
        elif ctx.object and ctx.object.type == "MESH" and "linea_quads" in ctx.object:
            ui.prop(
                ctx.object,
                "show_wire",
                text=f"Reticolo · {len(ctx.object.data.polygons)} quad",
                icon="SHADING_WIRE",
                toggle=True,
            )
            if ctx.object.get("linea_count"):
                ui.operator(
                    "object.linea_select_loops",
                    text=f"Seleziona {ctx.object['linea_count']} anelli",
                    icon="EDGESEL",
                )
            ui.label(text="Anteprima esclusa dal render")


classes = (LINEA_Settings, LINEA_OT_retopology, LINEA_OT_select, LINEA_PT_panel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.linea = bpy.props.PointerProperty(type=LINEA_Settings)


def unregister():
    del bpy.types.Scene.linea
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
