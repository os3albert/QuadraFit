# SPDX-License-Identifier: GPL-3.0-or-later
"""Repair split AI imports on a separate static mesh and manage wire overlays."""

import json
from pathlib import Path

import bmesh
import bpy
import numpy as np
from bpy.props import BoolProperty, IntProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from . import atlas
from .surface import inspect_mesh, read, redistribute

_views = {}


@bpy.app.handlers.persistent
def forget_views(_):
    _views.clear()


class OBJECT_OT_qc_texture(atlas.Bake, bpy.types.Operator):
    bl_idname = "object.qc_texture"
    settings = "quadraclean"


class QCSettings(atlas.Settings, bpy.types.PropertyGroup):
    protect_seams: BoolProperty(
        name="Non saldare cuciture",
        default=True,
        description="Tieni separati i bordi coincidenti se almeno un lato è segnato con Mark Seam",
    )
    protect: BoolProperty(
        name="Rispetta materiali",
        default=True,
        description="Separa le giunzioni che cambiano materiale",
    )
    crease: IntProperty(
        name="Proteggi pieghe da (°)",
        default=55,
        min=5,
        max=120,
        description="Angolo tra le facce oltre il quale proteggere il bordo",
    )
    steps: IntProperty(
        name="Passi densità",
        default=5,
        min=1,
        max=12,
        description="Riduce le differenze locali di spaziatura sulla copia, senza decimare",
    )
    report: StringProperty(options={"SKIP_SAVE"})
    inspected: PointerProperty(type=bpy.types.Object, options={"SKIP_SAVE"})


def mesh_active(ctx):
    return ctx.object is not None and ctx.object.type == "MESH"


def restore(space):
    state = _views.pop(space.as_pointer(), None)
    if state is None:
        return
    overlays, wires, shading, objects = state
    space.overlay.show_overlays = overlays
    space.overlay.show_wireframes = wires
    space.shading.type = shading
    for obj, wire, all_edges, display in objects:
        try:
            obj.show_wire = wire
            obj.show_all_edges = all_edges
            obj.display_type = display
        except (ReferenceError, RuntimeError, AttributeError):
            continue


def hide_wires(ctx):
    space = ctx.space_data
    if not space or space.type != "VIEW_3D":
        return
    key = space.as_pointer()
    if key not in _views:
        _views[key] = (
            space.overlay.show_overlays,
            space.overlay.show_wireframes,
            space.shading.type,
            [],
        )
    records = _views[key][3]
    obj = ctx.object
    if obj.is_editable and (
        obj.show_wire or obj.show_all_edges or obj.display_type in {"WIRE", "BOUNDS"}
    ):
        if not any(o[0] == obj for o in records):
            records.append((obj, obj.show_wire, obj.show_all_edges, obj.display_type))
        obj.show_wire = False
        obj.show_all_edges = False
        if obj.display_type in {"WIRE", "BOUNDS"}:
            obj.display_type = "TEXTURED"
    if space.shading.type == "WIREFRAME":
        space.shading.type = "SOLID"
    space.overlay.show_wireframes = False
    if ctx.mode == "EDIT_MESH":
        space.overlay.show_overlays = False


class VIEW3D_OT_qc_view(bpy.types.Operator):
    bl_idname = "view3d.qc_view"
    bl_label = "Vista pulita"
    bl_description = (
        "Nasconde il reticolo. Il pulsante di ripristino riattiva le impostazioni precedenti"
    )
    reset: BoolProperty(default=False, options={"SKIP_SAVE"})

    def execute(self, ctx):
        if not mesh_active(ctx) or not ctx.space_data or ctx.space_data.type != "VIEW_3D":
            return {"CANCELLED"}
        if self.reset:
            restore(ctx.space_data)
        else:
            hide_wires(ctx)
        return {"FINISHED"}


