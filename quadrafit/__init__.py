# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import subprocess
import tempfile
import traceback

import bpy
import numpy as np
from bpy.props import BoolProperty, FloatProperty, EnumProperty, IntProperty, PointerProperty
from mathutils import Matrix, Vector
from . import drawing, fields, geometry, operators, rig, ai, parts, inspector, expressions


class QFSettings(bpy.types.PropertyGroup):
    batch: BoolProperty(name="Tutte le mesh selezionate", default=False,
                        description="Elabora in sequenza le parti selezionate con lo stesso target per ogni oggetto")
    method: EnumProperty(name="Motore", items=[
        ("AUTO", "Automatico", "Valuta i motori compatibili con la forma e le impostazioni"),
        ("BIPED", "Bipede FK", "Costruisce un corpo unico in posa A con scheletro e pesi"),
        ("LOFT", "Sezioni", "Anelli e due calotte a quad per un volume chiuso non ramificato"),
        ("CAGE", "Gabbia", "Riduce e suddivide i poligoni su forme ramificate o con bordi aperti"),
        ("QUAD", "QuadriFlow", "Confronta solo varianti di QuadriFlow"),
        ("FLOW", "Flusso organico", "Accoppia triangoli e adatta griglie di quad su più livelli")])
    face_loops: BoolProperty(name="Anelli occhi e bocca",default=False,
        description="Personaggio intero, Z in alto e volto verso −Y. Inserisce anelli sulla griglia simmetrica X se le verifiche passano")
    lip_curve: FloatProperty(name="Curva del sorriso",default=.06,min=-.1,max=.12,
        description="Sposta gli angoli della bocca in proporzione alla semilarghezza della testa")
    thumb: BoolProperty(name="Pollici separati", default=True)
    chin: FloatProperty(name="Mento", description="Altezza normalizzata tra −1 e 1, zero per la stima",
                        min=0, max=.8, default=0)
    eye_spacing: FloatProperty(name="Semidistanza occhi", min=.08, max=.11, default=.095)
    eye_height: FloatProperty(name="Altezza occhi", min=.714, max=.755, default=.734)
    lip_height: FloatProperty(name="Altezza bocca", min=.539, max=.58, default=.565)
    rebuild: EnumProperty(name="Ricostruzione", items=[
        ("AUTO", "Automatica", "Usa un volume di lavoro per importazioni molto frammentate con bordi coincidenti"),
        ("OFF", "Disattivata", "Conserva i componenti originali senza ricostruire il volume"),
        ("VOLUME", "Volume", "Per sculture solide. Può chiudere fori e fondere parti vicine")])
    resolution: IntProperty(name="Risoluzione volume", default=0, min=0, max=512,
                            description="Voxels sul lato maggiore, zero per la stima automatica")
    stroke_mode: EnumProperty(name="Tratti", items=[
        ("STRIP", "Fascia", "Traccia linee aperte in sequenza"),
        ("LOOP", "Anelli", "Disegna contorni chiusi, per esempio intorno a un occhio"),
        ("SECTION", "Sezioni", "Taglia idealmente tutto il volume con segmenti trasversali")])
    segments: IntProperty(name="Quad per fila", min=4, max=256, default=24)
    rows: IntProperty(name="File tra tratti", min=0, max=128, default=0,
                      description="Zero stima il numero in base alla distanza tra i tratti")
    smoothing: IntProperty(name="Rilassa file libere", min=0, max=20, default=3)
    paint: BoolProperty(name="Usa zone dipinte", default=True)
    guides: BoolProperty(name="Usa spigoli guida", default=True)
    source_density: FloatProperty(name="Densità originale", default=.55, min=0, max=1,
        description="Avvicina i quad nelle zone fitte della sorgente durante il rilassamento")
    smooth_preview: EnumProperty(name="Smooth geometrico", default="AUTO", items=[
        ("AUTO", "Automatico", "Un livello Catmull-Clark reversibile fino a 1500 quad senza spigoli vivi"),
        ("ON", "Sempre", "Un livello Catmull-Clark sul risultato"),
        ("OFF", "Disattivato", "Mantieni la sola mesh di base")])
    plane: EnumProperty(name="Piano", default="ORIGIN", items=[
        ("ORIGIN","Origine locale","Usa lo zero dell'asse locale"),
        ("CENTER","Centro mesh","Usa il centro dei limiti locali della mesh")])
    curvature: FloatProperty(name="Curvatura", min=0, max=1, default=.55,
                             description="Aumenta la densità dove le normali cambiano direzione")
    gain: FloatProperty(name="Intensità densità", min=0, max=5, default=2)
    pull: FloatProperty(name="Attrazione guide", min=0, max=1, default=0.8)
    weights: BoolProperty(name="Trasferisci gruppi e pesi", default=False)
    uv: BoolProperty(name="Trasferisci UV attiva", default=False)
    target: IntProperty(name="Quad desiderati", default=4000, min=10, max=200000)
    attempts: IntProperty(name="Tentativi", default=2, min=1, max=8,
                          description="Confronta più seed e corregge il numero richiesto a ogni passaggio")
    steps: IntProperty(name="Rilassamento", default=6, min=0, max=20,
                       description="Iterazioni di rilassamento tangenziale e riproiezione sulla superficie")
    seed: IntProperty(name="Seed iniziale", default=0, min=0, max=100000)
    repair: BoolProperty(name="Ripara mesh sulla copia", default=True,
                         description="Separa spigoli con più di due facce e vertici condivisi tra superfici scollegate")
    patch_seams: BoolProperty(name="Ferma flussi alle cuciture", default=True,
        description="Tratta gli spigoli Mark Seam come confini delle patch e dei flussi nella vista")
    patch_width: IntProperty(name="Passo flussi", default=6,min=2,max=32, description="Distanza indicativa in quad tra flussi paralleli. Valori grandi mostrano meno percorsi")
    safe_open: BoolProperty(name="Recupero parti aperte", default=True,
        description="Se il calcolo fallisce, riprova sulla parte intera senza simmetria e con controllo topologico")
    cap_mode: EnumProperty(name="Chiudi piccoli fori", default="ZONE", items=[
        ("ZONE", "Solo QuadraZone", "Ripara sulla copia i piccoli fori delle parti estratte con QuadraZone"),
        ("ON", "Anche altre mesh", "Cerca piccoli fori pure su mesh senza collegamento a QuadraZone"),
        ("OFF", "Disattivato", "Conserva anche i fori piccoli")])
    cap_size: FloatProperty(name="Dimensione max (%)", default=5, min=.1, max=25, precision=1,
        description="Diagonale massima del foro in percentuale della diagonale della mesh")
    bias_axis: EnumProperty(name="Asse locale", items=[(a, a.upper(), "") for a in "xyz"])
    bias: FloatProperty(name="Densità laterale", min=-1, max=1, default=0,
                        description="Valori negativi favoriscono il lato negativo, positivi quello positivo rispetto all'origine")
    mirror: EnumProperty(name="Simmetria", default="NONE",
                         items=[("NONE", "Asimmetrica", "Segui entrambi i lati in modo indipendente, senza specchiare forma, maschere o guide")] +
                         [(a, a.upper(), "Piano locale attraverso l'origine") for a in "xyz"])
    strict: BoolProperty(name="Controllo topologico", default=True,
                         description="Scarta i risultati con variazioni di componenti, caratteristica di Eulero o contorni")
    sharp: BoolProperty(name="Preserva spigoli vivi", default=False)
    boundary: BoolProperty(name="Preserva contorni aperti", default=True)
    materials: BoolProperty(name="Trasferisci materiali", default=True)
    hide: BoolProperty(name="Nascondi originale nella vista", default=True)
    wire: BoolProperty(name="Mostra reticolo", default=True)


