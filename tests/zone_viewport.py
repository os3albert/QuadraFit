# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in a disposable UI with --factory-startup --enable-event-simulate."""

from pathlib import Path
import sys
import traceback
import bpy
from mathutils import Vector
from bpy_extras.view3d_utils import location_3d_to_region_2d

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if not hasattr(bpy.context.scene, "quadrazone"):
    import quadrazone
    import quadrafit

    quadrazone.register()
    quadrafit.register()
ctx = bpy.context


def steps():
    win = ctx.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    ui = next(r for r in area.regions if r.type == "UI")
    space = area.spaces.active
    space.show_region_ui = True
    space.region_3d.view_rotation = (1, 0, 0, 0)
    space.region_3d.view_perspective = "ORTHO"
    space.region_3d.view_distance = 5
    with ctx.temp_override(window=win, area=area, region=region):
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete()
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=26, y_subdivisions=20)
        src = ctx.object
        for label in ("A", "B"):
            src.data.materials.append(bpy.data.materials.new(label))
        for f in src.data.polygons:
            f.material_index = int(f.center.x > 0)
        ctx.scene.quadrazone.gap = 0
        ctx.scene.quadrafit.target = 300
    yield 0.8
    for cancel in [True, False]:
        with ctx.temp_override(window=win, area=area, region=ui):
            assert bpy.ops.object.qz_pick("INVOKE_DEFAULT", heat=True) == {
                "RUNNING_MODAL"
            }
        yield 0.4
        for code, point, shift, ctrl in [
            ("LEFTMOUSE", -0.45, False, False),
            ("D", 0, False, False),
            ("MINUS", 0, False, False),
            ("UP_ARROW", 0, False, False),
            ("RIGHT_BRACKET", 0, False, False),
            ("LEFTMOUSE", 0.45, True, False),
            ("LEFTMOUSE", 0.45, False, True),
            ("ESC" if cancel else "RET", 0, False, False),
        ]:
            p = location_3d_to_region_2d(region, space.region_3d, Vector((point, 0, 0)))
            for state in ["PRESS", "RELEASE"]:
                win.event_simulate(
                    type=code,
                    value=state,
                    x=int(region.x + p.x),
                    y=int(region.y + p.y),
                    shift=shift,
                    ctrl=ctrl,
                )
                yield 0.12
        yield 0.3
        with ctx.temp_override(window=win, area=area, region=region):
            if cancel:
                assert src.mode == "OBJECT"
                assert ctx.scene.quadrazone.gap == 0
            else:
                print("selected", src.mode, src.data.total_face_sel, flush=True)
                assert (
                    src.mode == "EDIT"
                    and src.data.total_face_sel == len(src.data.polygons) // 2
                )
                cfg = ctx.scene.quadrazone
                assert (
                    cfg.gap == 1
                    and cfg.angle == 30
                    and abs(cfg.threshold - 0.65) < 0.001
                )
                cfg.gap, cfg.angle = 0, 180
    # Change partition constraints, then resume with a normal click.
    with ctx.temp_override(window=win, area=area, region=ui):
        assert bpy.ops.object.qz_pick("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
    yield 0.4
    p = location_3d_to_region_2d(region, space.region_3d, Vector((0.45, 0, 0)))
    for code in ("LEFTMOUSE", "BACK_SPACE", "LEFTMOUSE", "RET"):
        for state in ("PRESS", "RELEASE"):
            win.event_simulate(
                type=code, value=state, x=int(region.x + p.x), y=int(region.y + p.y)
            )
            yield 0.15
    with ctx.temp_override(window=win, area=area, region=region):
        assert src.data.total_face_sel == len(src.data.polygons)
        print("Resumed selection", src.data.total_face_sel, flush=True)
        assert bpy.ops.object.qz_extract(remesh=True) == {"FINISHED"}
    for _ in range(150):
        yield 0.2
        if win.view_layer.objects.active.get("quadrafit_stats"):
            break
    with ctx.temp_override(window=win, area=area, region=region):
        assert ctx.object["qf_source"]["qz_source"] == src
        assert bpy.ops.object.qz_back() == {"FINISHED"}
        assert ctx.object == src and not src.hide_get()
        print("QuadraZone viewport passed", flush=True)


it = steps()


def run():
    try:
        return next(it)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(run, first_interval=1)
