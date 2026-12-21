# SPDX-License-Identifier: GPL-3.0-or-later
"""Viewport tool for sketching editable rows on a sculpt."""
import bpy
import gpu
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Vector

from .patch import Sculpt, build


def store_guides(context, source, strokes, closed):
    data = bpy.data.curves.new("QF • Tratti", 'CURVE')
    data.dimensions = '3D'
    inv = source.matrix_world.inverted()
    for stroke in strokes:
        spline = data.splines.new('POLY')
        spline.points.add(len(stroke)-1)
        for v, point in zip(spline.points, stroke):
            v.co = (*tuple(inv @ point), 1.0)
        spline.use_cyclic_u = closed
    obj = bpy.data.objects.new(data.name, data)
    context.collection.objects.link(obj)
    obj.parent = source
    obj["qf_strokes"] = True
    obj.show_in_front = True
    obj.hide_render = True
    context.view_layer.update()
    return obj


def create_patch(context, guides, sculpt=None):
    cfg = context.scene.quadrafit
    source = guides.parent
    if not source or source.type != 'MESH':
        raise ValueError("Manca la scultura collegata")
    splines = guides.data.splines
    if not splines or any(s.type != 'POLY' or s.use_cyclic_u != splines[0].use_cyclic_u for s in splines):
        raise ValueError("Usa polilinee tutte aperte o tutte chiuse")
    strokes = [[guides.matrix_world @ p.co.xyz for p in s.points] for s in splines]
    if sculpt is None:
        sculpt = Sculpt(source, context.evaluated_depsgraph_get())
    points, faces, uv, peak = build(sculpt, strokes, splines[0].use_cyclic_u,
                                    cfg.segments, cfg.rows, cfg.smoothing)
    inv = source.matrix_world.inverted()
    mesh = bpy.data.meshes.new(source.name + "_Patch")
    mesh.from_pydata([inv @ p for p in points], [], faces)
    if source.matrix_world.is_negative:
        mesh.flip_normals()
        uv = [uv[i+offset] for i in range(0,len(uv),4) for offset in (0,3,2,1)]
    mesh.update()
    tex = mesh.uv_layers.new(name="Patch")
    for item, coord in zip(tex.uv, uv):
        item.vector = coord
    obj = bpy.data.objects.new(mesh.name, mesh)
    context.collection.objects.link(obj)
    obj.matrix_world = source.matrix_world
    obj.display_type = 'WIRE'
    obj.show_in_front = True
    obj.hide_render = True
    obj["qf_guides"] = guides
    obj["qf_peak"] = peak
    obj["qf_source"] = source
    guides.hide_set(True)
    select(context, obj)
    return obj


def select(context, obj):
    for other in context.selected_objects:
        other.select_set(False)
    obj.hide_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj


class OBJECT_OT_qf_edit_strokes(bpy.types.Operator):
    bl_idname = "object.qf_edit_strokes"
    bl_label = "Correggi tratti"
    bl_options = {'UNDO'}

    def execute(self, context):
        obj = context.object
        guides = obj.get("qf_guides")
        if not guides or guides.name not in context.view_layer.objects:
            return {'CANCELLED'}
        obj.hide_set(True)
        select(context, guides)
        bpy.ops.object.mode_set(mode='EDIT')
        return {'FINISHED'}


