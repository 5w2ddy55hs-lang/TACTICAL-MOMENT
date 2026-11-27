"""TACTICAL MOMENT - 3D tactics board + player figures (look test).

Builds the whole scene from nothing (re-runnable): floating board with a
pitch texture drawn with numpy, 22 single-colour figures baked from the rigged
player GLB in a natural standing pose, ball, goals, a 360-frame build-up
(CB -> CM -> right winger, dribble, cross, striker shot) and the camera
(top-down -> ~2 s orbit to an oblique view -> slow drift following the ball).
Cycles CPU only.

Run:
  blender -b -P build_board3d.py -- [options]
  python build_board3d.py [options]                 # bpy module (5.2.x)

Options:
  --glb PATH        player GLB (default: the brief's TM_H31_Player_Rigged.glb,
                    looked up relative to this folder; if it is missing the
                    stand-in standin/TM_STANDIN_Player_Rigged.glb is used)
  --action NAME     force the GLB action used for the standing pose
  --pose-frame F    force the frame of that action
  --render LIST     comma list of frames to render, e.g. 1,100,215
  --samples N       Cycles samples (default 192)
  --pct N           resolution percentage (default 100 = 1280x720)
  --preview         quick look: 40% size, 24 samples, files *_preview.png
  --no-save         do not write the .blend
  --retex           redraw the pitch texture even if it exists
"""
import json
import math
import os
import sys
import time

import bpy  # noqa: I001  (bpy first: bmesh/mathutils come with it in bpy-module mode)
import bmesh
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
# opus_user -> board3d_proto -> methodlabo -> channel -> pr -> tactical-moment
WORKSPACE_TM = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
BRIEF_GLB = os.path.join(WORKSPACE_TM, "3d-match-review-20261119", "motion_trial",
                         "motion", "delivery", "TM_H31_Player_Rigged.glb")
STANDIN_GLB = os.path.join(HERE, "standin", "TM_STANDIN_Player_Rigged.glb")
TEX_PATH = os.path.join(HERE, "textures", "pitch_1to10.png")
BLEND_PATH = os.path.join(HERE, "board3d.blend")
RENDER_DIR = os.path.join(HERE, "renders")
LOG_PATH = os.path.join(HERE, "logs", "build_log.json")

# ----------------------------------------------------------------- dimensions
BOARD_L, BOARD_W, BOARD_T = 11.0, 7.6, 0.22      # board (m); top face at z=0
PITCH_L, PITCH_W = 10.5, 6.8                      # 105 x 68 m at 1:10
N_STRIPES = 20
LINE_W = 0.028                                    # ~2x real line width, reads at 720p
FIG_H = 0.48                                      # figure body height
BASE_R, BASE_H = 0.10, 0.03                       # disc base
BALL_R = 0.034                                    # figure-scale ball (slightly enlarged)
HOLD_D = 0.16                                     # ball distance in front of holder
GOAL_W, GOAL_H, GOAL_D = 0.90, 0.30, 0.20         # board-game goals (between both scales)
FPS, FRAMES = 30, 360
GX = PITCH_L / 2                                  # goal line x (red attacks +x)

COLORS = {  # linear RGB, single colour per team
    "R": (0.50, 0.012, 0.020),   # deeper than "pure" red: AgX pushes reds towards orange
    "W": (0.78, 0.78, 0.76),
    "R_GK": (0.85, 0.62, 0.02),   # red side GK = yellow
    "W_GK": (0.03, 0.40, 0.10),   # white side GK = green
}


def script_args():
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1:]
    if os.path.basename(sys.argv[0]).lower().startswith("blender"):
        return []
    return sys.argv[1:]


def parse_args():
    a = script_args()
    opt = {"glb": None, "action": None, "pose_frame": None, "render": [],
           "samples": 192, "pct": 100, "preview": False, "save": True, "retex": False}
    i = 0
    while i < len(a):
        k = a[i]
        if k == "--glb":
            opt["glb"] = os.path.abspath(a[i + 1]); i += 1
        elif k == "--action":
            opt["action"] = a[i + 1]; i += 1
        elif k == "--pose-frame":
            opt["pose_frame"] = float(a[i + 1]); i += 1
        elif k == "--render":
            opt["render"] = [int(x) for x in a[i + 1].split(",") if x.strip()]; i += 1
        elif k == "--samples":
            opt["samples"] = int(a[i + 1]); i += 1
        elif k == "--pct":
            opt["pct"] = int(a[i + 1]); i += 1
        elif k == "--preview":
            opt["preview"] = True
        elif k == "--no-save":
            opt["save"] = False
        elif k == "--retex":
            opt["retex"] = True
        else:
            raise SystemExit(f"unknown option {k}")
        i += 1
    return opt


LOG = {"warnings": []}


def warn(msg):
    print("[board3d] WARNING:", msg)
    LOG["warnings"].append(msg)


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# ============================================================ pitch texture
def write_png_rgb(path, rgb):
    """Minimal PNG writer (stdlib zlib + 'Up' row filter): small files, no Pillow."""
    import struct
    import zlib

    import numpy as np
    h, w, _ = rgb.shape
    up = rgb.astype(np.int16)
    up[1:] -= rgb[:-1].astype(np.int16)
    rows = np.concatenate([np.full((h, 1), 2, np.uint8),
                           (up % 256).astype(np.uint8).reshape(h, w * 3)], axis=1)
    rows[0, 0] = 0          # first row unfiltered (up[0] is the raw row)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n")
        fh.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        fh.write(chunk(b"IDAT", zlib.compress(rows.tobytes(), 9)))
        fh.write(chunk(b"IEND", b""))


