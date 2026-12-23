# SPDX-License-Identifier: GPL-3.0-or-later
import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty

from .fields import DENSITY, GUIDE, PROTECT


class OBJECT_OT_qf_paint(bpy.types.Operator):
    bl_idname = "object.qf_paint"
    bl_label = "Dipingi influenza"
    bl_options = {'UNDO'}
    kind: EnumProperty(items=[(DENSITY, "Densità", ""), (PROTECT, "Flessione", "")])

    def execute(self, context):
        obj = context.object
        if obj.data.users > 1:
            self.report({'ERROR'}, "Rendi la mesh utente singolo prima di dipingere")
            return {'CANCELLED'}
        group = obj.vertex_groups.get(self.kind) or obj.vertex_groups.new(name=self.kind)
        obj.vertex_groups.active_index = group.index
        context.scene.quadrafit.paint = True
        bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
        return {'FINISHED'}


class MESH_OT_qf_guide(bpy.types.Operator):
    bl_idname = "mesh.qf_guide"
    bl_label = "Modifica guida QuadraFit"
    bl_options = {'UNDO'}
    clear: BoolProperty(default=False)

    def execute(self, context):
        mesh = context.edit_object.data
        bm = bmesh.from_edit_mesh(mesh)
        if not any(e.select for e in bm.edges):
            self.report({'WARNING'}, "Seleziona gli spigoli in modalità Edge")
            return {'CANCELLED'}
        layer = bm.edges.layers.int.get(GUIDE) or bm.edges.layers.int.new(GUIDE)
        marked = [e for e in bm.edges if e.select]
        for e in marked:
            e[layer] = int(not self.clear)
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        context.scene.quadrafit.guides = True
        self.report({'INFO'}, f"{len(marked)} spigoli aggiornati")
        return {'FINISHED'}


class OBJECT_OT_qf_inspect(bpy.types.Operator):
    bl_idname = "object.qf_inspect"
    bl_label = "Seleziona poli interni"
    bl_options = {'UNDO'}

    def execute(self, context):
        obj = context.object
        for other in context.selected_objects:
            if other != obj:
                other.select_set(False)
        obj.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        count = 0
        for v in bm.verts:
            if not v.hide and not v.is_boundary and len(v.link_edges) != 4:
                v.select_set(True)
                count += 1
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        self.report({'INFO'}, f"{count} poli visibili")
        return {'FINISHED'}


class OBJECT_OT_qf_preset(bpy.types.Operator):
    bl_idname = "object.qf_preset"
    bl_label = "Applica profilo"
    bl_options = {'UNDO'}
    mode: EnumProperty(items=[("BIPED","Bipede FK","Posa A, guscio unico, pollici e rig FK"),
                              ("OPTIMAL", "Ottimale", "Confronto automatico, 6000 quad"),
                              ("CHARACTER", "Character", "16000 quad, curvature, UV e pesi"),
                              ("SOLID", "Solidi geometrici", "4000 quad, spigoli e contorni"),
                              ("PANEL", "Abiti aperti", "Pannelli e maniche, senza specchio né volume"),
                              ("LEAF", "Foglie", "Lamine aperte, mantiene i bordi e le aperture"),
                              ("FAST", "Bozza", ""), ("ART", "Organico", ""),
                              ("HARD", "Meccanico", ""), ("RIG", "Animazione", "")])

    def execute(self, context):
        cfg = context.scene.quadrafit
        presets = {
            "BIPED": (14500, 1, 0, 0., False, False),
            "OPTIMAL": (6000, 2, 6, 0.55, False, False),
            "CHARACTER": (16000, 2, 8, 0.85, False, True),
            "SOLID": (4000, 3, 0, 0.0, True, False),
            "PANEL": (4000, 3, 4, .15, False, False),
            "LEAF": (900, 2, 3, .2, False, False),
        }
        if self.mode in presets:
            cfg.target, cfg.attempts, cfg.steps, cfg.curvature, cfg.sharp, cfg.weights = presets[self.mode]
            cfg.method = "BIPED" if self.mode == "BIPED" else "AUTO"
            cfg.mirror = 'NONE'
            cfg.repair = cfg.boundary = cfg.strict = True
            cfg.rebuild = 'OFF' if cfg.sharp else 'AUTO'
            cfg.face_loops = self.mode == "CHARACTER"
            if cfg.face_loops:
                for key in ("eye_spacing","eye_height","lip_height","lip_curve"):
                    cfg.property_unset(key)
            cfg.resolution = 296 if self.mode == "CHARACTER" else 0
            cfg.source_density = {"CHARACTER": .85, "OPTIMAL": .55}.get(self.mode, 0.)
            cfg.smooth_preview = "AUTO"
            cfg.paint = cfg.guides = cfg.materials = True
            cfg.uv = self.mode in {"CHARACTER","BIPED"}
            cfg.cap_mode = "ZONE"
            if self.mode in {"PANEL", "LEAF"}:
                cfg.method, cfg.rebuild, cfg.uv, cfg.safe_open = "FLOW", "OFF", True, True
                cfg.cap_mode = "OFF" if self.mode=="LEAF" else "ZONE"
                cfg.source_density = .75 if self.mode=="PANEL" else .25
                cfg.smooth_preview = "OFF"
            if self.mode == "BIPED":
                cfg.batch = cfg.strict = cfg.paint = cfg.guides = False
                cfg.rebuild = "OFF"
                for key in ("chin", "eye_height", "lip_height", "eye_spacing", "thumb"):
                    cfg.property_unset(key)
            cfg.bias, cfg.gain, cfg.pull, cfg.seed = 0, 2, 0.8, 0
            self.report({'INFO'}, f"Profilo applicato · {cfg.target} quad per oggetto")
            return {'FINISHED'}
        cfg.attempts, cfg.steps, cfg.sharp, cfg.curvature, cfg.weights = {
            'FAST': (1, 0, False, 0, False), 'ART': (3, 5, False, 0.5, False),
            'HARD': (3, 1, True, 0, False), 'RIG': (5, 6, False, 0.25, True),
        }[self.mode]
        cfg.paint = cfg.guides = self.mode != 'FAST'
        return {'FINISHED'}


