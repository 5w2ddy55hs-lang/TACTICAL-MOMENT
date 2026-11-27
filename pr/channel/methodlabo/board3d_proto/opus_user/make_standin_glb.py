"""Stand-in rigged player GLB for the board3d look test.

Only needed when the real TM_H31_Player_Rigged.glb is not available. It mimics
the brief's spec so build_board3d.py exercises the same import -> pick action ->
bake path: Y-up glTF, ~1.75 m tall, 21 bones, T-pose rest, several actions
(T-pose, idle, run, kick, arms-up) and one material. Shape is a plain smooth
mannequin built with a Skin modifier (no external assets).

Run (either way):
  blender -b -P make_standin_glb.py -- [--out PATH]
  python make_standin_glb.py [--out PATH]          # with the bpy module
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))


def script_args():
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1:]
    if os.path.basename(sys.argv[0]).lower().startswith("blender"):
        return []
    return sys.argv[1:]


ARGS = script_args()
OUT = os.path.join(HERE, "standin", "TM_STANDIN_Player_Rigged.glb")
if "--out" in ARGS:
    OUT = os.path.abspath(ARGS[ARGS.index("--out") + 1])

# Blender Z-up, character faces -Y (= glTF +Z forward); character left = +X.
# name, head, tail, parent
SIDE_BONES = [
    ("Shoulder", (0.02, 0.0, 1.40), (0.17, 0.0, 1.41), "Chest"),
    ("UpperArm", (0.17, 0.0, 1.41), (0.45, 0.0, 1.41), "Shoulder"),
    ("LowerArm", (0.45, 0.0, 1.41), (0.69, 0.0, 1.41), "UpperArm"),
    ("Hand", (0.69, 0.0, 1.41), (0.79, 0.0, 1.41), "LowerArm"),
    ("UpperLeg", (0.09, 0.0, 0.93), (0.10, 0.0, 0.50), "Hips"),
    ("LowerLeg", (0.10, 0.0, 0.50), (0.10, 0.02, 0.085), "UpperLeg"),
    ("Foot", (0.10, 0.02, 0.085), (0.10, -0.10, 0.03), "LowerLeg"),
    ("Toe", (0.10, -0.10, 0.03), (0.10, -0.17, 0.025), "Foot"),
]
BONES = [
    ("Hips", (0.0, 0.0, 0.93), (0.0, 0.0, 1.04), None),
    ("Spine", (0.0, 0.0, 1.04), (0.0, 0.0, 1.21), "Hips"),
    ("Chest", (0.0, 0.0, 1.21), (0.0, 0.0, 1.40), "Spine"),
    ("Neck", (0.0, 0.0, 1.40), (0.0, 0.0, 1.50), "Chest"),
    ("Head", (0.0, 0.0, 1.50), (0.0, 0.0, 1.75), "Neck"),
]
for side, sx in (("L", 1.0), ("R", -1.0)):
    for name, h, t, parent in SIDE_BONES:
        par = parent if parent in ("Chest", "Hips") else f"{parent}.{side}"
        BONES.append((f"{name}.{side}", (h[0] * sx, h[1], h[2]),
                      (t[0] * sx, t[1], t[2]), par))
assert len(BONES) == 21

# Skin-modifier skeleton for the body: (key, position, radius_x, radius_y)
SKIN_VERTS = [
    ("pelvis", (0.0, 0.0, 0.96), 0.145, 0.10),
    ("waist", (0.0, 0.0, 1.10), 0.125, 0.085),
    ("chest", (0.0, 0.0, 1.30), 0.165, 0.105),
    ("neck0", (0.0, 0.0, 1.43), 0.055, 0.055),
    ("head0", (0.0, -0.005, 1.53), 0.07, 0.075),
    ("head1", (0.0, -0.01, 1.63), 0.092, 0.10),
    ("head2", (0.0, -0.005, 1.69), 0.075, 0.085),
]
SKIN_EDGES = [("pelvis", "waist"), ("waist", "chest"), ("chest", "neck0"),
              ("neck0", "head0"), ("head0", "head1"), ("head1", "head2")]
for side, sx in (("L", 1.0), ("R", -1.0)):
    s = side
    SKIN_VERTS += [
        (f"sho{s}", (0.17 * sx, 0.0, 1.39), 0.05, 0.05),
        (f"elb{s}", (0.45 * sx, 0.0, 1.41), 0.037, 0.037),
        (f"wri{s}", (0.68 * sx, 0.0, 1.41), 0.028, 0.03),
        (f"hnd{s}", (0.77 * sx, 0.0, 1.41), 0.022, 0.04),
        (f"hip{s}", (0.09 * sx, 0.0, 0.90), 0.075, 0.075),
        (f"thi{s}", (0.095 * sx, 0.0, 0.70), 0.062, 0.062),
        (f"kne{s}", (0.10 * sx, 0.0, 0.50), 0.047, 0.047),
        (f"cal{s}", (0.10 * sx, 0.01, 0.33), 0.048, 0.05),
        (f"ank{s}", (0.10 * sx, 0.02, 0.085), 0.032, 0.034),
        (f"hee{s}", (0.10 * sx, 0.035, 0.035), 0.03, 0.03),
        (f"toe{s}", (0.10 * sx, -0.15, 0.03), 0.035, 0.025),
    ]
    SKIN_EDGES += [("neck0", f"sho{s}"), (f"sho{s}", f"elb{s}"),
                   (f"elb{s}", f"wri{s}"), (f"wri{s}", f"hnd{s}"),
                   ("pelvis", f"hip{s}"), (f"hip{s}", f"thi{s}"),
                   (f"thi{s}", f"kne{s}"), (f"kne{s}", f"cal{s}"),
                   (f"cal{s}", f"ank{s}"), (f"ank{s}", f"hee{s}"),
                   (f"ank{s}", f"toe{s}")]


def build_body():
    keys = [k for k, *_ in SKIN_VERTS]
    # chunkier than real proportions so the 0.5 m board piece reads at 720p
    thick = {"head0": 1.05, "head1": 1.12, "head2": 1.12}
    me = bpy.data.meshes.new("StandinBody")
    me.from_pydata([v[1] for v in SKIN_VERTS],
                   [(keys.index(a), keys.index(b)) for a, b in SKIN_EDGES], [])
    ob = bpy.data.objects.new("StandinBody", me)
    bpy.context.scene.collection.objects.link(ob)
    mod = ob.modifiers.new("skin", "SKIN")
    mod.use_smooth_shade = True
    skin = me.skin_vertices[0].data
    for i, (_k, _p, rx, ry) in enumerate(SKIN_VERTS):
        kf = thick.get(SKIN_VERTS[i][0], 1.22)
        skin[i].radius = (rx * kf, ry * kf)
        skin[i].use_root = (i == 0)
    sub = ob.modifiers.new("sub", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    dg = bpy.context.evaluated_depsgraph_get()
    baked = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = baked
    bpy.data.meshes.remove(old)
    baked.name = "StandinBody"
    for p in baked.polygons:
        p.use_smooth = True
    # normalise height to 1.75 m (feet on z=0)
    zs = [v.co.z for v in baked.vertices]
    zmin, zmax = min(zs), max(zs)
    k = 1.75 / (zmax - zmin)
    for v in baked.vertices:
        v.co.z = (v.co.z - zmin) * k
        v.co.x *= k
        v.co.y *= k
    return ob, k, zmin


def build_armature(k, zmin):
    arm = bpy.data.armatures.new("StandinRig")
    rig = bpy.data.objects.new("StandinRig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, h, t, parent in BONES:
        eb = arm.edit_bones.new(name)
        eb.head = Vector(((h[0]) * k, h[1] * k, (h[2] - zmin) * k))
        eb.tail = Vector(((t[0]) * k, t[1] * k, (t[2] - zmin) * k))
        eb.roll = 0.0
    for name, _h, _t, parent in BONES:
        if parent:
            eb = arm.edit_bones[name]
            eb.parent = arm.edit_bones[parent]
            eb.use_connect = (eb.head - eb.parent.tail).length < 1e-4
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-12)))
    return (a + ab * t - p).length


def skin_weights(body, rig):
    """Distance-based skinning (deterministic; no bone-heat failure mode)."""
    bones = [(b.name, b.head_local.copy(), b.tail_local.copy()) for b in rig.data.bones]
    groups = {n: body.vertex_groups.new(name=n) for n, _a, _b in bones}
    for v in body.data.vertices:
        d = sorted(((seg_dist(v.co, a, b), n) for n, a, b in bones))
        near = [(dd, n) for dd, n in d[:3] if dd <= d[0][0] * 1.35 + 0.004]
        ws = [(1.0 / (dd + 0.01) ** 4, n) for dd, n in near]
        tot = sum(w for w, _ in ws)
        for w, n in ws:
            groups[n].add([v.index], w / tot, "REPLACE")
    body.parent = rig
    m = body.modifiers.new("rig", "ARMATURE")
    m.object = rig


def pose_dirs(rig, dirs, hips_offset=(0.0, 0.0, 0.0), hips_rot=None):
    """Set a pose by armature-space bone directions (parents first)."""
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    bpy.context.view_layer.update()
    hips = rig.pose.bones["Hips"]
    if hips_rot is not None:
        hips.rotation_quaternion = hips_rot
    hips.location = (0, 0, 0)
    bpy.context.view_layer.update()
    # hips location in bone-local space: convert an armature-space offset
    rest = rig.data.bones["Hips"].matrix_local.to_3x3()
    hips.location = rest.inverted() @ Vector(hips_offset)
    bpy.context.view_layer.update()
    for name, _h, _t, _p in BONES:
        if name not in dirs:
            continue
        pb = rig.pose.bones[name]
        cur = pb.matrix.copy()
        cur_dir = cur.to_3x3().col[1].normalized()
        q = cur_dir.rotation_difference(Vector(dirs[name]).normalized())
        new = Matrix.Translation(cur.translation) @ (q.to_matrix().to_4x4() @ Matrix(cur.to_3x3()).to_4x4())
        pb.matrix = new
        bpy.context.view_layer.update()


def key_all(rig, frame):
    for pb in rig.pose.bones:
        pb.keyframe_insert("rotation_quaternion", frame=frame)
        pb.keyframe_insert("location", frame=frame)


def mirror(d):
    return (-d[0], d[1], d[2])


def sym(dirs_l):
    out = {}
    for n, d in dirs_l.items():
        if n.endswith(".L"):
            out[n] = d
            out[n[:-2] + ".R"] = mirror(d)
        else:
            out[n] = d
    return out


def new_action(rig, name):
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = act
    return act


def stash(rig, act):
    tr = rig.animation_data.nla_tracks.new()
    tr.name = act.name
    tr.strips.new(act.name, 1, act)
    tr.mute = True
    rig.animation_data.action = None


def leg_dirs(side, thigh_fwd, knee_bend, spread=0.02):
    """thigh_fwd: radians the thigh swings forward (+) / back (-);
    knee_bend: radians the shin folds back relative to the thigh."""
    sx = 1.0 if side == "L" else -1.0
    th = Vector((spread * sx, -math.sin(thigh_fwd), -math.cos(thigh_fwd)))
    a = thigh_fwd - knee_bend
    sh = Vector((0.0, -math.sin(a), -math.cos(a)))
    foot = Vector((0.0, -1.0, -0.45 + 0.35 * max(0.0, -a)))
    return {f"UpperLeg.{side}": th, f"LowerLeg.{side}": sh,
            f"Foot.{side}": foot, f"Toe.{side}": Vector((0.0, -1.0, -0.05))}


def arm_dirs(side, swing_fwd, elbow, out=0.16):
    sx = 1.0 if side == "L" else -1.0
    up = Vector((out * sx, -math.sin(swing_fwd), -math.cos(swing_fwd)))
    b = swing_fwd + elbow
    lo = Vector((out * 0.5 * sx, -math.sin(b), -math.cos(b)))
    return {f"UpperArm.{side}": up, f"LowerArm.{side}": lo, f"Hand.{side}": lo}


def make_actions(rig):
    # 1) T-pose (= rest), 1 frame.
    act = new_action(rig, "TPose_Bind")
    pose_dirs(rig, {})
    key_all(rig, 1)
    stash(rig, act)

    # 2) Idle stand: arms down, soft knees, slight weight shift, breathing.
    act = new_action(rig, "Idle_Stand_Breathe")
    for f in (1, 21, 41, 61):
        ph = math.sin((f - 1) / 60.0 * 2 * math.pi)
        d = {}
        d.update(arm_dirs("L", 0.06 + 0.01 * ph, 0.22))
        d.update(arm_dirs("R", 0.03 + 0.01 * ph, 0.18))
        d.update(leg_dirs("L", 0.03, 0.06, 0.03))
        d.update(leg_dirs("R", -0.02, 0.03, 0.05))
        d["Chest"] = (0.0, -0.03 - 0.01 * ph, 1.0)
        d["Neck"] = (0.0, -0.10, 1.0)
        d["Head"] = (0.02, -0.06, 1.0)
        pose_dirs(rig, d, hips_offset=(0.012, 0.0, -0.012 + 0.002 * ph))
        key_all(rig, f)
    stash(rig, act)

    # 3) Run cycle (20 frames).
    act = new_action(rig, "Run_Cycle")
    for f in range(1, 22, 2):
        t = (f - 1) / 20.0 * 2 * math.pi
        s = math.sin(t)
        d = {}
        d.update(leg_dirs("L", 0.55 * s, 0.35 + 0.65 * max(0.0, -s)))
        d.update(leg_dirs("R", -0.55 * s, 0.35 + 0.65 * max(0.0, s)))
        d.update(arm_dirs("L", -0.6 * s, 1.3, 0.12))
        d.update(arm_dirs("R", 0.6 * s, 1.3, 0.12))
        d["Spine"] = (0.0, -0.18, 1.0)
        d["Chest"] = (0.0, -0.22, 1.0)
        d["Head"] = (0.0, -0.05, 1.0)
        pose_dirs(rig, d, hips_offset=(0.0, -0.02, -0.05 + 0.03 * abs(math.cos(t))))
        key_all(rig, f)
    stash(rig, act)

    # 4) Kick (right foot), 30 frames.
    act = new_action(rig, "Kick_Shot_R")
    keys = [(1, -0.1, 0.2), (10, -0.9, 1.5), (16, 0.9, 0.1), (22, 1.2, 0.2), (30, 0.2, 0.3)]
    for f, thigh, knee in keys:
        d = {}
        d.update(leg_dirs("R", thigh, knee))
        d.update(leg_dirs("L", 0.15, 0.25, 0.05))
        d.update(arm_dirs("L", 0.3, 0.6, 0.7))
        d.update(arm_dirs("R", -0.2, 0.5, 0.5))
        d["Chest"] = (0.0, 0.06, 1.0)
        pose_dirs(rig, d, hips_offset=(0.02, 0.0, -0.04))
        key_all(rig, f)
    stash(rig, act)

    # 5) Celebrate, arms up (tall, narrow: a trap for a naive "narrow pose" pick).
    act = new_action(rig, "Celebrate_ArmsUp")
    for f in (1, 15, 30):
        w = 0.05 * math.sin(f / 30.0 * 2 * math.pi)
        d = {}
        d.update(sym({"UpperArm.L": (0.35, 0.0, 1.0), "LowerArm.L": (0.2 + w, -0.05, 1.0),
                      "Hand.L": (0.2, -0.05, 1.0)}))
        d.update(leg_dirs("L", 0.0, 0.05, 0.05))
        d.update(leg_dirs("R", 0.0, 0.05, 0.05))
        pose_dirs(rig, d)
        key_all(rig, f)
    stash(rig, act)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body, k, zmin = build_body()
    rig = build_armature(k, zmin)
    skin_weights(body, rig)
    mat = bpy.data.materials.new("Standin_Grey")
    mat.diffuse_color = (0.6, 0.6, 0.6, 1.0)
    body.data.materials.append(mat)
    make_actions(rig)
    pose_dirs(rig, {})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    for o in bpy.context.scene.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=OUT, export_format="GLB", export_yup=True,
        export_animations=True, export_animation_mode="ACTIONS",
        export_skins=True, export_apply=False)
    print(f"[standin] wrote {OUT}  bones={len(rig.data.bones)} "
          f"verts={len(body.data.vertices)} actions={len(bpy.data.actions)}")


main()