class OBJECT_OT_qc_inspect(bpy.types.Operator):
    bl_idname = "object.qc_inspect"
    bl_label = "Analizza bordi"
    bl_description = "Conta le isole geometriche e simula la saldatura senza cambiare la mesh"

    @classmethod
    def poll(cls, ctx):
        return mesh_active(ctx) and ctx.mode == "OBJECT"

    def execute(self, ctx):
        cfg = ctx.scene.quadraclean
        obj = ctx.object
        deps = ctx.evaluated_depsgraph_get()
        evaluated = obj.evaluated_get(deps)
        try:
            mesh = evaluated.to_mesh()
            _, info = inspect_mesh(mesh, cfg.protect, cfg.crease, cfg.protect_seams)
            info.update(crease=cfg.crease, protect=cfg.protect)
            cfg.report = json.dumps(info)
            cfg.inspected = obj
            self.report({"INFO"}, f"{info['matched']:,} coppie di bordi compatibili")
            return {"FINISHED"}
        except (ValueError, RuntimeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        finally:
            evaluated.to_mesh_clear()


def activate(ctx, obj):
    for o in ctx.selected_objects:
        o.select_set(False)
    obj.hide_set(False)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj


def reconnect(mesh, labels, info):
    if not info["merged"]:
        return
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        before = sum(not v.is_manifold for v in bm.verts)
        merge = {
            bm.verts[i]: bm.verts[int(labels[i])]
            for i in np.flatnonzero(labels != np.arange(len(labels)))
        }
        bmesh.ops.weld_verts(bm, targetmap=merge)
        if (
            len(bm.faces) != info["faces"]
            or len(bm.verts) != info["vertices"] - info["merged"]
            or sum(not v.is_manifold for v in bm.verts) > before
            or sum(len(e.link_faces) > 2 for e in bm.edges) > info["nonmanifold"]
        ):
            raise ValueError("Saldatura non sicura. Riduci l'angolo o usa Vista pulita")
        bm.normal_update()
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()


def shade(mesh, cfg):
    # Rebuild shading fans after welding without deleting intentional sharp edges.
    ids = read(mesh.loops, "edge_index")
    lengths = read(mesh.polygons, "loop_total")
    owner = np.repeat(np.arange(len(lengths)), lengths)[np.argsort(ids)]
    degree = np.bincount(ids, minlength=len(mesh.edges))
    i = np.flatnonzero(degree == 2)
    index = (degree.cumsum() - degree)[i]
    a, b = owner[index], owner[index + 1]
    normal = read(mesh.polygons, "normal", 3, np.float32)
    crease = np.einsum("ij,ij->i", normal[a], normal[b]) < np.cos(np.radians(cfg.crease))
    if cfg.protect:
        mat = read(mesh.polygons, "material_index")
        crease |= mat[a] != mat[b]
    sharp = read(mesh.edges, "use_edge_sharp", dtype=np.bool_)
    sharp[i] |= crease
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
    mesh.edges.foreach_set("use_edge_sharp", sharp)
    mesh.update()


def make_copy(ctx, src, cfg, redistribution):
    deps = ctx.evaluated_depsgraph_get()
    evaluated = src.evaluated_get(deps)
    mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=deps)
    out = None
    original_selection = list(ctx.selected_objects)
    try:
        mesh.name = src.name + (" · Uniforme" if redistribution else " · Continua")
        scale = np.asarray(src.matrix_world.to_scale(), dtype=float)
        if np.min(scale) < 1e-10:
            raise ValueError("Scala nulla. Controlla le trasformazioni")
        labels, info = inspect_mesh(mesh, cfg.protect, cfg.crease, cfg.protect_seams)
        uv = {layer.name: read(layer.uv, "vector", 2, np.float32) for layer in mesh.uv_layers}
        mats = read(mesh.polygons, "material_index")
        out = bpy.data.objects.new(mesh.name, mesh)
        ctx.collection.objects.link(out)
        out.matrix_world = src.matrix_world.copy()
        for i, slot in enumerate(evaluated.material_slots):
            if i < len(mesh.materials):
                mesh.materials[i] = slot.material.original if slot.material else None
        activate(ctx, out)
        if mesh.has_custom_normals:
            if bpy.ops.mesh.customdata_custom_splitnormals_clear() != {"FINISHED"}:
                raise ValueError("Impossibile ricalcolare le normali")
        reconnect(mesh, labels, info)
        if not np.array_equal(mats, read(mesh.polygons, "material_index")):
            raise ValueError("Assegnazione dei materiali cambiata")
        for name, expected in uv.items():
            current = mesh.uv_layers.get(name)
            if not current or not np.array_equal(
                expected, read(current.uv, "vector", 2, np.float32)
            ):
                raise ValueError("Coordinate UV cambiate. Operazione annullata")
        if redistribution:
            info.update(redistribute(mesh, scale, cfg.steps, cfg.crease, cfg.protect))
        shade(mesh, cfg)
        if mesh.validate():
            raise ValueError("Copia con dati non validi. Usa Analizza bordi")
        info.update(uv=len(uv), crease=cfg.crease, protect=cfg.protect)
        out["qc_source"] = src
        out["qc_stats"] = json.dumps(info)
        out.hide_render = True
        out.show_wire = out.show_all_edges = False
        src.hide_set(True)
        return out, info
    except Exception:
        if out:
            bpy.data.objects.remove(out, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        for obj in original_selection:
            obj.select_set(True)
        ctx.view_layer.objects.active = src
        raise


class OBJECT_OT_qc_copy(bpy.types.Operator):
    bl_idname = "object.qc_copy"
    bl_label = "Crea copia pulita"
    bl_description = (
        "Copia statica della posa visibile, con materiali e UV. L'originale resta in scena"
    )
    bl_options = {"UNDO", "BLOCKING"}
    relax: BoolProperty(default=False, options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, ctx):
        return mesh_active(ctx) and ctx.mode == "OBJECT"

    def execute(self, ctx):
        src = ctx.object
        try:
            if any(m.type == "WIREFRAME" and m.show_viewport for m in src.modifiers):
                raise ValueError("Disattiva il modificatore Wireframe prima di creare la copia")
            out, info = make_copy(ctx, src, ctx.scene.quadraclean, self.relax)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        hide_wires(ctx)
        self.report(
            {"INFO"}, f"{info['merged']:,} vertici riuniti · {len(out.data.polygons):,} facce"
        )
        return {"FINISHED"}


class OBJECT_OT_qc_original(bpy.types.Operator):
    bl_idname = "object.qc_original"
    bl_label = "Torna all'originale"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, ctx):
        return mesh_active(ctx) and ctx.mode == "OBJECT" and "qc_source" in ctx.object

    def execute(self, ctx):
        obj = ctx.object
        src = obj.get("qc_source")
        if not src or src.name not in ctx.view_layer.objects:
            self.report({"WARNING"}, "Originale non disponibile")
            return {"CANCELLED"}
        activate(ctx, src)
        obj.hide_set(True)
        return {"FINISHED"}