def make_pitch_texture(path, ppm=300):
    """Stripes + white lines drawn with numpy distance fields (analytic anti-aliasing).
    No Pillow needed, so it also runs inside Blender's bundled Python."""
    import numpy as np

    W, H = int(BOARD_L * ppm), int(BOARD_W * ppm)
    xs = ((np.arange(W) + 0.5) / ppm - BOARD_L / 2).astype(np.float32)
    ys = (BOARD_W / 2 - (np.arange(H) + 0.5) / ppm).astype(np.float32)   # row 0 = +y edge
    X, Y = np.meshgrid(xs, ys)
    inside = (np.abs(X) <= PITCH_L / 2) & (np.abs(Y) <= PITCH_W / 2)
    band = np.floor((X + PITCH_L / 2) / (PITCH_L / N_STRIPES)).astype(np.int32) % 2 == 0
    light = np.array([86, 146, 62], np.float32)
    dark = np.array([70, 127, 50], np.float32)
    margin = np.array([54, 102, 42], np.float32)
    img = np.where(band[..., None], light, dark)
    img = np.where(inside[..., None], img, margin)
    # mowing/felt variation: smooth low-frequency blotches + fine grain
    rng = np.random.default_rng(7)
    g = rng.random((38, 55)).astype(np.float32)
    gy = np.linspace(0, g.shape[0] - 1, H, dtype=np.float32)
    gx = np.linspace(0, g.shape[1] - 1, W, dtype=np.float32)
    y0 = np.floor(gy).astype(int); x0 = np.floor(gx).astype(int)
    y1 = np.minimum(y0 + 1, g.shape[0] - 1); x1 = np.minimum(x0 + 1, g.shape[1] - 1)
    ty = (gy - y0)[:, None]; tx = (gx - x0)[None, :]
    ty = ty * ty * (3 - 2 * ty); tx = tx * tx * (3 - 2 * tx)
    low = (g[y0][:, x0] * (1 - tx) + g[y0][:, x1] * tx) * (1 - ty) + \
          (g[y1][:, x0] * (1 - tx) + g[y1][:, x1] * tx) * ty
    low = (low - 0.5) * 4.5            # micro grain comes from the shader's felt bump
    img = img + low[..., None] * np.array([0.8, 1.0, 0.7], np.float32)

    hw = LINE_W / 2
    cover = np.zeros((H, W), np.float32)

    def add(dist):  # dist: metres from the line centre-band edge (<0 inside)
        np.maximum(cover, np.clip(0.5 - dist * ppm, 0.0, 1.0), out=cover)

    def seg(xa, ya, xb, yb):  # axis-aligned, square caps
        dx = np.maximum(np.maximum(min(xa, xb) - X, X - max(xa, xb)), 0.0)
        dy = np.maximum(np.maximum(min(ya, yb) - Y, Y - max(ya, yb)), 0.0)
        add(np.maximum(dx, dy) - hw)

    def rect(xa, ya, xb, yb):
        seg(xa, ya, xb, ya); seg(xb, ya, xb, yb); seg(xb, yb, xa, yb); seg(xa, yb, xa, ya)

    def ring(cx, cy, r, keep=None):
        d = np.abs(np.hypot(X - cx, Y - cy) - r) - hw
        if keep is not None:
            d = np.where(keep, d, 1.0)
        add(d)

    def spot(cx, cy, r=0.022):
        add(np.hypot(X - cx, Y - cy) - r)

    L2, W2 = PITCH_L / 2, PITCH_W / 2
    rect(-L2, -W2, L2, W2)
    seg(0, -W2, 0, W2)
    ring(0, 0, 0.915)
    spot(0, 0)
    for s in (-1, 1):
        gx = s * L2
        rect(gx, -2.016, gx - s * 1.65, 2.016)       # penalty area 16.5 x 40.32 m
        rect(gx, -0.916, gx - s * 0.55, 0.916)       # goal area 5.5 x 18.32 m
        spot(gx - s * 1.10, 0)                       # penalty spot 11 m
        box = gx - s * 1.65
        ring(gx - s * 1.10, 0, 0.915, keep=(s * (box - X) > 0))   # arc outside the box
    for cx, cy in ((-L2, W2), (L2, W2), (L2, -W2), (-L2, -W2)):
        ring(cx, cy, 0.1, keep=inside)               # corner arcs (1 m)

    line_col = np.array([236, 238, 230], np.float32)
    out = img * (1 - cover[..., None]) + line_col * cover[..., None]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_png_rgb(path, np.clip(np.rint(out), 0, 255).astype(np.uint8))   # row 0 = top
    return W, H


# ================================================================ materials
def node_mat(name):
    mat = bpy.data.materials.new(name)
    if bpy.app.version < (5, 0, 0):
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) \
            or nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat, nt, bsdf


def set_in(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def mat_pitch():
    mat, nt, bsdf = node_mat("M_PitchTop")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0.0)
    mp.inputs["Scale"].default_value = (1 / BOARD_L, 1 / BOARD_W, 1.0)
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = bpy.data.images.load(TEX_PATH, check_existing=True)
    img.extension = "EXTEND"
    img.interpolation = "Cubic"
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], img.inputs["Vector"])
    nt.links.new(img.outputs["Color"], bsdf.inputs["Base Color"])
    set_in(bsdf, "Roughness", 0.82)
    set_in(bsdf, "Specular IOR Level", 0.25)
    # felt-like micro bump
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 900.0
    nz.inputs["Detail"].default_value = 2.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.0006
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_flat(name, col, rough=0.5, coat=0.0, metallic=0.0):
    mat, nt, bsdf = node_mat(name)
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    set_in(bsdf, "Roughness", rough)
    set_in(bsdf, "Metallic", metallic)
    set_in(bsdf, "Coat Weight", coat)
    mat.diffuse_color = (*col, 1.0)
    return mat


