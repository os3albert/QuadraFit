# SPDX-License-Identifier: GPL-3.0-or-later
"""Interactive body-part selection and isolated image-to-3D inference."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from . import parts, refit
from . import triposr_worker as worker


class QFAISettings(bpy.types.PropertyGroup):
    part: EnumProperty(name="Parte", items=parts.ITEMS, default="HEAD")
    image: StringProperty(name="Reference", subtype="FILE_PATH", options={"SKIP_SAVE"})
    direction: EnumProperty(
        name="Vista della reference",
        items=[
            ("FRONT", "Frontale", "Fronte locale −Y"),
            ("BACK", "Posteriore", "+Y"),
            ("LEFT", "Dal lato sinistro", "+X"),
            ("RIGHT", "Dal lato destro", "−X"),
        ],
    )
    resolution: EnumProperty(
        name="Risoluzione 3D",
        items=[(str(n), str(n) + "³", "Celle del volume") for n in (64, 96, 128, 160)],
        default="96",
    )
    strength: FloatProperty(name="Intensità", default=0.55, min=0.01, max=1)
    falloff: IntProperty(name="File di raccordo", default=4, min=1, max=20)


def ready():
    marker = worker.HOME / "version"
    return (
        worker.python_path(worker.HOME).is_file()
        and marker.is_file()
        and marker.read_text().strip() == worker.REVISION
        and all((worker.HOME / name).is_file() for name in worker.HASHES)
    )


def system_python():
    for version in ("3.12", "3.13", "3.11", "3"):
        exe = "python" + version
        choices = [
            Path(directory) / exe
            for directory in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")
        ]
        if shutil.which(exe):
            choices.append(Path(shutil.which(exe)))
        if os.name == "nt":
            choices.append(
                Path.home()
                / "AppData"
                / "Local"
                / "Programs"
                / "Python"
                / ("Python" + version.replace(".", ""))
                / "python.exe"
            )
        for path in choices:
            if path.is_file() and path.is_absolute():
                return path
    raise ValueError("Installa Python 3.12 da python.org e riavvia Blender")


class OBJECT_OT_qf_reconstruct(bpy.types.Operator):
    bl_idname = "object.qf_reconstruct"
    bl_label = "TripoSR · Ricostruzione locale"
    bl_options = {"UNDO", "BLOCKING"}
    setup: BoolProperty(default=False, options={"SKIP_SAVE"})
    process = None
    timer = None
    temp = None
    from_piece = False

    def invoke(self, context, event):
        if self.setup:
            return context.window_manager.invoke_props_dialog(self, width=440)
        return self.execute(context)

    def draw(self, context):
        self.layout.label(text="Scarica TripoSR INT8 da Hugging Face (436 MB)")
        self.layout.label(text="e installa le librerie da PyPI in ~/.quadrafit.")
        self.layout.label(text="Serve Python 3.11–3.13 e circa 1,5 GB liberi.")
        self.layout.label(text="Immagini e modelli restano sul computer.")

    def execute(self, ctx):
        try:
            self.temp = tempfile.TemporaryDirectory(prefix="quadrafit-ai-")
            folder = Path(self.temp.name)
            args = ["-I", str(Path(__file__).with_name("triposr_worker.py")), "--job", str(folder)]
            if self.setup:
                if not bpy.app.online_access:
                    raise ValueError(
                        "Consenti l'accesso a Internet nelle preferenze per l'installazione"
                    )
                exe = system_python()
                args.append("--setup")
            else:
                if not ready():
                    raise ValueError("Installa prima TripoSR locale")
                exe = worker.python_path(worker.HOME)
                cfg = ctx.scene.qf_ai
                path = Path(bpy.path.abspath(cfg.image)).expanduser()
                if not path.is_file() or path.suffix.lower() not in {
                    ".jpg",
                    ".jpeg",
                    ".png",
                    ".webp",
                }:
                    raise ValueError("Scegli una reference PNG, JPG o WebP")
                obj = ctx.object
                if not obj or obj.type != "MESH" or ctx.mode not in {"OBJECT", "EDIT_MESH"}:
                    raise ValueError("Seleziona una mesh o le sue facce")
                if obj.mode == "EDIT":
                    self.selected = parts.choose(obj, "CUSTOM")
                    self.title = "Selezione"
                    bpy.ops.object.mode_set(mode="OBJECT")
                elif not obj.get("qf_segment_source"):
                    self.selected = parts.choose(obj, cfg.part)
                    self.title = parts.NAMES.get(cfg.part, "Selezione")
                else:
                    self.selected = None
                    self.title = obj.name
                if obj.get("qf_segment_source"):
                    obj, self.selected = parts.split_selection(obj, self.selected)
                    self.from_piece = True
                self.source = obj
                self.identity = parts.signature(obj.data)
                self.direction = cfg.direction
                request = {"image": str(path.resolve()), "resolution": int(cfg.resolution)}
                (folder / "request.json").write_text(json.dumps(request), encoding="utf-8")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            with (folder / "log").open("w") as log:
                self.process = subprocess.Popen(
                    [str(exe), *args],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    cwd=folder,
                    creationflags=flags,
                )
            if bpy.app.background:
                self.process.wait()
                return self.finish(ctx)
            self.timer = ctx.window_manager.event_timer_add(0.3, window=ctx.window)
            ctx.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.cancel(ctx)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

    def finish(self, ctx):
        folder = Path(self.temp.name)
        try:
            if self.process.returncode:
                log = (folder / "log").read_text(errors="replace")[-2000:]
                print(log)
                error = folder / "error"
                raise ValueError(
                    error.read_text(encoding="utf-8")[:275]
                    if error.exists()
                    else "Processo AI interrotto. Verifica Python, memoria e console"
                )
            if self.setup:
                self.report({"INFO"}, "TripoSR installato in locale")
            else:
                if (
                    self.source.mode != "OBJECT"
                    or parts.signature(self.source.data) != self.identity
                ):
                    raise ValueError("Sorgente modificata durante il calcolo")
                new = refit.preview(
                    ctx, folder, self.source, self.selected, self.title, self.direction
                )
                if self.from_piece:
                    parts.hide_pieces(ctx, self.source)
                    self.source.hide_set(False)
                self.report(
                    {"INFO"},
                    f"{len(new.data.polygons)} triangoli · Allinea la parte prima di adattare",
                )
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
            if self.process.poll() is not None:
                return self.finish(ctx)
            path = Path(self.temp.name) / "progress"
            progress = (
                path.read_text(encoding="utf-8", errors="replace")
                if path.exists()
                else "Avvio motore"
            )
            ctx.workspace.status_text_set("QuadraFit AI · " + progress + " · Esc interrompe")
        return {"RUNNING_MODAL"}

    def cancel(self, ctx):
        if self.timer:
            ctx.window_manager.event_timer_remove(self.timer)
            ctx.workspace.status_text_set(None)
            self.timer = None
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        if self.temp:
            self.temp.cleanup()
            self.temp = None


class OBJECT_OT_qf_ai_review(bpy.types.Operator):
    bl_idname = "object.qf_ai_review"
    bl_label = "Gestisci revisione AI"
    bl_options = {"UNDO"}
    action: EnumProperty(
        items=[
            ("FIT", "Adatta su copia", ""),
            ("RETURN", "Torna alla sorgente", ""),
            ("RENDER", "Usa revisione nel render", ""),
        ]
    )

    def execute(self, ctx):
        obj = ctx.object
        try:
            cfg = ctx.scene.qf_ai
            if self.action == "FIT":
                out = refit.adapt(ctx, obj, cfg.strength, cfg.falloff)
                poses = json.loads(out.get("qf_pose_report", "[]"))
                if any(p["hits"] or p["concave"] or p["extreme"] for p in poses):
                    self.report({"WARNING"}, "Controlla le pose segnalate e riduci l'intensità")
                    return {"FINISHED"}
                self.report({"INFO"}, "Copia con shape key AI. Controlla raccordo, UV e pose")
            else:
                origin = (
                    obj.get("qf_ai_target")
                    or obj.get("qf_ai_original")
                    or obj.get("qf_segment_source")
                )
                if not origin or origin.name not in ctx.view_layer.objects:
                    raise ValueError("Sorgente non disponibile")
                if self.action == "RENDER":
                    if not obj.get("qf_ai_original"):
                        raise ValueError("Prima adatta la parte su una copia")
                    current = origin
                    seen = set()
                    while current and current not in seen:
                        seen.add(current)
                        if not current.hide_render:
                            obj["qf_render_previous"] = current
                            current.hide_render = True
                            break
                        current = current.get("qf_source")
                    obj.hide_render = False
                else:
                    if obj.get("qf_segment_source"):
                        parts.hide_pieces(ctx, origin)
                    obj.hide_set(True)
                    if obj.get("qf_ai_original") and not obj.hide_render:
                        (obj.get("qf_render_previous") or origin).hide_render = False
                        obj.hide_render = True
                    refit.activate(ctx, origin)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


def draw(layout, ctx):
    obj = ctx.object
    cfg = ctx.scene.qf_ai
    header, body = layout.panel("qf_body_ai", default_closed=False)
    header.label(text="Parti e ricostruzione AI", icon="MOD_MASK")
    if not body:
        return
    if obj.get("qf_ai_target") and obj.mode == "OBJECT":
        body.label(text="Anteprima separata · G, R, S")
        body.prop(cfg, "strength", slider=True)
        body.prop(cfg, "falloff")
        body.operator("object.qf_ai_review", text="Adatta su copia").action = "FIT"
        body.operator("object.qf_ai_review", text="Torna alla sorgente").action = "RETURN"
        return
    if obj.get("qf_ai_original") and obj.mode == "OBJECT":
        keys = obj.data.shape_keys
        key = keys.key_blocks.get(obj["qf_ai_key"]) if keys else None
        if key:
            body.prop(key, "value", text="Prima / dopo", slider=True)
        body.operator("object.qf_ai_review", text="Usa revisione nel render").action = "RENDER"
        body.operator("object.qf_ai_review", text="Torna alla sorgente").action = "RETURN"
    if obj.mode == "OBJECT" and not obj.get("qf_segment_source"):
        body.operator(
            "object.qf_parts", text="Individua parti", icon="ARMATURE_DATA"
        ).action = "DETECT"
        if parts.ATTRIBUTE in obj.data.attributes:
            body.label(text=obj.get("qf_segments", "Parti"))
            body.prop(cfg, "part")
            row = body.row(align=True)
            row.operator("object.qf_parts", text="Seleziona").action = "SELECT"
            row.operator("object.qf_parts", text="Dividi copie").action = "SPLIT"
        else:
            body.label(text="Oppure seleziona facce in Edit Mode")
    elif obj.mode == "EDIT":
        body.label(text="Usa le facce selezionate")
        if parts.ATTRIBUTE in obj.data.attributes:
            body.prop(cfg, "part")
            body.operator("object.qf_parts", text="Assegna alla parte").action = "ASSIGN"
    else:
        body.label(text="Pezzo intero · " + obj.name)
        body.label(text="Adattamento sul personaggio completo")
        body.operator("object.qf_ai_review", text="Torna alla sorgente").action = "RETURN"
    if not ready():
        body.operator(
            "object.qf_reconstruct", text="Installa TripoSR locale", icon="IMPORT"
        ).setup = True
    else:
        body.label(text="PNG trasparente della sola parte")
        body.prop(cfg, "image")
        body.prop(cfg, "direction")
        body.prop(cfg, "resolution")
        body.operator(
            "object.qf_reconstruct", text="Ricostruisci da immagine", icon="IMAGE_DATA"
        ).setup = False


classes = (QFAISettings, OBJECT_OT_qf_reconstruct, OBJECT_OT_qf_ai_review)