class EXPORT_SCENE_OT_qc_glb(bpy.types.Operator, ExportHelper):
    bl_idname = "export_scene.qc_glb"
    bl_label = "Esporta copia GLB"
    bl_description = "Esporta solo la copia pulita, con normali, materiali e UV"
    filename_ext = ".glb"
    filter_glob: StringProperty(default="*.glb", options={"HIDDEN"})

    @classmethod
    def poll(cls, ctx):
        return (
            mesh_active(ctx)
            and ctx.mode == "OBJECT"
            and ("qc_stats" in ctx.object or "qc_atlas" in ctx.object)
        )

    def invoke(self, ctx, event):
        folder = Path(bpy.data.filepath).parent if bpy.data.filepath else Path.home()
        self.filepath = str(folder / (bpy.path.clean_name(ctx.object.name) + ".glb"))
        return ExportHelper.invoke(self, ctx, event)

    def execute(self, ctx):
        obj = ctx.object
        selected = list(ctx.selected_objects)
        try:
            activate(ctx, obj)
            result = bpy.ops.export_scene.gltf(
                filepath=self.filepath,
                export_format="GLB",
                use_selection=True,
                export_texcoords=True,
                export_normals=True,
                export_materials="EXPORT",
                export_animations=False,
                export_extras=False,
                export_apply=False,
            )
            path = Path(bpy.path.abspath(self.filepath))
            if "FINISHED" not in result or not path.is_file():
                raise RuntimeError("Esportazione GLB non completata")
            self.report({"INFO"}, "GLB salvato · " + path.name)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        finally:
            obj.select_set(False)
            for other in selected:
                other.select_set(True)
            ctx.view_layer.objects.active = obj