def mat_object_color(name, scale=1.0, rough=0.38, coat=0.25):
    """Single colour per object via Object Info > Color (obj.color)."""
    mat, nt, bsdf = node_mat(name)
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    if scale != 1.0:
        vm = nt.nodes.new("ShaderNodeVectorMath")
        vm.operation = "SCALE"
        vm.inputs["Scale"].default_value = scale
        nt.links.new(oi.outputs["Color"], vm.inputs[0])
        nt.links.new(vm.outputs["Vector"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(oi.outputs["Color"], bsdf.inputs["Base Color"])
    set_in(bsdf, "Roughness", rough)
    set_in(bsdf, "Coat Weight", coat)
    set_in(bsdf, "Coat Roughness", 0.15)
    return mat


def mat_ball():
    mat, nt, bsdf = node_mat("M_Ball")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 55.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    lt = nt.nodes.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = 0.035
    nt.links.new(vor.outputs["Distance"], lt.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY_ADD"
    mul.inputs[1].default_value = -0.45
    mul.inputs[2].default_value = 0.88
    nt.links.new(lt.outputs[0], mul.inputs[0])
    nt.links.new(mul.outputs[0], bsdf.inputs["Base Color"])
    set_in(bsdf, "Roughness", 0.32)
    set_in(bsdf, "Coat Weight", 0.3)
    return mat


# =================================================================== scene
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "Board3D"
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, FRAMES
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    return sc


def new_collection(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def link(obj, col):
    col.objects.link(obj)
    return obj


def build_board(col):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= BOARD_L
        v.co.y *= BOARD_W
        v.co.z = (v.co.z - 0.5) * BOARD_T          # top at z=0
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.018, segments=4, affect="EDGES",
                    profile=0.5)
    me = bpy.data.meshes.new("Board")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_pitch())
    me.materials.append(mat_flat("M_BoardSide", (0.075, 0.042, 0.024), rough=0.38, coat=0.5))
    for p in me.polygons:
        p.material_index = 0 if p.normal.z > 0.999 else 1
        p.use_smooth = max(abs(p.normal.x), abs(p.normal.y), abs(p.normal.z)) < 0.999
    return link(bpy.data.objects.new("Board", me), col)


def build_goal(col, side):
    """side=+1: white's goal at x=+GX (red attacks it)."""
    post = mat_flat("M_GoalPost", (0.85, 0.85, 0.83), rough=0.3)
    netm = mat_flat("M_GoalNet", (0.75, 0.75, 0.75), rough=0.7)
    objs = []
    r = 0.011
    x0 = side * GX
    x1 = side * (GX + GOAL_D)

    def cyl(name, a, b, rad):
        a, b = Vector(a), Vector(b)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=rad, radius2=rad,
                              depth=(b - a).length)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(post)
        ob = bpy.data.objects.new(name, me)
        ob.matrix_world = Matrix.Translation((a + b) / 2) @ \
            (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4()
        return link(ob, col)

    hw = GOAL_W / 2
    objs.append(cyl(f"Goal{side:+d}_PostA", (x0, -hw, 0), (x0, -hw, GOAL_H + r), r))
    objs.append(cyl(f"Goal{side:+d}_PostB", (x0, hw, 0), (x0, hw, GOAL_H + r), r))
    objs.append(cyl(f"Goal{side:+d}_Bar", (x0, -hw - r, GOAL_H), (x0, hw + r, GOAL_H), r))
    for y in (-hw, hw):
        objs.append(cyl(f"Goal{side:+d}_Stay{y:+.1f}", (x0, y, GOAL_H), (x1, y, GOAL_H * 0.75), r * 0.5))
        objs.append(cyl(f"Goal{side:+d}_Base{y:+.1f}", (x0, y, 0.004), (x1, y, 0.004), r * 0.5))
    objs.append(cyl(f"Goal{side:+d}_Back", (x1, -hw, 0.004), (x1, hw, 0.004), r * 0.5))
    # net: grid panels + wireframe
    bm = bmesh.new()

    def panel(p00, p10, p01, p11, nu, nv):  # bilinear grid
        p00, p10, p01, p11 = map(Vector, (p00, p10, p01, p11))
        vs = [[bm.verts.new((p00.lerp(p10, i / nu)).lerp(p01.lerp(p11, i / nu), j / nv))
               for i in range(nu + 1)] for j in range(nv + 1)]
        for j in range(nv):
            for i in range(nu):
                bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))

    m = 0.03
    nu = int(GOAL_W / m)
    hb = GOAL_H * 0.75
    panel((x1, -hw, 0), (x1, hw, 0), (x1, -hw, hb), (x1, hw, hb), nu, int(hb / m))
    panel((x0, -hw, GOAL_H), (x0, hw, GOAL_H), (x1, -hw, hb), (x1, hw, hb), nu, int(GOAL_D / m))
    for y in (-hw, hw):
        panel((x0, y, 0), (x1, y, 0), (x0, y, GOAL_H), (x1, y, hb), int(GOAL_D / m), int(GOAL_H / m))
    me = bpy.data.meshes.new(f"Goal{side:+d}_Net")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(netm)
    ob = link(bpy.data.objects.new(f"Goal{side:+d}_Net", me), col)
    wf = ob.modifiers.new("wire", "WIREFRAME")
    wf.thickness = 0.003
    wf.use_replace = True
    return objs + [ob]


# ======================================================= player figure bake
def import_glb(path):
    before_obj = set(bpy.data.objects)
    before_act = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=path)
    objs = [o for o in bpy.data.objects if o not in before_obj]
    acts = [a for a in bpy.data.actions if a not in before_act]
    rigs = [o for o in objs if o.type == "ARMATURE"]
    if not rigs:
        raise SystemExit(f"no armature in {path}")
    rig = rigs[0]
    meshes = [o for o in objs if o.type == "MESH" and any(
        m.type == "ARMATURE" and m.object == rig for m in o.modifiers)]
    if not meshes:
        meshes = [o for o in objs if o.type == "MESH"]
    return objs, rig, meshes, acts


def assign_action(rig, act):
    ad = rig.animation_data or rig.animation_data_create()
    for t in ad.nla_tracks:
        t.mute = True
    ad.action = act
    if act is None:
        return
    try:
        slot = ad.action_slot
        if slot is None or getattr(slot, "target_id_type", "OBJECT") != "OBJECT":
            cands = [s for s in act.slots if s.target_id_type == "OBJECT"]
            if cands:
                ad.action_slot = cands[0]
    except AttributeError:
        pass


