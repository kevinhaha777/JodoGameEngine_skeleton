"""Blender script: assembled characters side by side, each playing a UAL animation, rendered to a .png.

    blender --background --factory-startup --python code/preview.py -- UAL.glb OUT.png ACTION[@FRAME] CHAR.glb...

FRAME is a fraction of the action (0..1, default 0.5). ACTION "rest" renders the rest pose. Workbench renderer
with the models' textures, seen from the front-left; PREVIEW_VIEW=side: from the characters' right, in a row
going away from the eye (aiming poses).
"""
import math
import os
import sys

import bpy
from mathutils import Vector


def new_objects(fn):
    before = set(bpy.data.objects)
    fn()
    return [o for o in bpy.data.objects if o not in before]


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
    gap = 1.6
    for i, path in enumerate(chars):
        objs = new_objects(lambda: bpy.ops.import_scene.gltf(filepath=path))
        roots = [o for o in objs if o.parent is None]
        for r in roots:
            off = (i - (len(chars) - 1) / 2) * gap
            if side:
                r.location.y += off
            else:
                r.location.x += off
        if action:
            for a in (o for o in objs if o.type == "ARMATURE"):
                play(a, action)
    if action:
        f0, f1 = action.frame_range
        scene.frame_set(int(round(f0 + (f1 - f0) * frac)))

    width = max(2.4, len(chars) * gap)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = width + 0.6
    cam.location = Vector((-12.0, 0, 1.0)) if side else Vector((-4.0, -12.0, 1.0))
    target = Vector((0, 0, 0.95))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.show_shadows = False
    scene.render.resolution_x = int(320 * max(2, len(chars)))
    scene.render.resolution_y = int(scene.render.resolution_x * (2.4 / (width + 0.6)))
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("rendered %s: %s at frame %d, %d characters" % (out, action.name if action else "rest", scene.frame_current, len(chars)))


main()