class VIEW3D_PT_quadraclean(bpy.types.Panel):
    bl_label = "QuadraClean"
    bl_idname = "VIEW3D_PT_quadraclean"
    bl_category = "QuadraClean"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, ctx):
        layout = self.layout
        cfg = ctx.scene.quadraclean
        obj = ctx.object
        if not mesh_active(ctx):
            layout.label(text="Seleziona una mesh")
            return
        layout.operator("view3d.qc_view", text="Vista pulita", icon="HIDE_OFF").reset = False
        if ctx.space_data.as_pointer() in _views:
            layout.operator(
                "view3d.qc_view", text="Ripristina vista", icon="LOOP_BACK"
            ).reset = True
        if ctx.mode != "OBJECT":
            layout.label(text="Passa a Object Mode per la copia")
            return
        layout.label(text="Copia statica · posa visibile", icon="INFO")
        if obj.modifiers or obj.data.shape_keys or obj.vertex_groups:
            layout.label(text="Rig e modificatori restano alla fonte")
        atlas.draw(layout, obj, cfg, "object.qc_texture")
        layout.prop(cfg, "protect")
        layout.prop(cfg, "protect_seams")
        layout.prop(cfg, "crease")
        layout.operator("object.qc_inspect", icon="VIEWZOOM")
        layout.operator("object.qc_copy", text="Salda e leviga", icon="AUTOMERGE_ON").relax = False
        layout.prop(cfg, "steps")
        layout.operator(
            "object.qc_copy", text="Salda e uniforma densità", icon="MOD_SMOOTH"
        ).relax = True
        stats = cfg.report if cfg.inspected == obj else obj.get("qc_stats")
        if stats:
            info = json.loads(stats)
            box = layout.box()
            box.label(text="Analisi" if cfg.inspected == obj else "Copia pulita")
            box.label(text=f"Isole   {info['components']:,} → {info['after_components']:,}")
            box.label(text=f"Coppie compatibili   {info['matched']:,}")
            box.label(text=f"Vertici riuniti   {info['merged']:,}")
            if info.get("nonmanifold"):
                box.label(text="Spigoli non manifold sulla fonte", icon="ERROR")
            if "before" in info:
                box.label(text=f"Disuniformità   {info['before']:.3f} → {info['after']:.3f}")
        if "qc_stats" in obj or "qc_atlas" in obj:
            layout.operator("export_scene.qc_glb", icon="EXPORT")
            layout.operator("object.qc_original", icon="LOOP_BACK")
            layout.label(text="Il render usa ancora la fonte")


classes = (
    QCSettings,
    OBJECT_OT_qc_texture,
    VIEW3D_OT_qc_view,
    OBJECT_OT_qc_inspect,
    OBJECT_OT_qc_copy,
    OBJECT_OT_qc_original,
    EXPORT_SCENE_OT_qc_glb,
    VIEW3D_PT_quadraclean,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.quadraclean = PointerProperty(type=QCSettings)
    bpy.app.handlers.load_pre.append(forget_views)


def unregister():
    bpy.app.handlers.load_pre.remove(forget_views)
    for screen in getattr(bpy.data, "screens", ()):
        for area in screen.areas:
            if area.type == "VIEW_3D" and area.spaces.active.as_pointer() in _views:
                restore(area.spaces.active)
    _views.clear()
    del bpy.types.Scene.quadraclean
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
