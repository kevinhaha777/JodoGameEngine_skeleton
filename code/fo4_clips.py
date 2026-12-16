"""Fallout 4's own clips on our skeleton (Blender): the clips fo4.json's `clips` names, read from the user's game
(`Fallout4 - Animations.ba2`, code/hkx.py), turned onto our bones and written as a .glb of clips on our rig, so
the engine plays them as it plays Quaternius' (none of it is kept here: it is built from the user's game).

    blender --background --python code/fo4_clips.py -- SKELETON.blend fo4.json SKELETON_DIR OUT.glb

A mod body's character is bound in the pose its mesh was made in, FO4's (code/bind_fo4.py): each joint's bind is
ours times its move from FO4's place (`<skeleton>.bind.json`, of the body `clips.bind` names). So each of our bones
is given the turn its FO4 bone makes from FO4's rest, from where our bone was in FO4's rest pose: in a frame,
W = D @ rot^-1 @ R, D the FO4 bone's turn from rest (in our axes), rot the bone's turn from FO4's rest to ours (its
move), R our bone's rest. Then the mesh moves as the game moves it, bone by bone; FO4's rest is the bind the mesh
was made in (the animation skeleton's rest is the body's bind). Our bones FO4 has none of follow their parent; the
twist joints the engine turns. The hips move as FO4's pelvis does under its root (in place), made our size (as
much less as our pelvis is lower than FO4's: the engine makes it each body's size again); how far a clip goes in
a play (FO4's root motion, made our size the same way) is the animation's extras `metres`, so the engine plays a
walk by the distance walked.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ba2  # noqa: E402
import hkx  # noqa: E402
from import_fo4 import full_map  # noqa: E402

CLIPS = "meshes/actors/character/animations/"
# FO4 (+Y forward, game units) to ours (-Y forward): a half turn about Z, as code/import_fo4.py
TURN = Matrix.Rotation(math.pi, 3, "Z")


def game_data(cfg):
    dirs = [os.environ["JODO_FO4"]] if os.environ.get("JODO_FO4") else []
    dirs += [os.path.expanduser(d) for d in cfg.get("game", [])]
    return next((d for d in dirs if os.path.isfile(os.path.join(d, "Fallout4 - Animations.ba2"))), None)


def fo4_bone(names, ours):
    """The FO4 animation bone that moves our bone: the first of its `from` the clips have (a `_skin` bone, a
    still child of one in the game's skeleton, by that one)."""
    low = {n.lower(): n for n in names}
    for n in ours.get("from", []):
        k = n.lower()
        if k in low:
            return low[k]
        if k.endswith("_skin") and k[:-5] in low:
            return low[k[:-5]]
    return None


def worlds(names, parents, locals_):
    """Each bone's place and turn (Vector, Matrix 3x3) under the skeleton's top, from (t, q xyzw) under parents."""
    out = [None] * len(names)

    def at(i):
        if out[i] is None:
            t, q = locals_[i]
            r = Quaternion((q[3], q[0], q[1], q[2])).to_matrix()
            if parents[i] < 0:
                out[i] = (Vector(t), r)
            else:
                pt, pr = at(parents[i])
                out[i] = (pt + pr @ Vector(t), pr @ r)
        return out[i]

    for i in range(len(names)):
        at(i)
    return out


def turn_of(m):
    """A 3x3 with each column made unit (a move's turn without its stretch)."""
    m = m.copy()
    for c in range(3):
        col = Vector((m[0][c], m[1][c], m[2][c])).normalized()
        for r in range(3):
            m[r][c] = col[r]
    return m


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    skeleton, cfg_path, skel_dir, out = argv[:4]
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    spec = cfg.get("clips") or {}
    data = game_data(cfg)
    bind_path = os.path.join(skel_dir, spec.get("bind", "") + ".bind.json")
    if not data or not os.path.exists(bind_path):
        print("skipped fo4_clips: %s" % ("no Fallout 4 Data folder" if not data else "no " + bind_path))
        return
    arc = ba2.Ba2(os.path.join(data, "Fallout4 - Animations.ba2"))
    names, parents, ref = hkx.skeleton(hkx.Pack(arc.read("meshes/actors/character/characterassets/skeleton.hkx")))
    index = {n: i for i, n in enumerate(names)}
    rest_w = worlds(names, parents, [(r[0], r[1]) for r in ref])
    k = 1.0 / cfg["metre"]
    bones = full_map(cfg["bones"])
    with open(bind_path, encoding="utf-8") as f:
        moves = json.load(f)["joints"]

    bpy.ops.wm.open_mainfile(filepath=skeleton)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    scene = bpy.context.scene
    scene.render.fps = 30
    # each of our bones: its FO4 bone, its turn from FO4's rest to ours, its rest (armature space)
    drive = {}
    for b in arm.data.bones:
        fb = fo4_bone(names, bones.get(b.name, {}))
        if fb is None or b.name not in moves:
            continue
        m = Matrix([moves[b.name][r * 4:r * 4 + 3] for r in range(3)])
        drive[b.name] = (index[fb], turn_of(m))
    order = []

    def walk(b):
        order.append(b)
        for c in b.children:
            walk(c)

    for b in arm.data.bones:
        if b.parent is None:
            walk(b)
    root, pelvis = index.get("Root"), index[fo4_bone(names, bones["pelvis"])]
    hips = next(b.name for b in order if drive.get(b.name, (None,))[0] == pelvis)
    # FO4's moves made our size: our pelvis's height over FO4's
    size = arm.data.bones[hips].head_local.z / (rest_w[pelvis][0].z * k)

    arm.animation_data_create()
    for b in arm.pose.bones:
        b.rotation_mode = "QUATERNION"
    made = []
    for clip_name, rel in spec.get("list", {}).items():
        path = CLIPS + rel
        if path not in arc.index:
            print("fo4_clips: %s: no %s" % (clip_name, path))
            continue
        pack = hkx.Pack(arc.read(path))
        clip = hkx.Clip(pack)
        travel = hkx.root_motion(pack)
        moved = set(clip.tracks)
        act = bpy.data.actions.new(clip_name)
        act.use_fake_user = True
        metres = math.hypot(travel[-1][0], travel[-1][1]) * k * size if travel else 0.0
        if metres > 0.05:
            act["metres"] = round(metres, 4)
        arm.animation_data.action = act
        keys = {}  # (data path, index) -> [frame, value, ...]
        last = {}
        for f in range(clip.frames):
            pose = clip.pose(f)
            local = [(r[0], r[1]) for r in ref]
            for t, b in enumerate(clip.tracks):
                if pose[t] is not None and 0 <= b < len(local):
                    local[b] = (pose[t][0], pose[t][1])
            w = worlds(names, parents, local)
            frame = 1 + f * 30.0 / clip.fps
            posed = {}
            for b in order:
                rest_local = (b.parent.matrix_local.inverted() @ b.matrix_local) if b.parent else b.matrix_local
                above = posed[b.parent.name] if b.parent else Matrix.Identity(3)
                if b.name in drive:
                    i, rot = drive[b.name]
                    turned = TURN @ (w[i][1] @ rest_w[i][1].transposed()) @ TURN.transposed()
                    posed[b.name] = turned @ rot.transposed() @ b.matrix_local.to_3x3()
                else:
                    posed[b.name] = above @ rest_local.to_3x3()
                basis = (rest_local.to_3x3().transposed() @ above.transposed() @ posed[b.name]).to_quaternion()
                if b.name in last and basis.dot(last[b.name]) < 0:
                    basis.negate()  # the same turn, kept on the near side so keys blend the short way
                last[b.name] = basis
                pb = 'pose.bones["%s"]' % b.name
                for c in range(4):
                    keys.setdefault((pb + ".rotation_quaternion", c), []).extend((frame, basis[c]))
                if b.name == hips:
                    # the pelvis under FO4's root: in place, as a clip without root motion
                    d = w[pelvis][0] - rest_w[pelvis][0]
                    if root is not None:
                        d -= w[root][0] - rest_w[root][0]
                    loc = b.matrix_local.to_3x3().inverted() @ (TURN @ d * (k * size))
                    for c in range(3):
                        keys.setdefault((pb + ".location", c), []).extend((frame, loc[c]))
        for (dp, c), fv in keys.items():
            fc = act.fcurve_ensure_for_datablock(arm, dp, index=c, group_name=dp.split('"')[1])
            fc.keyframe_points.add(len(fv) // 2)
            fc.keyframe_points.foreach_set("co", fv)
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
            fc.update()
        arm.animation_data.action = None
        made.append(clip_name)
        print("fo4_clips: %s <- %s: %d frames at %g fps, %d of %d bones moved%s" % (
            clip_name, rel, clip.frames, clip.fps, len(moved), len(names),
            ", %.3f m a play (our size)" % metres if "metres" in act else ""))
    if not made:
        print("skipped fo4_clips: none of the clips found")
        return
    # a speck skinned to the rig, so a glTF reader makes the bones a skeleton (Blender: an armature, not empties)
    mesh = bpy.data.meshes.new("fo4_clips")
    mesh.from_pydata([(0, 0, 0), (0.001, 0, 0), (0, 0, 0.001)], [], [(0, 1, 2)])
    speck = bpy.data.objects.new("fo4_clips", mesh)
    scene.collection.objects.link(speck)
    speck.parent = arm
    speck.vertex_groups.new(name=hips).add([0, 1, 2], 1.0, "REPLACE")
    speck.modifiers.new("rig", "ARMATURE").object = arm
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    speck.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_animations=True,
                              export_animation_mode="ACTIONS", export_force_sampling=True, export_skins=True, export_extras=True)
    print("built fo4_clips: %d clips -> %s" % (len(made), out))


if __name__ == "__main__":
    main()