def posed_points(meshes):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in meshes:
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        mw = oe.matrix_world
        step = max(1, len(me.vertices) // 1500)
        pts += [mw @ me.vertices[i].co for i in range(0, len(me.vertices), step)]
        oe.to_mesh_clear()
    return pts


def pose_metrics(meshes, rig_root_name=None):
    pts = posed_points(meshes)
    xs = [p.x for p in pts]; ys = [p.y for p in pts]; zs = [p.z for p in pts]
    h = max(zs) - min(zs)
    spread = max(max(xs) - min(xs), max(ys) - min(ys))
    return {"h": h, "spread": spread, "pts": pts}


NAME_GOOD = ("idle", "stand", "ready", "neutral", "breath", "wait", "relax", "calm")
NAME_BAD = ("tpose", "t-pose", "t_pose", "bind", "apose", "a-pose", "rest", "run", "walk",
            "jog", "sprint", "kick", "shot", "shoot", "pass", "jump", "head", "tackle",
            "dive", "fall", "celeb", "throw", "slide", "turn", "trap", "save", "catch",
            "dribble", "strafe", "crouch", "sit", "lie", "injur", "fight", "push")


def pick_pose(rig, meshes, acts, force_action=None, force_frame=None):
    """Score every GLB action for a calm, grounded, arms-down standing pose."""
    assign_action(rig, None)
    for pb in rig.pose.bones:          # unassigning keeps the last pose: clear it
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)
    bpy.context.scene.frame_set(1)
    rest = pose_metrics(meshes)
    results = []
    for act in acts:
        if force_action and act.name != force_action:
            continue
        assign_action(rig, act)
        f0, f1 = act.frame_range
        frames = [f0 + (f1 - f0) * k for k in (0.0, 0.25, 0.5, 0.75, 1.0)]
        if force_frame is not None:
            frames = [force_frame]
        samples = []
        for f in frames:
            bpy.context.scene.frame_set(int(round(f)))
            m = pose_metrics(meshes)
            samples.append((f, m))
        # motion: mean point displacement between samples relative to height
        motion = 0.0
        if len(samples) > 1:
            base = samples[0][1]["pts"]
            for _f, m in samples[1:]:
                n = min(len(base), len(m["pts"]))
                motion = max(motion, sum((m["pts"][i] - base[i]).length for i in range(n)) / n)
            motion /= rest["h"]
        lname = act.name.lower()
        name_term = (-0.15 if any(k in lname for k in NAME_GOOD) else 0.0) + \
                    (0.30 if any(k in lname for k in NAME_BAD) else 0.0)
        best = None
        for f, m in samples:
            hr = m["h"] / rest["h"]
            score = m["spread"] / m["h"] + 2.0 * motion + name_term
            score += 3.0 * max(0.0, 0.90 - hr) + 3.0 * max(0.0, hr - 1.04)
            if best is None or score < best[0]:
                best = (score, f, m["spread"] / m["h"], hr)
        results.append({"action": act.name, "score": round(best[0], 4), "frame": best[1],
                        "spread_over_h": round(best[2], 3), "h_ratio": round(best[3], 3),
                        "motion": round(motion, 4), "name_term": name_term})
    if not results:
        raise SystemExit(f"action {force_action!r} not found; have: {[a.name for a in acts]}")
    results.sort(key=lambda r: r["score"])
    LOG["pose_candidates"] = results[:12]
    LOG["rest_spread_over_h"] = round(rest["spread"] / rest["h"], 3)
    ch = results[0]
    print(f"[board3d] pose: {ch['action']} @ {ch['frame']:.1f} (score {ch['score']}); "
          f"{len(results)} actions scored")
    return next(a for a in acts if a.name == ch["action"]), ch["frame"]


def bake_figure(glb, force_action=None, force_frame=None):
    objs, rig, meshes, acts = import_glb(glb)
    LOG["glb"] = {"path": glb, "bones": len(rig.data.bones), "actions": len(acts),
                  "meshes": [o.name for o in meshes]}
    act, frame = pick_pose(rig, meshes, acts, force_action, force_frame)
    assign_action(rig, act)
    bpy.context.scene.frame_set(int(round(frame)))
    dg = bpy.context.evaluated_depsgraph_get()

    # forward direction from the posed mesh: feet (toes) reach forward of the shins.
    # Snapped to the nearest axis when close; glTF convention (+Z -> Blender -Y) is the fallback.
    pts = posed_points(meshes)
    zs0 = [p.z for p in pts]
    z0, h0 = min(zs0), max(zs0) - min(zs0)
    feet = [p for p in pts if p.z < z0 + 0.04 * h0]
    shin = [p for p in pts if z0 + 0.10 * h0 < p.z < z0 + 0.22 * h0]
    fwd = Vector((0.0, -1.0, 0.0))
    if feet and shin:
        cf = sum((Vector((p.x, p.y, 0)) for p in feet), Vector()) / len(feet)
        cs = sum((Vector((p.x, p.y, 0)) for p in shin), Vector()) / len(shin)
        m = cf - cs
        if m.length > 0.01 * h0:
            m.normalize()
            ax = max((Vector(a) for a in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))),
                     key=lambda a: a.dot(m))
            fwd = ax if ax.dot(m) > math.cos(math.radians(25)) else m
        else:
            warn("could not read facing from the feet; assuming glTF forward (Blender -Y)")
    LOG["figure_forward_detected"] = [round(fwd.x, 3), round(fwd.y, 3)]

    bm = bmesh.new()
    for o in meshes:
        oe = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(oe, preserve_all_data_layers=False, depsgraph=dg)
        me.transform(oe.matrix_world)
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    # rotate so the figure faces +X (yaw 0), scale to FIG_H, feet centre at origin
    rot = Matrix.Rotation(-math.atan2(fwd.y, fwd.x), 4, "Z")
    bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
    zs = [v.co.z for v in bm.verts]
    zmin, zmax = min(zs), max(zs)
    k = FIG_H / (zmax - zmin)
    low = [v.co for v in bm.verts if v.co.z < zmin + 0.08 * (zmax - zmin)]
    cx = sum(c.x for c in low) / len(low)
    cy = sum(c.y for c in low) / len(low)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((0, 0, BASE_H)) @ Matrix.Scale(k, 4) @
                        Matrix.Translation((-cx, -cy, -zmin)), verts=bm.verts)
    for f in bm.faces:
        f.material_index = 0
        f.smooth = True
    LOG["figure_scale"] = round(k, 5)
    LOG["figure_tris"] = sum(len(f.verts) - 2 for f in bm.faces)

    # disc base (material slot 1)
    base = bmesh.new()
    bmesh.ops.create_cone(base, cap_ends=True, segments=64, radius1=BASE_R, radius2=BASE_R,
                          depth=BASE_H)
    bmesh.ops.translate(base, verts=base.verts, vec=(0, 0, BASE_H / 2))
    rim = [e for e in base.edges if all(abs(v.co.z - BASE_H) < 1e-6 for v in e.verts)
           or all(abs(v.co.z) < 1e-6 for v in e.verts)]
    bmesh.ops.bevel(base, geom=rim, offset=0.006, segments=3, affect="EDGES", profile=0.5)
    for f in base.faces:
        f.material_index = 1
        f.smooth = abs(f.normal.z) < 0.999
    tmp = bpy.data.meshes.new("tmp_base")
    base.to_mesh(tmp)
    base.free()
    bm.from_mesh(tmp)
    bpy.data.meshes.remove(tmp)

    fig = bpy.data.meshes.new("FigureMesh")
    bm.to_mesh(fig)
    bm.free()
    fig.materials.append(mat_object_color("M_FigureBody", rough=0.36, coat=0.3))
    fig.materials.append(mat_object_color("M_FigureBase", scale=0.42, rough=0.22, coat=0.6))

    LOG["pose"] = {"action": act.name if act else None, "frame": frame}
    # drop everything that came from the GLB (rig, skinned meshes, textures, actions)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    for a in acts:
        bpy.data.actions.remove(a)
    fig.use_fake_user = True          # keep the baked mesh through the purge
    bpy.data.orphans_purge(do_recursive=True)
    fig.use_fake_user = False
    return fig, LOG["pose"]["action"]


