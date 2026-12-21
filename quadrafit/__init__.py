# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import subprocess
import tempfile
import traceback

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty
from mathutils import Matrix, Vector
from . import geometry


class QFSettings(bpy.types.PropertyGroup):
    target: IntProperty(name="Quad desiderati", default=4000, min=10, max=200000)
    attempts: IntProperty(name="Tentativi", default=3, min=1, max=8,
                          description="Confronta più seed e corregge il numero richiesto a ogni passaggio")
    steps: IntProperty(name="Rilassamento", default=2, min=0, max=10,
                       description="Iterazioni di rilassamento tangenziale e riproiezione sulla superficie")
    seed: IntProperty(name="Seed iniziale", default=0, min=0, max=100000)
    mirror: EnumProperty(name="Simmetria", default="NONE",
                         items=[("NONE", "No", "Nessuna simmetria")] +
                         [(a, a.upper(), "Piano locale attraverso l'origine") for a in "xyz"])
    strict: BoolProperty(name="Controllo topologico", default=True,
                         description="Scarta i risultati con variazioni di componenti, caratteristica di Eulero o contorni")
    sharp: BoolProperty(name="Preserva spigoli vivi", default=False)
    boundary: BoolProperty(name="Preserva contorni aperti", default=True)
    materials: BoolProperty(name="Trasferisci materiali", default=True)
    hide: BoolProperty(name="Nascondi originale nella vista", default=True)
    wire: BoolProperty(name="Mostra reticolo", default=True)


