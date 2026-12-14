"""Blender script: play a reference file's animations on our skeleton with no retarget and compare bone positions.

    blender --background --factory-startup --python code/check_animation.py -- OURS.glb THEIRS.glb [MAX_ACTIONS]

For each action of THEIRS (up to MAX_ACTIONS, default all) and a few frames of it, every bone's world head on our
armature is compared to the same bone on theirs. Exit 1 when any is off by more than 1 mm.
"""
import sys

import bpy

TOL = 0.001


def import_armature(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    arms = [o for o in set(bpy.data.objects) - before if o.type == "ARMATURE"]
    if not arms:
        raise SystemExit("no armature in " + path)
    return arms[0]


def play(obj, action):
    ad = obj.animation_data or obj.animation_data_create()
    ad.action = action
    slots = getattr(action, "slots", None)
    if slots and len(slots):
        ad.action_slot = slots[0]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ours_path, theirs_path = argv[0], argv[1]
    limit = int(argv[2]) if len(argv) > 2 else None
    bpy.ops.wm.read_factory_settings(use_empty=True)
    before = set(bpy.data.actions)
    theirs = import_armature(theirs_path)
    actions = sorted((a for a in bpy.data.actions if a not in before), key=lambda a: a.name)
    ours = import_armature(ours_path)
    for a in set(bpy.data.actions) - before - set(actions):
        bpy.data.actions.remove(a)
    if limit:
        actions = actions[:limit]
    names = [b.name for b in ours.pose.bones if b.name in theirs.pose.bones]
    scene = bpy.context.scene
    worst, bad = (0.0, "", ""), 0
    for act in actions:
        play(theirs, act)
        play(ours, act)
        f0, f1 = (int(x) for x in act.frame_range)
        for f in sorted({f0, (f0 + f1) // 2, f1}):
            scene.frame_set(f)
            for n in names:
                a = ours.matrix_world @ ours.pose.bones[n].head
                b = theirs.matrix_world @ theirs.pose.bones[n].head
                d = (a - b).length
                if d > worst[0]:
                    worst = (d, act.name, n)
                if d > TOL:
                    bad += 1
    print("checked %d actions, %d bones: worst %.5f m (%s, %s), %d over %g m"
          % (len(actions), len(names), worst[0], worst[1], worst[2], bad, TOL))
    print("animations: " + ("play the same" if bad == 0 and actions else "DIFFER"))
    sys.exit(0 if bad == 0 and actions else 1)


main()