# ================================================================ animation
# Red attacks +x, red's right flank is -y. Waypoints: (frame, (x, y)) in board metres.
P = {
    # --- red 4-4-2
    "R_GK":  [(1, (-4.75, 0.0)), (60, (-4.70, -0.15)), (200, (-4.05, -0.10)), (360, (-3.90, 0.0))],
    "R_RB":  [(1, (-2.90, -2.50)), (90, (-2.20, -2.70)), (150, (-0.60, -2.90)), (215, (1.40, -3.05)),
              (280, (2.20, -2.95)), (360, (2.35, -2.85))],
    "R_RCB": [(1, (-3.55, -0.90)), (36, (-3.35, -0.85)), (70, (-3.05, -0.85)), (150, (-2.40, -0.90)),
              (260, (-1.70, -0.90)), (360, (-1.60, -0.90))],
    "R_LCB": [(1, (-3.55, 0.90)), (100, (-3.20, 0.85)), (240, (-1.80, 0.85)), (360, (-1.60, 0.80))],
    "R_LB":  [(1, (-2.90, 2.50)), (120, (-2.40, 2.50)), (240, (-0.90, 2.40)), (360, (-0.60, 2.30))],
    "R_RM":  [(1, (-1.00, -2.60)), (60, (-0.70, -2.65)), (84, (-0.30, -2.70)), (118, (0.55, -2.78)),
              (145, (1.55, -2.72)), (163, (2.15, -2.98)), (180, (2.85, -3.05)), (197, (3.50, -2.95)),
              (215, (3.75, -2.85)), (250, (3.85, -2.60)), (300, (4.20, -2.50)), (360, (4.35, -2.45))],
    "R_RCM": [(1, (-1.70, -0.55)), (30, (-1.80, -0.60)), (58, (-2.10, -0.72)), (84, (-1.95, -0.85)),
              (120, (-1.40, -0.95)), (180, (-0.20, -1.05)), (240, (1.40, -1.15)), (300, (2.05, -1.00)),
              (360, (2.15, -0.95))],
    "R_LCM": [(1, (-1.70, 0.75)), (100, (-1.20, 0.60)), (170, (-0.20, 0.50)), (240, (1.30, 0.40)),
              (360, (1.60, 0.30))],
    "R_LM":  [(1, (-1.00, 2.60)), (120, (0.30, 2.50)), (200, (2.20, 2.25)), (260, (2.80, 1.90)),
              (360, (2.90, 1.70))],
    "R_RS":  [(1, (0.30, -0.60)), (90, (0.50, -0.55)), (130, (1.30, -0.75)), (170, (2.30, -0.85)),
              (200, (3.35, -0.55)), (226, (4.10, 0.02)), (238, (4.30, 0.06)), (262, (4.15, -0.75)),
              (290, (4.45, -1.55)), (330, (4.70, -2.10)), (360, (4.72, -2.25))],
    "R_LS":  [(1, (0.10, 0.70)), (100, (0.40, 0.75)), (150, (1.60, 1.10)), (200, (3.40, 1.10)),
              (232, (4.55, 0.78)), (275, (4.05, 0.85)), (320, (3.95, 0.25)), (360, (4.15, -0.35))],
    # --- white 4-3-3 (white's left flank is -y)
    "W_GK":  [(1, (4.75, 0.0)), (120, (4.78, -0.05)), (195, (4.90, -0.22)), (222, (4.86, -0.08)),
              (230, (4.87, -0.05)), (242, (4.92, 0.12)), (360, (4.93, 0.13))],
    "W_LB":  [(1, (2.80, -2.20)), (118, (2.55, -2.35)), (150, (2.30, -2.55)), (165, (2.40, -2.70)),
              (185, (2.95, -2.62)), (205, (3.40, -2.45)), (250, (3.80, -2.10)), (360, (3.90, -2.00))],
    "W_LCB": [(1, (3.10, -0.75)), (120, (3.25, -0.80)), (190, (4.00, -0.70)), (226, (4.55, -0.45)),
              (250, (4.65, -0.35)), (360, (4.62, -0.42))],
    "W_RCB": [(1, (3.10, 0.75)), (120, (3.30, 0.60)), (200, (4.10, 0.55)), (232, (4.45, 0.45)),
              (360, (4.50, 0.40))],
    "W_RB":  [(1, (2.80, 2.20)), (120, (3.00, 1.90)), (220, (3.90, 1.40)), (360, (4.10, 1.30))],
    "W_LCM": [(1, (1.50, -1.20)), (90, (1.30, -1.40)), (140, (1.70, -1.80)), (200, (2.90, -1.70)),
              (240, (3.45, -1.40)), (360, (3.60, -1.30))],
    "W_CM":  [(1, (1.80, 0.0)), (120, (2.00, -0.30)), (200, (3.00, -0.45)), (240, (3.55, -0.20)),
              (360, (3.70, -0.20))],
    "W_RCM": [(1, (1.50, 1.20)), (150, (2.00, 0.75)), (230, (3.20, 0.55)), (360, (3.40, 0.60))],
    "W_LW":  [(1, (0.0, -2.00)), (60, (-0.40, -1.55)), (130, (0.0, -1.60)), (230, (1.00, -2.00)),
              (360, (1.30, -1.90))],
    "W_CF":  [(1, (-0.60, 0.0)), (45, (-1.90, 0.25)), (110, (-1.70, -0.15)), (220, (-0.60, -0.20)),
              (360, (-0.30, -0.10))],
    "W_RW":  [(1, (0.0, 2.00)), (70, (-0.50, 1.85)), (220, (0.30, 1.80)), (360, (0.50, 1.70))],
}
SHOT_TARGET = Vector((GX + 0.08, 0.30, 0.11))
# ball phases: hold/dribble (holder), pass (from, to, f0, f1, loft height), shot, net
BALL = [
    ("hold", "R_RCB", 1, 36),
    ("pass", "R_RCB", "R_RCM", 36, 58, 0.0),
    ("hold", "R_RCM", 58, 84),
    ("pass", "R_RCM", "R_RM", 84, 118, 0.22),
    ("dribble", "R_RM", 118, 197),
    ("pass", "R_RM", "R_RS", 197, 226, 0.55),
    ("shot", "R_RS", 226, 238),
    ("net", None, 238, FRAMES),
]
MARKERS = [(1, "red_GK_CB_buildup"), (36, "pass_CB>CM"), (84, "pass_CM>RW"),
           (118, "dribble_RW"), (197, "cross"), (226, "shot_ST"), (238, "goal")]


