"""Blender script: first-person clips (code/anims/fp_clips.json) made on the arms skeleton, into one .glb.

    blender --background --factory-startup --python code/fp_anims.py -- \
        FP_ARMS.blend CLIPS.json SOCKETS.json MODELS_DIR OUT.glb

A clip is keys in time; a key says, for each hand, where its grip socket is and which way the held thing points,
in the view of the skeleton's `camera` bone (metres: right, up, forward). The arm is solved to it (two bones, the
elbow toward `elbow`), the hand turned so the socket points as asked, and the fingers closed as in a UAL clip's
frame. Only the arm bones are keyed: the body and the camera stay at rest, so the view does not move.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

FPS = 30
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
SHOULDER = 35
ELBOW = {"r": [0.6, -1, -0.2], "l": [-0.6, -1, -0.2]}


def frame(origin, forward, up):
    """A matrix whose Z is forward, X is up (made square to forward), at origin (as in assemble.py)."""
    z = Vector(forward).normalized()
    x = Vector(up)
    x = (x - z * x.dot(z)).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = Vector(origin)
    return m


def turn(d0, a0, d1, a1):
    """The rotation taking direction d0 to d1 and axis a0 (square to d0) to a1 (square to d1)."""
    def basis(d, a):
        d = d.normalized()
        a = (a - d * a.dot(d)).normalized()
        return Matrix((d, a, d.cross(a))).transposed()
    return basis(d1, a1) @ basis(d0, a0).transposed()


class View:
    """The camera bone at rest: points and directions given as (right, up, forward) to armature space."""

    def __init__(self, bone):
        m = bone.matrix_local
        self.origin = m.translation.copy()
        self.fwd = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
        self.up = (m.to_3x3() @ Vector((0, 0, 1))).normalized()
        self.right = self.fwd.cross(self.up)

    def dir(self, v):
        return self.right * v[0] + self.up * v[1] + self.fwd * v[2]

    def at(self, v):
        return self.origin + self.dir(v)


def finger_pose(path, clip, at):
    """Each finger bone's local pose (matrix_basis) at fraction `at` of a clip of a file on the same skeleton."""
    before_o, before_a = set(bpy.data.objects), set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=path)
    objs = [o for o in bpy.data.objects if o not in before_o]
    arm = next(o for o in objs if o.type == "ARMATURE")
    acts = [a for a in bpy.data.actions if a not in before_a]
    act = sorted((a for a in acts if a.name.split("|")[-1].startswith(clip)), key=lambda a: len(a.name))[0]
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    if getattr(act, "slots", None) and len(act.slots):
        ad.action_slot = act.slots[0]
    f0, f1 = act.frame_range
    bpy.context.scene.frame_set(int(round(f0 + (f1 - f0) * at)))
    out = {pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones if pb.name.startswith(FINGERS)}
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    for a in acts:
        bpy.data.actions.remove(a)
    return out


def reach(arm, view, side, target, a, b):
    """Swing the clavicle forward (about the view's up, up to SHOULDER degrees) as little as lets the arm reach the
    target, as a person reaching forward does; returns where the shoulder then is."""
    clav = arm.pose.bones["clavicle_" + side]
    sh = arm.pose.bones["upperarm_" + side].bone.head_local
    pivot = clav.bone.head_local
    sign = 1 if side == "r" else -1
    for deg in range(0, SHOULDER + 1):
        rot = Matrix.Rotation(math.radians(deg * sign), 3, view.up)
        moved = pivot + rot @ (sh - pivot)
        if (target - moved).length <= a + b - 1e-4:
            break
    m = (rot @ clav.bone.matrix_local.to_3x3()).to_4x4()
    m.translation = pivot
    clav.matrix = m
    bpy.context.view_layer.update()
    return arm.pose.bones["upperarm_" + side].head.copy()