classes = (OBJECT_OT_qf_paint, MESH_OT_qf_guide, OBJECT_OT_qf_inspect, OBJECT_OT_qf_preset)


class OBJECT_OT_qf_compare(bpy.types.Operator):
    bl_idname = "object.qf_compare"
    bl_label = "Alterna reticolo e solido"
    bl_options = {'UNDO'}

    def execute(self, context):
        obj = context.object
        source = obj.get("qf_source")
        if not source or source.name not in context.view_layer.objects:
            self.report({'WARNING'}, "Sorgente non disponibile nella vista")
            return {'CANCELLED'}
        overlay = obj.display_type != 'WIRE'
        source.hide_set(not overlay)
        obj.display_type = 'WIRE' if overlay else 'SOLID'
        obj.show_in_front = overlay
        return {'FINISHED'}


class OBJECT_OT_qf_render(bpy.types.Operator):
    bl_idname = "object.qf_render"
    bl_label = "Alterna mesh nel render"
    bl_description = "Abilita il risultato o la sorgente nel render. Una patch copre solo la zona disegnata"
    bl_options = {'UNDO'}

    def execute(self, context):
        obj = context.object
        source = obj.get("qf_source")
        if not source or not source.is_editable:
            self.report({'WARNING'}, "Sorgente non modificabile")
            return {'CANCELLED'}
        source.hide_render = obj.hide_render
        obj.hide_render = not obj.hide_render
        enabled = source if obj.hide_render else obj
        self.report({'INFO'}, f"Render attivo per {enabled.name}")
        return {'FINISHED'}


classes += (OBJECT_OT_qf_compare, OBJECT_OT_qf_render)


class OBJECT_OT_qf_defects(bpy.types.Operator):
    bl_idname = "object.qf_defects"
    bl_label = "Seleziona difetti"
    bl_description = "Mostra sulla mesh di base i vertici problematici senza selezionare i contorni aperti regolari"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.object
        return obj is not None and obj.type == 'MESH' and obj.data.is_editable and context.mode == 'OBJECT'

    def execute(self, context):
        from .repair import problems
        obj = context.object
        for other in context.selected_objects:
            if other != obj:
                other.select_set(False)
        obj.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        edges, vertices = problems(bm)
        selected = {v for v in vertices if not v.hide}
        selected.update(v for e in edges for v in e.verts if not v.hide)
        selected.update(v for f in bm.faces if f.calc_area() == 0 for v in f.verts if not v.hide)
        for v in selected:
            v.select_set(True)
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        self.report({'INFO'}, f"Mesh di base · {len(selected)} vertici da verificare")
        return {'FINISHED'}


classes += (OBJECT_OT_qf_defects,)