def hermite_path(wps):
    """Time-aware Catmull-Rom (C1). Equal neighbouring points = hold."""
    ts = [w[0] for w in wps]
    ps = [Vector(w[1]) for w in wps]
    n = len(ps)
    ms = []
    for i in range(n):
        if i == 0 or i == n - 1:
            ms.append(Vector((0, 0)))
        elif (ps[i] - ps[i - 1]).length < 1e-6 or (ps[i + 1] - ps[i]).length < 1e-6:
            ms.append(Vector((0, 0)))
        else:
            ms.append((ps[i + 1] - ps[i - 1]) / (ts[i + 1] - ts[i - 1]))

    def at(f):
        if f <= ts[0]:
            return ps[0].copy()
        if f >= ts[-1]:
            return ps[-1].copy()
        i = max(j for j in range(n - 1) if ts[j] <= f)
        dt = ts[i + 1] - ts[i]
        t = (f - ts[i]) / dt
        h00 = 2 * t ** 3 - 3 * t ** 2 + 1
        h10 = t ** 3 - 2 * t ** 2 + t
        h01 = -2 * t ** 3 + 3 * t ** 2
        h11 = t ** 3 - t ** 2
        return ps[i] * h00 + ms[i] * (h10 * dt) + ps[i + 1] * h01 + ms[i + 1] * (h11 * dt)
    return at


def unwrap_smooth(angles, alpha):
    out = [angles[0]]
    for a in angles[1:]:
        d = (a - out[-1] + math.pi) % (2 * math.pi) - math.pi
        out.append(out[-1] + d)
    fw = out[:]
    for i in range(1, len(fw)):
        fw[i] = fw[i - 1] + alpha * (fw[i] - fw[i - 1])
    bw = fw[:]
    for i in range(len(bw) - 2, -1, -1):
        bw[i] = bw[i + 1] + alpha * (bw[i] - bw[i + 1])
    return bw


def smooth_vecs(vs, alpha):
    fw = [v.copy() for v in vs]
    for i in range(1, len(fw)):
        fw[i] = fw[i - 1].lerp(fw[i], alpha)
    for i in range(len(fw) - 2, -1, -1):
        fw[i] = fw[i + 1].lerp(fw[i], alpha)
    return fw


def phase_at(f):
    for ph in BALL:
        f0, f1 = (ph[3], ph[4]) if ph[0] == "pass" else (ph[2], ph[3])
        if f0 <= f < f1 or (f == FRAMES and f1 == FRAMES):
            return ph
    return BALL[-1]


def simulate():
    frames = list(range(1, FRAMES + 1))
    paths = {k: hermite_path(v) for k, v in P.items()}
    pos = {k: [paths[k](f) for f in frames] for k in P}

    def ppos(name, f):
        return pos[name][min(max(int(f), 1), FRAMES) - 1]

    # provisional ball (no facing offset) for the look-at directions
    def ball_rough(f):
        ph = phase_at(f)
        if ph[0] in ("hold", "dribble"):
            return ppos(ph[1], f)
        if ph[0] == "pass":
            t = (f - ph[3]) / (ph[4] - ph[3])
            return ppos(ph[1], ph[3]).lerp(ppos(ph[2], ph[4]), t)
        if ph[0] == "shot":
            t = (f - ph[2]) / (ph[3] - ph[2])
            return ppos(ph[1], ph[2]).lerp(SHOT_TARGET.xy, t)
        return SHOT_TARGET.xy

    def holder_aim(name, f):
        """Where the ball holder looks: next pass receiver / shot target."""
        for ph in BALL:
            if ph[0] == "pass" and ph[1] == name and ph[3] >= f:
                return ppos(ph[2], ph[4])
            if ph[0] == "shot" and ph[1] == name and ph[2] >= f - 1:
                return SHOT_TARGET.xy
        return None

    yaw = {}
    for name in P:
        raw = []
        for f in frames:
            p = ppos(name, f)
            v = (ppos(name, f + 1) - ppos(name, f - 1)) * (FPS / 2)
            ph = phase_at(f)
            holder = ph[0] in ("hold", "dribble", "shot") and ph[1] == name
            if ph[0] == "pass" and ph[2] == name and f >= ph[4] - 2:
                holder = holder_aim(name, f) is not None
            b = ball_rough(f) - p
            if holder:
                aim = holder_aim(name, f)
                if ph[0] == "dribble" and v.length > 0.25 and (aim is None or f < ph[3] - 10):
                    d = v
                else:
                    d = (aim - p) if aim is not None else v
            else:
                w = max(0.0, min(0.85, (v.length - 0.15) / 0.6))
                bd = b.normalized() if b.length > 1e-6 else Vector((1, 0))
                vd = v.normalized() if v.length > 1e-6 else bd
                d = bd.lerp(vd, w)
            raw.append(math.atan2(d.y, d.x) if d.length > 1e-6 else (raw[-1] if raw else 0.0))
        yaw[name] = unwrap_smooth(raw, 0.22)

    # final ball
    ball = []
    for f in frames:
        ph = phase_at(f)

        def held(name, ff, extra=0.0):
            yv = yaw[name][min(max(int(ff), 1), FRAMES) - 1]
            return ppos(name, ff) + Vector((math.cos(yv), math.sin(yv))) * (HOLD_D + extra)

        if ph[0] == "hold":
            ball.append(held(ph[1], f).to_3d() + Vector((0, 0, BALL_R)))
        elif ph[0] == "dribble":
            k = (f - ph[2]) / 14.0
            touch = 0.07 * (0.5 - 0.5 * math.cos(2 * math.pi * k))
            ball.append(held(ph[1], f, touch).to_3d() + Vector((0, 0, BALL_R)))
        elif ph[0] == "pass":
            _k, a, b, f0, f1, h = ph
            t = (f - f0) / (f1 - f0)
            s = t * (1.35 - 0.35 * t) if h < 0.3 else t * (1.12 - 0.12 * t)
            p0, p1 = held(a, f0), held(b, f1)
            xy = p0.lerp(p1, s)
            ball.append(Vector((xy.x, xy.y, BALL_R + h * 4 * t * (1 - t))))
        elif ph[0] == "shot":
            t = (f - ph[2]) / (ph[3] - ph[2])
            p0 = held(ph[1], ph[2]).to_3d() + Vector((0, 0, BALL_R))
            q = p0.lerp(SHOT_TARGET, t)
            q.z += 0.05 * 4 * t * (1 - t)
            ball.append(q)
        else:  # in the net: carry on into the back netting, drop, settle
            t = f - ph[2]
            end = Vector((GX + GOAL_D - BALL_R - 0.005, SHOT_TARGET.y + 0.03, BALL_R))
            u = 1 - math.exp(-t / 3.0)
            q = SHOT_TARGET.lerp(end, u)
            q.z = BALL_R + (SHOT_TARGET.z - BALL_R) * max(0.0, 1 - t / 9.0) ** 2
            if 9 < t < 17:
                q.z += 0.018 * math.sin(math.pi * (t - 9) / 8)
            ball.append(q)

    # tilts: kicks (forward), GK dive (sideways towards the shot)
    tilt = {k: [None] * FRAMES for k in P}

    def add_tilt(name, f0, f_peak, f1, deg, dir_xy):
        for f in range(max(1, f0), min(FRAMES, f1) + 1):
            w = smoothstep(f0, f_peak, f) if f <= f_peak else 1 - smoothstep(f_peak, f1, f)
            tilt[name][f - 1] = (math.radians(deg) * w, dir_xy)

    for ph in BALL:
        if ph[0] == "pass":
            add_tilt(ph[1], ph[3] - 5, ph[3], ph[3] + 8, 7.0, None)
        if ph[0] == "shot":
            add_tilt(ph[1], ph[2] - 5, ph[2], ph[2] + 10, 11.0, None)
    add_tilt("W_GK", 230, 241, 300, 28.0, Vector((0.15, 1.0)).normalized())
    return frames, pos, yaw, ball, tilt