def solve(arm, view, sockets, side, spec):
    """Pose one arm so its grip socket is at spec's `at`, pointing along `point` with its up toward `up`."""
    pb = arm.pose.bones
    upper, lower, hand = pb["upperarm_" + side], pb["lowerarm_" + side], pb["hand_" + side]
    s = sockets["grip_" + side]
    rest_socket = frame(s["at"], s["forward"], s["up"])
    want = frame(view.at(spec["at"]), view.dir(spec["point"]), view.dir(spec["up"]))
    h = want @ rest_socket.inverted() @ hand.bone.matrix_local
    target = h.translation
    el, wr = lower.bone.head_local, hand.bone.head_local
    a, b = (el - upper.bone.head_local).length, (wr - el).length
    sh = reach(arm, view, side, target, a, b)
    clav = pb["clavicle_" + side].matrix.to_3x3() @ pb["clavicle_" + side].bone.matrix_local.to_3x3().inverted()
    to = target - sh
    c = to.length
    if c > a + b - 1e-4:
        print("  %s hand out of reach by %.3f m: %s" % (side, c - a - b, spec["at"]))
        c = a + b - 1e-4
    d = to.normalized()
    hint = view.dir(spec.get("elbow", ELBOW[side]))
    perp = (hint - d * hint.dot(d)).normalized()
    x = (a * a - b * b + c * c) / (2 * c)
    elbow = sh + d * x + perp * math.sqrt(max(0.0, a * a - x * x))
    wrist = sh + d * c
    rest_u0 = (el - upper.bone.head_local).normalized()
    rest_u, rest_l = clav @ rest_u0, clav @ (wr - el).normalized()
    rest_axis = clav @ rest_u0.cross(view.fwd).normalized()
    axis = perp.cross(d).normalized()
    for bone, (d0, d1, head) in ((upper, (rest_u, (elbow - sh), sh)), (lower, (rest_l, (wrist - elbow), elbow))):
        m = (turn(d0, rest_axis, d1, axis) @ clav @ bone.bone.matrix_local.to_3x3()).to_4x4()
        m.translation = head
        bone.matrix = m
        bpy.context.view_layer.update()
    m = h.to_3x3().to_4x4()
    m.translation = wrist
    hand.matrix = m
    bpy.context.view_layer.update()


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    skeleton, clips_path, sock_path, models, out = argv[:5]
    with open(clips_path, encoding="utf-8") as f:
        spec = json.load(f)
    with open(sock_path, encoding="utf-8") as f:
        sockets = json.load(f)["sockets"]
    bpy.ops.wm.open_mainfile(filepath=skeleton)
    scene = bpy.context.scene
    scene.render.fps = FPS
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    view = View(arm.data.bones["camera"])
    fg = spec["fingers"]
    fingers = finger_pose(os.path.join(models, fg["file"]), fg["clip"], fg.get("at", 0.0))
    arm.animation_data_create()
    keyed = [b for b in arm.pose.bones if b.name.startswith(("clavicle", "upperarm", "lowerarm", "hand") + FINGERS)]
    poses = spec.get("poses", {})
    made = []
    for name, clip in spec["clips"].items():
        if name == "note":
            continue
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        arm.animation_data.action = act
        last = {}
        for key in clip["keys"]:
            for b in arm.pose.bones:
                b.matrix_basis = Matrix.Identity(4)
            for n, m in fingers.items():
                if n in arm.pose.bones:
                    arm.pose.bones[n].matrix_basis = m
            bpy.context.view_layer.update()
            for side in ("r", "l"):
                hand = key.get(side) or clip.get(side) or spec["rest"][side]
                if isinstance(hand, str):
                    hand = poses[hand]
                solve(arm, view, sockets, side, hand)
            f = 1 + round(key["t"] * FPS)
            for b in keyed:
                b.rotation_mode = "QUATERNION"
                q = b.rotation_quaternion
                if b.name in last and q.dot(last[b.name]) < 0:
                    b.rotation_quaternion = -q  # the same turn, kept on the near side so keys blend the short way
                last[b.name] = b.rotation_quaternion.copy()
                b.keyframe_insert("rotation_quaternion", frame=f)
                b.keyframe_insert("location", frame=f)
        arm.animation_data.action = None
        made.append("%s (%.2f s, %d keys)" % (name, clip["keys"][-1]["t"], len(clip["keys"])))
    for b in arm.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animations=True,
                              export_animation_mode="ACTIONS", export_force_sampling=True, export_skins=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.splitext(out)[0] + ".blend")
    print("animations: %d first-person clips -> %s" % (len(made), out))
    for m in made:
        print("  " + m)


if __name__ == "__main__":
    main()
