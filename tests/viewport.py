# SPDX-License-Identifier: GPL-3.0-or-later
"""Run only with --factory-startup --enable-event-simulate in a separate Blender."""
from pathlib import Path
import sys
import traceback
import bpy
from mathutils import Vector
from bpy_extras.view3d_utils import location_3d_to_region_2d

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import quadrafit
quadrafit.register()
ctx = bpy.context


def flow():
    win = ctx.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active
    space.show_region_ui = True
    space.region_3d.view_rotation = (1,0,0,0)
    space.region_3d.view_distance = 5
    space.region_3d.view_perspective = 'ORTHO'
    yield 0.6
    with ctx.temp_override(window=win, area=area, region=region):
        cfg = ctx.scene.quadrafit
        cfg.rows = 3
        cfg.segments = 8
        cfg.stroke_mode = "STRIP"
        assert bpy.ops.view3d.qf_draw('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    for y in (-0.55,0.55):
        for j in range(13):
            pos = location_3d_to_region_2d(region, space.region_3d, Vector((-0.6+j/10, y, 1)))
            xwin,ywin = int(pos.x+region.x), int(pos.y+region.y)
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=xwin, y=ywin)
            if j in (0,12):
                win.event_simulate(type='LEFTMOUSE', value='PRESS' if j==0 else 'RELEASE', x=xwin, y=ywin)
            yield 0.035
    yield 0.35
    for value in ('PRESS','RELEASE'):
        win.event_simulate(type='RET',value=value,x=xwin,y=ywin)
    yield 0.6
    with ctx.temp_override(window=win, area=area, region=region):
        print("PATCH", ctx.object.name, flush=True)
        assert len(ctx.object.data.polygons) == 24
        assert ctx.object.get("qf_guides")
        quadrafit.drawing.select(ctx, ctx.object["qf_source"])
        cfg.target = 300
        cfg.attempts = 1
        assert bpy.ops.object.quadrafit() == {'RUNNING_MODAL'}
    for _ in range(100):
        yield 0.2
        if win.view_layer.objects.active.get("quadrafit_stats"):
            break
    else:
        raise AssertionError("Modal worker timeout")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from doll import create_doll
    with ctx.temp_override(window=win, area=area, region=region):
        src = create_doll()
        assert bpy.ops.object.qf_preset(mode='BIPED') == {'FINISHED'}
        cfg.thumb = False
        assert bpy.ops.object.quadrafit() == {'RUNNING_MODAL'}
    for _ in range(300):
        yield .2
        if win.view_layer.objects.active and win.view_layer.objects.active.get("qf_pose_report"):
            break
    else:
        raise AssertionError("Modal FK timeout")
    with ctx.temp_override(window=win, area=area, region=region):
        assert ctx.object["qf_source"] == src
        assert bpy.ops.object.qf_pose() == {'FINISHED'}
        assert ctx.mode == 'POSE'
        print("Viewport tests passed", flush=True)


steps = flow()


def run():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(run, first_interval=1)