def qa_motion(frames, pos, ball):
    names = list(P)
    worst = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            d = min((pos[a][k] - pos[b][k]).length for k in range(FRAMES))
            if d < 2 * BASE_R + 0.03:
                k = min(range(FRAMES), key=lambda k: (pos[a][k] - pos[b][k]).length)
                worst.append({"pair": f"{a}-{b}", "min_dist": round(d, 3), "frame": k + 1})
    clear = []
    for k, f in enumerate(frames):
        ph = phase_at(f)
        if ph[0] not in ("pass", "shot", "net"):
            continue
        for n in names:
            if ph[0] == "pass" and n in (ph[1], ph[2]) and (f - ph[3] < 4 or ph[4] - f < 4):
                continue
            if ph[0] == "shot" and n == ph[1]:
                continue
            dxy = (ball[k].xy - pos[n][k]).length
            if dxy < BASE_R + BALL_R + 0.03 and ball[k].z < FIG_H + BASE_H:
                clear.append({"frame": f, "player": n, "dist_xy": round(dxy, 3),
                              "ball_z": round(ball[k].z, 3)})
    LOG["qa_figure_overlaps"] = worst
    LOG["qa_ball_through_figure"] = clear[:20]
    for w in worst:
        warn(f"figures close: {w}")
    if clear:
        warn(f"ball passes through/very near a figure on {len(clear)} frames (first: {clear[0]})")


def animate(figs, ball_ob, frames, pos, yaw, ball, tilt):
    for name, ob in figs.items():
        ob.rotation_mode = "QUATERNION"
        for k, f in enumerate(frames):
            p = pos[name][k]
            yv = yaw[name][k]
            q = Quaternion((0, 0, 1), yv)
            tl = tilt[name][k]
            if tl is not None and tl[0] > 1e-4:
                d = tl[1] if tl[1] is not None else Vector((math.cos(yv), math.sin(yv)))
                axis = Vector((-d.y, d.x, 0.0))
                q = Quaternion(axis, tl[0]) @ q
            ob.location = (p.x, p.y, 0.0)
            ob.rotation_quaternion = q
            ob.keyframe_insert("location", frame=f)
            ob.keyframe_insert("rotation_quaternion", frame=f)
    # ball: roll without slipping on the ground, keep spinning in the air
    ball_ob.rotation_mode = "QUATERNION"
    q = Quaternion()
    for k, f in enumerate(frames):
        if k > 0:
            dp = ball[k] - ball[k - 1]
            dxy = Vector((dp.x, dp.y, 0.0))
            if dxy.length > 1e-6:
                axis = Vector((-dxy.y, dxy.x, 0.0)).normalized()
                q = Quaternion(axis, dxy.length / BALL_R) @ q
        ball_ob.location = ball[k]
        ball_ob.rotation_quaternion = q
        ball_ob.keyframe_insert("location", frame=f)
        ball_ob.keyframe_insert("rotation_quaternion", frame=f)


# =================================================================== camera
def camera_track(frames, ball):
    bxy = smooth_vecs([Vector((b.x, b.y, 0.0)) for b in ball], 0.05)
    after_goal = Vector((3.95, -0.95, 0.10))     # goal mouth + celebrating striker
    out = []
    for k, f in enumerate(frames):
        w = smoothstep(24, 84, f)
        b = bxy[k]
        follow = Vector((min(b.x + 0.25, 4.3), max(-2.4, min(2.4, b.y + 0.10)), 0.10))
        follow = follow.lerp(after_goal, smoothstep(236, 300, f))
        T = Vector((0.0, 0.0, 0.0)).lerp(follow, w)
        if f <= 84:
            el = lerp(90.0, 40.0, w)
            az = lerp(-90.0, -128.0, w)
            d = lerp(20.0, 10.0, w)
        else:
            u = smoothstep(84, 215, f)
            v = smoothstep(215, FRAMES, f)
            el = lerp(lerp(40.0, 34.0, u), 31.0, v)
            az = lerp(lerp(-128.0, -114.0, u), -104.0, v)
            d = lerp(lerp(10.0, 8.2, u), 7.2, v)
        e, a = math.radians(el), math.radians(az)
        C = T + d * Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
        fwd = (T - C).normalized()
        r = Vector((-math.sin(a), math.cos(a), 0.0))
        u_ = (-fwd).cross(r)
        M = Matrix((r, u_, -fwd)).transposed().to_4x4()
        M.translation = C
        out.append((T, M, el, az, d))
    return out


def build_camera(frames, ball, col):
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 50.0
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 500.0            # scene is ~12 m; keep far plane generous
    cam = link(bpy.data.objects.new("Cam", cam_data), col)
    tgt = link(bpy.data.objects.new("CamTarget", None), col)
    tgt.empty_display_size = 0.2
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = tgt
    cam_data.dof.aperture_fstop = 3.2
    cam.rotation_mode = "XYZ"
    prev = None
    track = camera_track(frames, ball)
    for (T, M, _el, _az, _d), f in zip(track, frames):
        e = M.to_euler("XYZ", prev) if prev is not None else M.to_euler("XYZ")
        prev = e
        cam.location = M.translation
        cam.rotation_euler = e
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        tgt.location = T
        tgt.keyframe_insert("location", frame=f)
    bpy.context.scene.camera = cam
    LOG["camera"] = {str(f): {"el": round(track[f - 1][2], 1), "az": round(track[f - 1][3], 1),
                              "dist": round(track[f - 1][4], 2)} for f in (1, 24, 54, 84, 100, 215, 360)}
    return cam