class OBJECT_OT_qf_rebuild(bpy.types.Operator):
    bl_idname = "object.qf_rebuild"
    bl_label = "Genera nuova patch"
    bl_options = {'UNDO'}

    def execute(self, context):
        try:
            create_patch(context, context.object)
            return {'FINISHED'}
        except (ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class VIEW3D_OT_qf_draw(bpy.types.Operator):
    bl_idname = "view3d.qf_draw"
    bl_label = "Disegna sulla scultura"
    bl_description = "Disegna almeno due tratti in sequenza. Invio genera la patch, Esc annulla"
    bl_options = {'UNDO', 'BLOCKING'}
    handler = None

    def invoke(self, context, event):
        if context.area.type != 'VIEW_3D' or context.mode != 'OBJECT':
            return {'CANCELLED'}
        self.source = context.object
        self.area = context.area
        self.region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.rv = context.space_data.region_3d
        self.mode = context.scene.quadrafit.stroke_mode
        self.strokes = []
        self.line = []
        self.drawing = False
        self.preview = []
        try:
            self.sculpt = Sculpt(self.source, context.evaluated_depsgraph_get())
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.handler = bpy.types.SpaceView3D.draw_handler_add(self.overlay, (), 'WINDOW', 'POST_VIEW')
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        self.status(context)
        return {'RUNNING_MODAL'}

    def status(self, context, message=""):
        context.workspace.status_text_set(
            f"QuadraFit   ·   {len(self.strokes)} tratti   ·   LMB disegna   ·   MMB ruota   ·   "
            f"Backspace rimuove   ·   Invio crea   ·   Esc annulla   {message}")
        self.area.tag_redraw()

    def overlay(self):
        if bpy.context.area != self.area:
            return
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        depth = gpu.state.depth_test_get()
        try:
            gpu.state.depth_test_set('NONE')
            shader.bind()
            if self.preview:
                shader.uniform_float('color', (0.25, 0.87, 0.78, 1.0))
                batch_for_shader(shader, 'LINES', {"pos": self.preview}).draw(shader)
            for stroke in self.strokes + [self.line]:
                if len(stroke) < 2:
                    continue
                points = list(stroke)
                if self.mode != 'STRIP' and stroke is not self.line:
                    points.append(points[0])
                shader.uniform_float('color', (1.0, 0.46, 0.03, 1.0))
                batch_for_shader(shader, 'LINE_STRIP', {"pos": points}).draw(shader)
        finally:
            gpu.state.depth_test_set(depth)

    def update_preview(self, context):
        self.preview = []
        cfg = context.scene.quadrafit
        if len(self.strokes) >= 2:
            try:
                points, faces, _, _ = build(self.sculpt, self.strokes, self.mode != 'STRIP',
                                             cfg.segments, cfg.rows, cfg.smoothing)
                self.preview = [points[k] for a,b,c,d in faces for k in (a,b,b,c,c,d,d,a)]
            except ValueError as exc:
                self.status(context, str(exc))
                return
        self.status(context)

    def ray(self, xy):
        origin = view3d_utils.region_2d_to_origin_3d(self.region, self.rv, xy)
        direction = view3d_utils.region_2d_to_vector_3d(self.region, self.rv, xy)
        return origin, direction

    def modal(self, context, event):
        try:
            return self.handle(context, event)
        except Exception as exc:
            self.cancel(context)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

    def handle(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self.cancel(context)
            return {'CANCELLED'}
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
                          'NDOF_MOTION', 'TRACKPADPAN', 'TRACKPADZOOM'} and not self.drawing:
            return {'PASS_THROUGH'}
        if event.value == 'PRESS' and event.type == 'BACK_SPACE':
            if self.strokes:
                self.strokes.pop()
            self.update_preview(context)
        if event.value == 'PRESS' and event.type in {'RET', 'NUMPAD_ENTER'}:
            if len(self.strokes) < 2:
                self.status(context, "Servono almeno due tratti")
                return {'RUNNING_MODAL'}
            self.cancel(context)
            guides = store_guides(context, self.source, self.strokes, self.mode != 'STRIP')
            try:
                create_patch(context, guides, self.sculpt)
            except ValueError as exc:
                select(context, guides)
                self.report({'WARNING'}, f"Tratti salvati. {exc}")
            return {'FINISHED'}

        xy = Vector((event.mouse_x-self.region.x, event.mouse_y-self.region.y))
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            self.drawing = True
            self.start = xy
            self.last = None
        if self.drawing and event.type in {'MOUSEMOVE', 'LEFTMOUSE'}:
            if self.last is None or (self.last-xy).length >= 3:
                hit = self.sculpt.tree.ray_cast(*self.ray(xy))[0]
                if hit is not None:
                    self.line.append(hit)
                self.last = xy
                self.area.tag_redraw()
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self.drawing = False
                stroke, self.line = self.line, []
                if self.mode == 'SECTION':
                    try:
                        point = self.sculpt.tree.ray_cast(*self.ray((self.start+xy)/2))[0]
                        if point is None or (xy-self.start).length < 5:
                            raise ValueError("Il centro del tratto deve attraversare la scultura")
                        a, view = self.ray(self.start)
                        b, other = self.ray(xy)
                        normal = (b-a).cross(view) if not self.rv.is_perspective else view.cross(other)
                        stroke = self.sculpt.section(point, normal)
                    except ValueError as exc:
                        self.status(context, str(exc))
                        return {'RUNNING_MODAL'}
                if len(stroke) >= (2 if self.mode == 'STRIP' else 3):
                    self.strokes.append(stroke)
                self.update_preview(context)
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        if self.handler is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self.handler, 'WINDOW')
            self.handler = None
            context.workspace.status_text_set(None)
            context.window.cursor_modal_restore()
            self.area.tag_redraw()


classes = (OBJECT_OT_qf_edit_strokes, OBJECT_OT_qf_rebuild, VIEW3D_OT_qf_draw)