class Job:
    def __init__(self, context, source=None, zone=False):
        self.temp = tempfile.TemporaryDirectory(prefix="quadrafit-")
        self.folder = Path(self.temp.name)
        self.process = None
        self.source = source if source is not None else context.object
        self.matrix = self.source.matrix_world.copy()
        settings = context.scene.quadrafit
        self.cfg = {key: getattr(settings, key) for key in QFSettings.__annotations__}
        self.cfg["zone"] = zone
        self.cfg["zone_input"] = zone or bool(self.source.get("qz_source"))
        self.offset = Vector()
        if zone:
            self.cfg.update(method="FLOW", mirror="NONE", boundary=True, rebuild="OFF",
                            repair=True, sharp=False, uv=True, weights=False, materials=True,
                            steps=max(4, self.cfg["steps"]), bias=0., hide=True)
        if self.cfg["method"] == "BIPED":
            self.cfg.update(source_density=0., mirror="NONE",weights=False, curvature=0., paint=False, guides=False, bias=0.,
                            sharp=False, rebuild="OFF")
        self.cfg["scale"] = [col.xyz.length for col in self.matrix.col[:3]]
        depsgraph = context.evaluated_depsgraph_get()
        evaluated = self.source.evaluated_get(depsgraph)
        if self.cfg["method"] == "BIPED":
            scale = self.cfg["scale"]
            if self.matrix.determinant() <= 0 or max(scale) > 1.001*min(scale):
                self.temp.cleanup()
                raise ValueError("Per il rig applica la scala prima del calcolo · Ctrl+A → Scale")
        self.materials = [slot.material.original if slot.material else None
                          for slot in evaluated.material_slots]
        mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
        try:
            if not mesh.polygons:
                raise ValueError("Seleziona un oggetto con facce")
            border = np.bincount(parts.array(mesh.loops, "edge_index"), minlength=len(mesh.edges))
            self.cfg["open_input"] = bool(np.any(border == 1))
            if self.cfg["mirror"] != "NONE":
                axis = "xyz".index(self.cfg["mirror"])
                coords = parts.points(mesh)[parts.array(mesh.loops, "vertex_index"), axis]
                lo, hi = float(coords.min()), float(coords.max())
                if self.cfg["plane"] == "CENTER":
                    self.offset[axis] = (lo + hi) / 2
                    mesh.transform(Matrix.Translation(-self.offset))
                if not lo < self.offset[axis] < hi:
                    if self.cfg["safe_open"] and self.cfg["open_input"] and self.cfg["method"] in {"AUTO","QUAD","FLOW","CAGE"}:
                        self.cfg["plane_miss"] = True
                    else:
                        raise ValueError("Il piano non attraversa la mesh. Usa Centro mesh o Asimmetrica")
            geometry.save(self.folder / "in.npz", mesh)
            fields.snapshot(mesh, self.source, self.cfg, self.folder)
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
            mesh.transform(Matrix.Translation(self.offset) @ Matrix.Diagonal(Vector(report["inverse"])).to_4x4())
            mesh.polygons.foreach_set("use_smooth", np.full(len(mesh.polygons), not self.cfg["sharp"]))
            mesh.update()
            if report["best"].get("facial"):
                groups = np.load(self.folder / "bands.npy",allow_pickle=False)
                layer = mesh.attributes.new("qf_face_rings","INT","FACE")
                layer.data.foreach_set("value",groups)
            mesh.name = self.source.name + "_Quad"
            obj = bpy.data.objects.new(mesh.name, mesh)
            context.collection.objects.link(obj)
            fields.restore(obj, self.folder, self.cfg)
            obj.matrix_world = self.matrix
            smooth = self.cfg["smooth_preview"]
            if not report.get("bones") and (smooth == "ON" or (
                    smooth == "AUTO" and not self.cfg["sharp"] and len(mesh.polygons) <= 1500)):
                mod = obj.modifiers.new("QuadraFit · Smooth", "SUBSURF")
                mod.levels = mod.render_levels = 1
                mod.show_only_control_edges = True
                mod.boundary_smooth = "PRESERVE_CORNERS"
                report["subdivision"] = 1
            obj.show_wire = self.cfg["wire"]
            obj.show_all_edges = True
            obj["qf_source"] = self.source
            obj.hide_render = True
            obj["quadrafit_stats"] = json.dumps(report)
            for other in context.selected_objects:
                other.select_set(False)
            obj.select_set(True)
            context.view_layer.objects.active = obj
            if report.get("bones"):
                rig.bind(context, obj, self.folder, report)
            if self.cfg["hide"]:
                self.source.hide_set(True)
        except Exception:
            if obj:
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            raise
        return report["best"], report["repair"], report.get("proxy")


