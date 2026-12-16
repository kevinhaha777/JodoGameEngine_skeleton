"""Blender script: assembled characters side by side, each playing a UAL animation, rendered to a .png.

    blender --background --factory-startup --python code/preview.py -- UAL.glb OUT.png ACTION[@FRAME] CHAR.glb...

FRAME is a fraction of the action (0..1, default 0.5). ACTION "rest" renders the rest pose. Workbench renderer
with the models' textures, seen from the front-left; PREVIEW_VIEW=side: from the characters' right, in a row
going away from the eye (aiming poses). PREVIEW_CLOSE=Z,W: a closer look, W metres across at height Z
(shoulders: 1.4,0.9). PREVIEW_VIEW=fp: the files layered in one place (first-person arms, a
held weapon) and seen from the `camera` bone of the first that has one, as a first-person game would draw them.
"""
import json
import math
import os
import struct
import sys

import bpy
from mathutils import Matrix, Vector


def new_objects(fn):
    before = set(bpy.data.objects)
    fn()
    return [o for o in bpy.data.objects if o not in before]


def bound_as_made(path):
    """Whether a .glb binds its mesh in the pose it was made in (code/bind_fo4.py), not at its joints' rest."""
    with open(path, "rb") as f:
        head = f.read(20)
        if head[:4] != b"glTF":
            return False
        js = json.loads(f.read(struct.unpack_from("<I", head, 12)[0]))
    return bool((js.get("asset", {}).get("extras") or {}).get("bind"))


def import_char(path):
    """A character's objects and the armatures to play the clip on. One bound as made is drawn as the engine
    draws it: its mesh on bones resting where it binds, each bone put where the same bone of a second copy, at
    our rest and playing the clip, is (so a joint moves the mesh from the pose it was made in); the second
    copy's twist joints take their share of the twist they follow (Blender's nearest: a turn about the bone's
    length, copied in part)."""
    if not bound_as_made(path):
        objs = new_objects(lambda: bpy.ops.import_scene.gltf(filepath=path))
        return objs, [o for o in objs if o.type == "ARMATURE"]
    objs = new_objects(lambda: bpy.ops.import_scene.gltf(filepath=path, guess_original_bind_pose=True))
    rig_objs = new_objects(lambda: bpy.ops.import_scene.gltf(filepath=path, guess_original_bind_pose=False))
    for o in [o for o in rig_objs if o.type != "ARMATURE"]:
        bpy.data.objects.remove(o, do_unlink=True)
    rig = next(o for o in rig_objs if o.type == "ARMATURE")
    arm = next(o for o in objs if o.type == "ARMATURE")
    for pb in rig.pose.bones:
        rule = pb.get("twist")
        if rule and rule["of"] in rig.pose.bones:
            c = pb.constraints.new("COPY_ROTATION")
            c.target, c.subtarget = rig, rule["of"]
            c.use_x = c.use_z = False
            c.invert_y = rule["share"] < 0
            c.target_space = c.owner_space = "LOCAL"
            c.influence = min(1.0, abs(rule["share"]))
    for pb in arm.pose.bones:
        if pb.name in rig.pose.bones:
            c = pb.constraints.new("COPY_TRANSFORMS")
            c.target, c.subtarget = rig, pb.name
    return objs + [rig], [rig]


def play(obj, action):
    ad = obj.animation_data or obj.animation_data_create()
    ad.action = action
    slots = getattr(action, "slots", None)
    if slots and len(slots):
        ad.action_slot = slots[0]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ual, out, what, chars = argv[0], argv[1], argv[2], argv[3:]
    name, _, frac = what.partition("@")
    frac = float(frac) if frac else 0.5
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    action = None
    if name != "rest":
        before = set(bpy.data.actions)
        for o in new_objects(lambda: bpy.ops.import_scene.gltf(filepath=ual)):
            bpy.data.objects.remove(o, do_unlink=True)
        found = [a for a in bpy.data.actions if a not in before and a.name.split("|")[-1].startswith(name)]
        if not found:
            raise SystemExit("no action " + name)
        action = sorted(found, key=lambda a: len(a.name))[0]

    side = os.environ.get("PREVIEW_VIEW") == "side"
    fp = os.environ.get("PREVIEW_VIEW") == "fp"
    gap = 0.0 if fp else 1.6
    for i, path in enumerate(chars):
        objs, rigs = import_char(path)
        roots = [o for o in objs if o.parent is None]
        for r in roots:
            off = (i - (len(chars) - 1) / 2) * gap
            if side:
                r.location.y += off
            else:
                r.location.x += off
        if action:
            for a in rigs:
                play(a, action)
    if action:
        f0, f1 = action.frame_range
        scene.frame_set(int(round(f0 + (f1 - f0) * frac)))

    width = max(2.4, len(chars) * gap)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    eye = next((a for a in bpy.data.objects if a.type == "ARMATURE" and "camera" in a.pose.bones), None)
    if fp and eye:
        bpy.context.view_layer.update()
        # the camera looks down its -Z with +Y up; the bone points the way it looks with its Z up
        cam.matrix_world = eye.matrix_world @ eye.pose.bones["camera"].matrix @ Matrix.Rotation(math.pi / 2, 4, "X")
        cam.data.sensor_fit = "VERTICAL"
        cam.data.angle = math.radians(75)  # JodoGameEngine's vertical field of view
        cam.data.clip_start = 0.01
        scene.camera = cam
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "TEXTURE"
        scene.render.resolution_x, scene.render.resolution_y = 960, 540
        scene.render.filepath = out
        bpy.ops.render.render(write_still=True)
        print("rendered %s: %s at frame %d, first person" % (out, action.name if action else "rest", scene.frame_current))
        return
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = width + 0.6
    cam.location = Vector((-12.0, 0, 1.0)) if side else Vector((-4.0, -12.0, 1.0))
    target = Vector((0, 0, 0.95))
    close = os.environ.get("PREVIEW_CLOSE")
    if close:
        z, w = (float(x) for x in close.split(","))
        target = Vector((0, 0, z))
        cam.data.ortho_scale = w
        cam.location = target + (cam.location - Vector((0, 0, 0.95)))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.show_shadows = False
    scene.render.resolution_x = int(320 * max(2, len(chars)))
    scene.render.resolution_y = int(scene.render.resolution_x * (2.4 / (width + 0.6)))
    if close:
        scene.render.resolution_x, scene.render.resolution_y = 1200, int(1200 * 0.75)
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("rendered %s: %s at frame %d, %d characters" % (out, action.name if action else "rest", scene.frame_current, len(chars)))


main()