# =================================================================== lights
def build_lights(col):
    def area(name, loc, target, energy, size, size_y=None, color=(1, 1, 1), shape="DISK"):
        ld = bpy.data.lights.new(name, "AREA")
        ld.shape = shape if size_y is None else "RECTANGLE"
        ld.size = size
        if size_y is not None:
            ld.size_y = size_y
        ld.energy = energy
        ld.color = color
        ob = link(bpy.data.objects.new(name, ld), col)
        ob.location = loc
        d = Vector(target) - Vector(loc)
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        return ob
    area("L_Key", (-3.5, -6.0, 9.0), (0.5, 0.0, 0.0), 2900, 6.0, color=(1.0, 0.95, 0.88))
    area("L_Top", (0.0, 0.0, 9.0), (0.0, 0.0, 0.0), 1000, 12.0, 8.0, color=(0.95, 0.97, 1.0))
    area("L_Rim", (8.0, 6.5, 2.6), (2.0, 0.0, 0.2), 1400, 3.0, color=(0.75, 0.85, 1.0))
    area("L_Side", (0.0, -9.0, -0.6), (0.0, -3.8, -0.11), 500, 10.0, 1.0, color=(1.0, 0.92, 0.82))
    area("L_Fill", (-8.0, 5.0, 3.5), (0.0, 0.0, 0.0), 350, 4.0, color=(0.85, 0.9, 1.0))
    world = bpy.data.worlds.new("World_Dark")
    if bpy.app.version < (5, 0, 0):
        world.use_nodes = True
    wnt = world.node_tree
    bg = next((n for n in wnt.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        out = next((n for n in wnt.nodes if n.type == "OUTPUT_WORLD"), None) \
            or wnt.nodes.new("ShaderNodeOutputWorld")
        bg = wnt.nodes.new("ShaderNodeBackground")
        wnt.links.new(bg.outputs[0], out.inputs["Surface"])
    bg.inputs["Color"].default_value = (0.0025, 0.0028, 0.0036, 1.0)
    bg.inputs["Strength"].default_value = 1.0
    bpy.context.scene.world = world


# =================================================================== render
def setup_render(sc, opt):
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = 24 if opt["preview"] else opt["samples"]
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 8
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 3
    cy.transmission_bounces = 4
    cy.transparent_max_bounces = 8
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    sc.render.resolution_percentage = 40 if opt["preview"] else opt["pct"]
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "AgX"
    for look in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Punchy", "Punchy"):
        try:
            sc.view_settings.look = look
            break
        except Exception:
            continue
    sc.view_settings.exposure = -0.2


RENDER_NAMES = {1: "top", 100: "oblique", 215: "climax"}


def render_frames(sc, frames, preview):
    times = {}
    os.makedirs(RENDER_DIR, exist_ok=True)
    for f in frames:
        sc.frame_set(f)
        tag = RENDER_NAMES.get(f, "frame")
        suffix = "_preview" if preview else ""
        sc.render.filepath = os.path.join(RENDER_DIR, f"board3d_f{f:03d}_{tag}{suffix}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        times[f] = round(time.time() - t0, 1)
        print(f"[board3d] rendered frame {f} in {times[f]} s -> {sc.render.filepath}")
    return times


# ===================================================================== main
def main():
    t_start = time.time()
    opt = parse_args()
    sc = reset_scene()
    glb = opt["glb"] or BRIEF_GLB
    if not os.path.exists(glb):
        warn(f"player GLB not found: {glb} -> using stand-in {STANDIN_GLB}")
        glb = STANDIN_GLB
        if not os.path.exists(glb):
            raise SystemExit("stand-in GLB missing: run make_standin_glb.py first")
    LOG["using_standin"] = os.path.abspath(glb) == os.path.abspath(STANDIN_GLB)

    if opt["retex"] or not os.path.exists(TEX_PATH):
        t0 = time.time()
        wh = make_pitch_texture(TEX_PATH)
        LOG["pitch_texture"] = {"path": os.path.relpath(TEX_PATH, HERE), "size": wh,
                                "seconds": round(time.time() - t0, 1)}

    col_board = new_collection("Board")
    col_figs = new_collection("Figures")
    col_cam = new_collection("Camera_Lights")

    fig_mesh, _act = bake_figure(glb, opt["action"], opt["pose_frame"])
    build_board(col_board)
    build_goal(col_board, +1)
    build_goal(col_board, -1)

    figs = {}
    for name in P:
        ob = link(bpy.data.objects.new(name, fig_mesh), col_figs)
        team = name[0]
        ob.color = (*COLORS[f"{team}_GK" if name.endswith("_GK") else team], 1.0)
        figs[name] = ob

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=BALL_R)
    me = bpy.data.meshes.new("Ball")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat_ball())
    ball_ob = link(bpy.data.objects.new("Ball", me), col_figs)

    frames, pos, yaw, ball, tilt = simulate()
    qa_motion(frames, pos, ball)
    animate(figs, ball_ob, frames, pos, yaw, ball, tilt)
    build_camera(frames, ball, col_cam)
    build_lights(col_cam)
    for f, label in MARKERS:
        sc.timeline_markers.new(label, frame=f)
    setup_render(sc, opt)
    sc.frame_set(1)

    if opt["save"]:
        bpy.context.preferences.filepaths.save_version = 0   # no board3d.blend1 backups
        bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH, relative_remap=True, compress=True)
        LOG["blend"] = os.path.relpath(BLEND_PATH, HERE)
        print(f"[board3d] saved {BLEND_PATH}")
    LOG["build_seconds"] = round(time.time() - t_start, 1)
    if opt["render"]:
        LOG["render_seconds"] = render_frames(sc, opt["render"], opt["preview"])
        LOG["render_settings"] = {"samples": sc.cycles.samples,
                                  "res": [sc.render.resolution_x * sc.render.resolution_percentage // 100,
                                          sc.render.resolution_y * sc.render.resolution_percentage // 100],
                                  "threads": sc.render.threads, "blender": bpy.app.version_string}
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH if not opt["preview"] else LOG_PATH.replace(".json", "_preview.json"), "w") as fh:
        json.dump(LOG, fh, indent=1, ensure_ascii=False)
    print(f"[board3d] done in {time.time() - t_start:.1f} s; warnings: {len(LOG['warnings'])}")


main()
