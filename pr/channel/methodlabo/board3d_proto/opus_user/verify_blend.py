"""Open board3d.blend and check it against the brief; writes logs/verify_blend.json.

  blender -b board3d.blend -P verify_blend.py
  python verify_blend.py                          # bpy module
"""
import json
import os

import bpy  # noqa: I001

HERE = os.path.dirname(os.path.abspath(__file__))
if not bpy.data.filepath:
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "board3d.blend"))

sc = bpy.context.scene
figs = [o for o in bpy.data.objects if o.name[:2] in ("R_", "W_")]
board = bpy.data.objects["Board"]
ball = bpy.data.objects["Ball"]
cam = sc.camera
dims = board.dimensions


def frames_keyed(ob):
    ad = ob.animation_data
    act = ad.action if ad else None
    if act is None:
        return 0
    keys = set()
    for layer in act.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    keys.update(int(k.co.x) for k in fc.keyframe_points)
    return len(keys)


def at(ob, f):
    sc.frame_set(f)
    return [round(v, 3) for v in ob.matrix_world.translation]


fig_h = {}
for o in figs[:1]:
    zs = [v.co.z for v in o.data.vertices]
    fig_h = {"total_with_base": round(max(zs) - min(zs), 3)}

res = {
    "blender": bpy.app.version_string,
    "engine": sc.render.engine, "device": sc.cycles.device,
    "resolution": [sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage],
    "fps": sc.render.fps, "frame_range": [sc.frame_start, sc.frame_end],
    "board_dims_m": [round(d, 3) for d in dims],
    "figures": len(figs),
    "red": sum(o.name.startswith("R_") for o in figs),
    "white": sum(o.name.startswith("W_") for o in figs),
    "figure_colors": {o.name: [round(c, 3) for c in o.color[:3]] for o in figs if o.name.endswith("GK")},
    "figure_height": fig_h,
    "figure_mesh_users": figs[0].data.users if figs else 0,
    "camera_clip": [cam.data.clip_start, cam.data.clip_end],
    "keyed_frames": {"Cam": frames_keyed(cam), "Ball": frames_keyed(ball),
                     "R_RM": frames_keyed(bpy.data.objects["R_RM"])},
    "camera_pos": {f: at(cam, f) for f in (1, 100, 215)},
    "ball_pos": {f: at(ball, f) for f in (1, 100, 215, 238, 360)},
    "markers": sorted((m.frame, m.name) for m in sc.timeline_markers),
    "images": [(i.name, i.filepath, bool(i.packed_file)) for i in bpy.data.images],
    "actions_left_from_glb": [a.name for a in bpy.data.actions if not a.name.endswith("Action")],
}
os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
with open(os.path.join(HERE, "logs", "verify_blend.json"), "w") as fh:
    json.dump(res, fh, indent=1)
print(json.dumps(res, indent=1))
