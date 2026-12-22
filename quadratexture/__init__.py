# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone build. The atlas and surface modules are bundled by make build."""

import bpy
from . import atlas


def activate(ctx, obj):
    for other in ctx.selected_objects:
        other.select_set(False)
    ctx.view_layer.objects.active = obj
    obj.select_set(True)


def hide_wires(ctx):
    if ctx.space_data and ctx.space_data.type == "VIEW_3D":
        if ctx.space_data.shading.type == "WIREFRAME":
            ctx.space_data.shading.type = "SOLID"
        ctx.space_data.overlay.show_wireframes = False


class QTSettings(atlas.Settings, bpy.types.PropertyGroup):
    pass


class OBJECT_OT_qt_texture(atlas.Bake, bpy.types.Operator):
    bl_idname = "object.qt_texture"
    settings = "quadratexture"


class VIEW3D_PT_quadratexture(bpy.types.Panel):
    bl_label = "QuadraTexture"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "QuadraTexture"

    def draw(self, ctx):
        if not OBJECT_OT_qt_texture.poll(ctx):
            self.layout.label(text="Seleziona una mesh in Object Mode")
            return
        atlas.draw(self.layout, ctx.object, ctx.scene.quadratexture, "object.qt_texture")
        self.layout.label(text="Copia statica · render sulla fonte")
        self.layout.label(text="Esporta solo l’oggetto selezionato")


classes = (QTSettings, OBJECT_OT_qt_texture, VIEW3D_PT_quadratexture)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.quadratexture = bpy.props.PointerProperty(type=QTSettings)


def unregister():
    del bpy.types.Scene.quadratexture
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