class OBJECT_OT_quadrafit(bpy.types.Operator):
    bl_idname = "object.quadrafit"
    bl_label = "Retopologia completa"
    bl_description = "Confronta le varianti e crea una nuova mesh. Esc per annullare"
    bl_options = {'UNDO', 'BLOCKING'}
    zone: BoolProperty(default=False, options={'HIDDEN','SKIP_SAVE'})
    timer = None
    job = None

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.object is not None and context.object.type == "MESH"

    def execute(self, context):
        self.sources = [context.object]
        if context.scene.quadrafit.batch and not self.zone:
            self.sources.extend(o for o in context.selected_objects if o != context.object and o.type == 'MESH')
        self.outputs = []
        self.errors = []
        self.index = 0
        self.faces = 0
        if not bpy.app.background:
            self.timer = context.window_manager.event_timer_add(0.25, window=context.window)
            context.window_manager.modal_handler_add(self)
            context.window.cursor_modal_set('WAIT')
        return self.advance(context)

    def advance(self, context):
        while self.index < len(self.sources):
            source = self.sources[self.index]
            try:
                if not self.job:
                    self.job = Job(context, source, self.zone)
                    self.job.start()
                    if not bpy.app.background:
                        return {'RUNNING_MODAL'}
                    self.job.process.wait()
                stats, changes, proxy = self.job.finish(context)
                self.outputs.append(context.view_layer.objects.active)
                if stats.get("retry"):
                    self.report({'WARNING'}, "Recupero parte aperta · Asimmetrica · " + stats["method"])
                self.faces += stats["faces"]
                if proxy:
                    self.report({'WARNING'}, f"{source.name} · Volume ricostruito · "
                                f"Componenti {proxy['input'][0]} → {proxy['output'][0]}. Controlla i dettagli sottili")
                filled = changes.get("caps", 0) + changes.get("patches", 0)
                if filled:
                    self.report({'INFO'}, f"{source.name} · Fori chiusi sulla copia · {filled}")
                if any(v for k, v in changes.items() if k not in {"caps", "patches"}):
                    self.report({'WARNING'}, f"{source.name} · Copia riparata · "
                                f"Spigoli separati {changes['split_edges']} · "
                                f"Vertici aggiunti {changes['new_vertices']} · "
                                f"Facce rimosse {changes['removed_faces']} · "
                                f"Punti rimossi {changes['loose']}")
                if stats.get("intersections") or stats.get("folds"):
                    self.report({'WARNING'}, f"{source.name} · Controlla incroci e quad concavi nel risultato")
                if stats.get("rings"):
                    tests = json.loads(context.object["qf_pose_report"])
                    failed = sum(bool(t["hits"] or t["concave"] or t["extreme"]) for t in tests)
                    self.report({'WARNING'} if failed else {'INFO'}, f"Bipede FK · {failed} pose da verificare su {len(tests)}")
                if stats.get("facial_skip"):
                    self.report({'WARNING'}, "Griglia conservata · " + stats["facial_skip"])
                if stats.get("before_mirror"):
                    self.report({'WARNING'}, "Fori diversi sui due lati · Riprodotta la metà positiva")
                if stats["changed"]:
                    label = "Bipede a guscio unico" if stats.get("rings") else "Controlla fori e componenti"
                    self.report({'WARNING'}, f"{source.name} · {label}")
                if len(self.sources) == 1:
                    self.report({'INFO'}, f"{stats['method']} · {stats['faces']} quad · RMS {stats['rms']:.3%}")
            except Exception as exc:
                self.errors.append(f"{source.name} · {exc}")
                traceback.print_exc()
            if self.job:
                self.job.close()
                self.job = None
            self.index += 1
        return self.finish_batch(context)

    def modal(self, context, event):
        if event.type == 'ESC':
            return self.finish_batch(context)
        if event.type == 'TIMER':
            if self.job.process.poll() is not None:
                return self.advance(context)
            path = self.job.folder / "progress"
            progress = path.read_text() if path.exists() else "Analisi mesh"
            context.workspace.status_text_set(
                f"QuadraFit {self.index+1}/{len(self.sources)}   ·   {progress}   ·   Esc interrompe")
        return {'RUNNING_MODAL'}

    def finish_batch(self, context):
        self.cancel(context)
        if self.errors:
            self.report({'WARNING'} if self.outputs else {'ERROR'}, " | ".join(self.errors[:3]))
        if not self.outputs:
            return {'CANCELLED'}
        for obj in self.outputs:
            obj.select_set(True)
        if len(self.sources) > 1:
            self.report({'INFO'}, f"{len(self.outputs)}/{len(self.sources)} mesh · {self.faces} quad totali")
        return {'FINISHED'}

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
        header, body = layout.panel("quadrafit_help", default_closed=True)
        header.label(text="Guida rapida", icon='HELP')
        if body:
            for line in ("1. Seleziona una mesh.", "2. Scegli un profilo e il target.",
                         "3. Premi Retopologia completa.", "Esc interrompe il calcolo.",
                         "Per i GLB divisi in parti", "usa Ricostruzione automatica.",
                         "Per superfici aperte intenzionali", "disattiva la ricostruzione.",
                         "Per le patch disegna 2+ tratti.", "Invio crea, Backspace corregge.",
                         "Il render mantiene la sorgente.", "Alterna mesh per cambiarla."):
                body.label(text=line)
            body.operator("wm.url_open", text="Guida completa online", icon='URL').url = (
                "https://github.com/os3albert/QuadraFit/blob/main/GUIDA.md")
        if obj and obj.type=="MESH" and obj.get("qf_view_src"):
            layout.operator("object.qf_patches",text="Esci da patch e flussi",icon="LOOP_BACK")
            if obj.get("qf_layer"):
                row = layout.row(align=True)
                for key,label in (("FLOW","Flussi"),("BOTH","Insieme"),("PATCH","Patch")):
                    row.operator("object.qf_layer",text=label,depress=obj["qf_layer"]==key).layer=key
                layout.prop(obj,"show_wire",text="Griglia dei quad",toggle=True)
                if obj["qf_layer"]!="PATCH":
                    layout.label(text=f"Ambra · {obj['qf_cycles']-obj.get('qf_face_paths',0)} anelli chiusi")
                    layout.label(text=f"Azzurro · {obj['qf_open']} percorsi aperti")
                    if obj["qf_rim"]:
                        layout.label(text=f"Rosa · {obj.get('qf_face_paths',0)} anelli viso")
            layout.label(text=f"Patch {obj['qf_groups']} · Non quad {obj['qf_nonquad']}")
            if obj.get("qf_closed") is not None:
                for color, count, closed in zip(("Rosso", "Azzurro"), obj["qf_strips"], obj["qf_closed"]):
                    state = "chiuso" if closed else "aperto"
                    layout.label(text=f"{color} · {state} · {count + 1} quad")
                layout.label(text="Quad bianco incluso")
            elif obj.get("qf_strips"):
                layout.label(text="Rosso e azzurro · flussi del quad")
            elif obj.get("qf_nonquad"):
                layout.label(text="Grigio · facce non quad")
            return
        if obj and obj.type == 'CURVE' and obj.get("qf_strokes"):
            if context.mode == 'EDIT_CURVE':
                layout.operator("object.mode_set", text="Conferma tratti").mode = 'OBJECT'
            else:
                for key in ("segments", "rows", "smoothing"):
                    layout.prop(cfg, key)
                layout.operator("object.qf_rebuild")
            return
        if obj and obj.type == 'MESH' and context.mode in {'EDIT_MESH', 'PAINT_WEIGHT'}:
            if context.mode == 'EDIT_MESH':
                layout.prop(cfg, "patch_seams")
                layout.operator("object.qf_patches",text="Flussi del quad attivo",icon="MESH_GRID")
                if hasattr(getattr(context.scene, "quadrazone", None), "hole_percent"):
                    box = layout.box()
                    box.prop(context.scene.quadrazone, "hole_percent")
                    box.operator("mesh.qz_fill", icon="FACESEL")
                ai.draw(layout, context)
                layout.label(text="Seleziona spigoli per guidare il flusso")
                layout.operator("mesh.qf_guide", text="Segna guida").clear = False
                layout.operator("mesh.qf_guide", text="Rimuovi guida").clear = True
            else:
                layout.label(text="Rosso = maggiore influenza")
            layout.operator("object.mode_set", text="Torna a Object Mode").mode = 'OBJECT'
            return
        if obj and obj.type == 'ARMATURE' and context.mode == 'POSE':
            layout.label(text="Ruota le ossa sull'asse X locale")
            layout.label(text="Gomito 65° · Ginocchio 55°")
            layout.label(text="Spalla 40° · Alt+R azzera")
            layout.operator("object.mode_set", text="Torna a Object Mode").mode = "OBJECT"
            return
        if not obj or obj.type != 'MESH' or context.mode != 'OBJECT':
            layout.label(text="Seleziona una mesh in Object Mode")
            return
        layout.label(text=f"{len(obj.data.polygons):,} facce di base", icon='MESH_DATA')
        if obj.get("qf_source"):
            box = layout.box()
            box.operator("object.qf_compare")
            box.operator("object.qf_render")
            if obj.get("qf_guides"):
                box.label(text=f"Scarto centri max {obj['qf_peak']:.3%}")
                box.operator("object.qf_edit_strokes")
                box.operator("object.qf_inspect")
        box = layout.box()
        box.label(text="QuadraFit · Flusso adattivo")
        row = box.row(align=True)
        row.operator("object.qf_preset", text="Ottimale").mode = "OPTIMAL"
        row.operator("object.qf_preset", text="Character").mode = "CHARACTER"
        row = box.row(align=True)
        row.operator("object.qf_preset", text="Solidi").mode = "SOLID"
        row.operator("object.qf_preset", text="Abiti").mode = "PANEL"
        row.operator("object.qf_preset", text="Foglie").mode = "LEAF"
        layout.prop(cfg, "target")
        if cfg.method != "BIPED":
            layout.prop(cfg, "mirror")
            if cfg.mirror != "NONE":
                layout.prop(cfg, "plane")
                layout.label(text=f"Metà +{cfg.mirror.upper()} riflessa sul lato negativo", icon='INFO')
            if cfg.mirror == "x":
                layout.prop(cfg,"face_loops")
                if cfg.face_loops:
                    header, body = layout.panel("qf_facial",default_closed=True)
                    header.label(text="Viso · Z su, fronte −Y")
                    if body:
                        for key in ("eye_spacing","eye_height","lip_height","lip_curve"):
                            body.prop(cfg,key)
            if not cfg.steps and (cfg.source_density or cfg.curvature):
                layout.label(text="Rilassamento a zero", icon='INFO')
        if cfg.method == 'BIPED':
            box = layout.box()
            box.label(text="Posa A · Z su · fronte −Y", icon='INFO')
            box.label(text="Guscio unico · mani a manopola")
            box.label(text="Rig FK e nuovi pesi corporei")
            box.label(text="Unisce vestiti e corpo", icon='ERROR')
            box.label(text="Per animare nel render")
            box.label(text="usa Alterna mesh nel render")
            box.label(text="Budget a livelli · circa 9–57 mila")
            box.prop(cfg, "thumb")
            header, body = layout.panel("qf_landmarks", default_closed=True)
            header.label(text="Riferimenti del volto")
            if body:
                for key in ("chin","eye_spacing","eye_height","lip_height"):
                    body.prop(cfg, key)
        if cfg.batch or len(context.selected_objects) > 1:
            layout.prop(cfg, "batch")
        action = layout.row()
        action.scale_y = 1.6
        action.operator("object.quadrafit", icon='MOD_REMESH')
        row = layout.row(align=True)
        row.operator("object.qf_patches",text="Patch e flussi",icon="MESH_GRID")
        row.prop(cfg,"patch_width",text="Passo")
        if "qf_face_rings" in obj.data.attributes:
            keys = obj.data.shape_keys
            if not keys:
                layout.operator("object.qf_expressions",icon="SHAPEKEY_DATA")
            elif all(name in keys.key_blocks for name in expressions.NAMES):
                header, body = layout.panel("qf_expressions", default_closed=True)
                header.label(text="Pose del viso")
                if body:
                    for name in expressions.NAMES:
                        body.prop(keys.key_blocks[name], "value", text=name[3:], slider=True)
        if obj.get("qf_rig"):
            box = layout.box()
            box.operator("object.qf_pose_check", icon='POSE_HLT')
            box.operator("object.qf_pose", icon='ARMATURE_DATA')
            box.operator("object.qf_rings", icon='EDGESEL')
            box.label(text="Lunghezze rispetto al riposo")
            box.label(text="Soglie di prova · 50% – 150%")
            if obj.get("qf_pose_report"):
                for row in json.loads(obj["qf_pose_report"]):
                    issue = row["hits"] or row["concave"] or row["extreme"]
                    box.label(text=f"{row['name']} · {row['minimum']:.0%}–{row['maximum']:.0%}",
                              icon='ERROR' if issue else 'CHECKMARK')
                    if issue:
                        box.label(text=f"{row['hits']} incroci · {row['concave']} concavi")
                        box.label(text=f"{row['extreme']} spigoli oltre soglia")
        header, body = layout.panel("quadrafit_draw", default_closed=True)
        header.label(text="Retopologia a mano libera")
        if body:
            body.prop(cfg, "stroke_mode")
            for key in ("segments", "rows", "smoothing"):
                body.prop(cfg, key)
            body.operator("view3d.qf_draw", icon='GREASEPENCIL')
            body.label(text="2+ tratti · Invio crea · Esc annulla")
        if cfg.method != "BIPED":
            header, body = layout.panel("quadrafit_flow", default_closed=True)
            header.label(text="Densità e flusso")
            if body:
                body.prop(cfg, "source_density", slider=True)
                body.prop(cfg, "patch_seams")
                if cfg.mirror == "NONE":
                    body.prop(cfg, "bias_axis", expand=True)
                    body.prop(cfg, "bias", slider=True)
                    if cfg.bias:
                        side = "+" if cfg.bias > 0 else "−"
                        body.label(text=f"Più dettaglio sul lato {side}{cfg.bias_axis.upper()} locale")
                body.prop(cfg, "curvature", slider=True)
                body.prop(cfg, "paint")
                row = body.row(align=True)
                for name, group in (("Densità", fields.DENSITY), ("Flessione", fields.PROTECT)):
                    row.operator("object.qf_paint", text=name, icon='BRUSH_DATA').kind = group
                body.prop(cfg, "gain")
                body.prop(cfg, "guides")
                body.operator("object.mode_set", text="Modifica guide", icon='EDITMODE_HLT').mode = 'EDIT'
                body.prop(cfg, "pull", slider=True)
                if not cfg.steps:
                    body.label(text="Rilassamento disattivato", icon='INFO')
            header, body = layout.panel("qf_repair", default_closed=True)
            header.label(text="Superficie e contorni")
            if body:
                for key in ("sharp", "boundary", "strict", "repair"):
                    body.prop(cfg, key)
                if cfg.mirror == "NONE":
                    body.prop(cfg, "safe_open")
                if cfg.repair:
                    body.prop(cfg, "cap_mode")
                    if cfg.cap_mode == "ON" or (cfg.cap_mode == "ZONE" and obj.get("qz_source")):
                        body.prop(cfg, "cap_size")
                body.prop(cfg, "rebuild")
                if cfg.rebuild != "OFF":
                    if cfg.rebuild == "VOLUME":
                        body.label(text="Può unire parti e chiudere fori", icon='ERROR')
                    body.prop(cfg, "resolution")
                body.operator("object.qf_defects", icon="VIEWZOOM")
        header, body = layout.panel("quadrafit_settings", default_closed=True)
        header.label(text="Rifinitura e output")
        if body:
            for key in ("smooth_preview", "steps", "attempts", "seed", "materials", "uv", "weights", "hide", "wire"):
                if cfg.method != "BIPED" or key in ("materials","uv","hide","wire"):
                    body.prop(cfg, key)
        header, body = layout.panel("qf_fk", default_closed=True)
        header.label(text="Rig automatico")
        if body:
            body.operator("object.qf_preset", text="Bipede FK", icon='ARMATURE_DATA').mode = "BIPED"
            body.label(text="Ottimale per tornare alla mesh")
        ai.draw(layout, context)
        if obj.get("quadrafit_stats"):
            try:
                report = json.loads(obj["quadrafit_stats"])
                stats = report["best"]
                box = layout.box()
                if stats.get("facial"):
                    loops = stats["facial"]
                    box.label(text=f"Anelli per occhio {loops['eye']} · Bocca {loops['mouth']}")
                if stats.get("facial_skip"):
                    box.label(text="Anelli viso non applicati",icon="INFO")
                    box.label(text=stats["facial_skip"])
                if "flow_angle" in stats:
                    box.label(text=f"Deviazione file · {stats['flow_angle']:.1f}°")
                if "spacing_error" in stats:
                    box.label(text=f"Scarto fra spigoli · {stats['spacing_error']:.2%}")
                if "flow_p95" in stats:
                    box.label(text=f"95° percentile · {stats['flow_p95']:.1f}°")
                if "fairing" in stats:
                    old = stats["fairing"]["before"]["flow_angle"]
                    box.label(text=f"Flusso finale · {old:.2f}° → {stats['flow_angle']:.2f}°")
                if "seam_angle" in stats:
                    box.label(text=f"Giunzione · {stats['seam_angle']:.1f}°")
                if stats.get("before_mirror"):
                    box.label(text="Fori riflessi dal lato positivo", icon='INFO')
                if stats.get("retry"):
                    box.label(text="Recupero · Asimmetrica", icon='INFO')
                    box.label(text="Contorni verificati")
                if report.get("subdivision"):
                    box.label(text="Smooth · Subdivision ×1", icon='MOD_SUBSURF')
                if stats.get("pairs"):
                    box.label(text=f"Simmetria · {stats['pairs']:,} coppie")
                source = obj.get("qf_source")
                if source and source.get("qz_recovered"):
                    box.label(text=f"Facce recuperate · {source['qz_added']}")
                if report.get("repair", {}).get("caps"):
                    box.label(text=f"Microfori riparati · {report['repair']['caps']}")
                if report.get("repair", {}).get("patches"):
                    box.label(text=f"Fori interni chiusi · {report['repair']['patches']}")
                if report.get("proxy"):
                    proxy = report["proxy"]
                    box.label(text="Volume ricostruito", icon='INFO')
                    box.label(text=f"Componenti {proxy['input'][0]} → {proxy['output'][0]}")
                if any(stats.get("cleanup", {}).values()):
                    box.label(text="Risultato riparato", icon='INFO')
                    box.label(text=f"Punti isolati rimossi   {stats['cleanup']['loose']}")
                changes = report.get("repair", {})
                if any(v for k, v in changes.items() if k not in {"caps", "patches"}):
                    box.label(text="Copia riparata", icon='INFO')
                    box.label(text=f"Spigoli separati   {changes['split_edges']}")
                    box.label(text=f"Vertici aggiunti   {changes['new_vertices']}")
                    box.label(text=f"Facce rimosse   {changes['removed_faces']}")
                    box.label(text=f"Punti sciolti rimossi   {changes['loose']}")
                if "rings" in stats:
                    box.label(text=f"{sum(stats['rings'].values())} anelli controllati")
                if "intersections" in stats:
                    box.label(text=f"Incroci tra facce   {stats['intersections']}",
                              icon='ERROR' if stats['intersections'] else 'CHECKMARK')
                if stats.get("folds"):
                    box.label(text=f"Quad da verificare   {stats['folds']}", icon='ERROR')
                box.operator("object.qf_inspect", icon='VERTEXSEL')
                if stats.get("changed"):
                    box.alert = not stats.get("rings")
                    box.label(text="Guscio unico" if stats.get("rings") else "Topologia modificata",
                              icon='INFO' if stats.get("rings") else 'ERROR')
                    for key, name in enumerate(("Componenti", "Eulero", "Contorni")):
                        box.label(text=f"{name}   {stats['original'][key]} → {stats['output'][key]}")
                box.label(text=f"{stats['faces']:,} quad   ·   {stats['poles']} poli interni")
                box.label(text=f"RMS {stats['rms']:.3%} della diagonale")
                box.label(text=f"Picco campionato {stats['peak']:.3%}")
            except (TypeError, ValueError, KeyError):
                pass


classes = (expressions.OBJECT_OT_qf_expressions, inspector.OBJECT_OT_qf_patches, inspector.OBJECT_OT_qf_layer) + parts.classes + ai.classes + drawing.classes + operators.classes + rig.classes + (QFSettings, OBJECT_OT_quadrafit, VIEW3D_PT_quadrafit)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    inspector.register_draw()
    bpy.types.Scene.qf_ai = PointerProperty(type=ai.QFAISettings)
    bpy.types.Scene.quadrafit = PointerProperty(type=QFSettings)


def unregister():
    inspector.unregister_draw()
    del bpy.types.Scene.qf_ai
    del bpy.types.Scene.quadrafit
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