class Job:
    def __init__(self, context):
        self.temp = tempfile.TemporaryDirectory(prefix="quadrafit-")
        self.folder = Path(self.temp.name)
        self.process = None
        self.source = context.object
        self.matrix = self.source.matrix_world.copy()
        settings = context.scene.quadrafit
        self.cfg = {key: getattr(settings, key) for key in QFSettings.__annotations__}
        self.cfg["scale"] = [col.xyz.length for col in self.matrix.col[:3]]
        evaluated = self.source.evaluated_get(context.evaluated_depsgraph_get())
        self.materials = [slot.material.original if slot.material else None
                          for slot in evaluated.material_slots]
        mesh = bpy.data.meshes.new_from_object(evaluated)
        try:
            if not mesh.polygons:
                raise ValueError("Seleziona un oggetto con facce")
            geometry.save(self.folder / "in.npz", mesh)
        finally:
            bpy.data.meshes.remove(mesh)
        (self.folder / "config.json").write_text(json.dumps(self.cfg))

    def start(self):
        with (self.folder / "log").open("w") as log:
            self.process = subprocess.Popen(
                [bpy.app.binary_path, "-b", "--factory-startup", "--disable-autoexec",
                 "--python-exit-code", "1", "--python", str(Path(__file__).with_name("engine.py")),
                 "--", str(self.folder)], stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        self.temp.cleanup()

    def finish(self, context):
        path = self.folder / "result.json"
        if self.process.returncode or not path.exists():
            print((self.folder / "log").read_text(errors="replace")[-2000:])
            raise RuntimeError("Processo interrotto. Verifica la mesh e la console di Blender")
        report = json.loads(path.read_text())
        if "error" in report:
            print((self.folder / "log").read_text(errors="replace")[-2000:])
            raise ValueError(report["error"])
        slots = self.materials if self.cfg["materials"] else []
        mesh = geometry.load(self.folder / "out.npz", slots)
        obj = None
        try:
            mesh.transform(Matrix.Diagonal(Vector(report["inverse"])).to_4x4())
            mesh.polygons.foreach_set("use_smooth", np.full(len(mesh.polygons), not self.cfg["sharp"]))
            mesh.update()
            mesh.name = self.source.name + "_Quad"
            obj = bpy.data.objects.new(mesh.name, mesh)
            context.collection.objects.link(obj)
            obj.matrix_world = self.matrix
            obj.show_wire = self.cfg["wire"]
            obj.show_all_edges = True
            obj["quadrafit_stats"] = json.dumps(report)
            for other in context.selected_objects:
                other.select_set(False)
            obj.select_set(True)
            context.view_layer.objects.active = obj
            if self.cfg["hide"]:
                self.source.hide_set(True)
        except Exception:
            if obj:
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            raise
        return report["best"]


class OBJECT_OT_quadrafit(bpy.types.Operator):
    bl_idname = "object.quadrafit"
    bl_label = "Genera retopologia"
    bl_description = "Confronta le varianti e crea una nuova mesh. Esc per annullare"
    bl_options = {'UNDO', 'BLOCKING'}
    timer = None
    job = None

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.object is not None and context.object.type == "MESH"

    def execute(self, context):
        try:
            self.job = Job(context)
            self.job.start()
            if bpy.app.background:
                self.job.process.wait()
                return self.complete(context)
            self.timer = context.window_manager.event_timer_add(0.25, window=context.window)
            context.window_manager.modal_handler_add(self)
            context.window.cursor_modal_set('WAIT')
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.cancel(context)
            traceback.print_exc()
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

    def modal(self, context, event):
        if event.type == 'ESC':
            self.cancel(context)
            return {'CANCELLED'}
        if event.type == 'TIMER':
            if self.job.process.poll() is not None:
                return self.complete(context)
            path = self.job.folder / "progress"
            progress = path.read_text() if path.exists() else "Analisi mesh"
            context.workspace.status_text_set(f"QuadraFit   ·   {progress}   ·   Esc per annullare")
        return {'RUNNING_MODAL'}

    def complete(self, context):
        try:
            stats = self.job.finish(context)
            if stats["changed"]:
                self.report({'WARNING'}, "Topologia modificata. Controlla fori e componenti")
            self.report({'INFO'}, f"{stats['faces']} quad · RMS {stats['rms']:.3%}")
            return {'FINISHED'}
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        finally:
            self.cancel(context)

    def cancel(self, context):
        if self.timer:
            context.window_manager.event_timer_remove(self.timer)
            context.workspace.status_text_set(None)
            context.window.cursor_modal_restore()
            self.timer = None
        if self.job:
            self.job.close()
            self.job = None


class VIEW3D_PT_quadrafit(bpy.types.Panel):
    bl_label = "QuadraFit"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "QuadraFit"

    def draw(self, context):
        layout = self.layout
        cfg = context.scene.quadrafit
        obj = context.object
        if not obj or obj.type != 'MESH' or context.mode != 'OBJECT':
            layout.label(text="Seleziona una mesh in Object Mode")
            return
        layout.label(text=f"{len(obj.data.polygons):,} facce di base", icon='MESH_DATA')
        for key in ("target", "attempts", "mirror", "sharp", "boundary", "strict"):
            layout.prop(cfg, key)
        header, body = layout.panel("quadrafit_settings", default_closed=True)
        header.label(text="Rifinitura e output")
        if body:
            for key in ("steps", "seed", "materials", "hide", "wire"):
                body.prop(cfg, key)
        row = layout.row()
        row.scale_y = 1.6
        row.operator("object.quadrafit", icon='MOD_REMESH')
        if obj.get("quadrafit_stats"):
            try:
                stats = json.loads(obj["quadrafit_stats"])["best"]
                box = layout.box()
                box.label(text="Risultato alla creazione")
                if stats.get("changed"):
                    box.alert = True
                    box.label(text="Topologia modificata", icon='ERROR')
                    for key, name in enumerate(("Componenti", "Eulero", "Contorni")):
                        box.label(text=f"{name}   {stats['original'][key]} → {stats['output'][key]}")
                box.label(text=f"{stats['faces']:,} quad   ·   {stats['poles']} poli interni")
                box.label(text=f"RMS {stats['rms']:.3%} della diagonale")
                box.label(text=f"Picco campionato {stats['peak']:.3%}")
            except (TypeError, ValueError, KeyError):
                pass


classes = (QFSettings, OBJECT_OT_quadrafit, VIEW3D_PT_quadrafit)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.quadrafit = PointerProperty(type=QFSettings)


def unregister():
    del bpy.types.Scene.quadrafit
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
