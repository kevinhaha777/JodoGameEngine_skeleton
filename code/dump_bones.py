"""Blender script: a model's armature -> a bone list file (code/skeleton/*.json's format), heads and tails in world space.

    blender --background --factory-startup --python code/dump_bones.py -- MODEL.{glb,gltf,fbx,blend} OUT.json [ARMATURE]

Used to read a Quaternius rig (its names, parents, rest pose) and to check what build_skeleton.py exported.
"""
import json
import math
import os
import sys

import bpy


def load(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=path)
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise SystemExit("unknown file kind: " + path)


def r(v):
    return [round(x, 5) for x in v]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    src, out = argv[0], argv[1]
    want = argv[2] if len(argv) > 2 else None
    load(src)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE" and (want is None or o.name == want)]
    if not arms:
        raise SystemExit("no armature in " + src)
    if len(arms) > 1:
        print("several armatures, using the first: %s" % [a.name for a in arms])
    obj = arms[0]
    m = obj.matrix_world

    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    rolls = {eb.name: math.degrees(eb.roll) for eb in obj.data.edit_bones}
    bpy.ops.object.mode_set(mode="OBJECT")

    bones = [{
        "name": b.name,
        "parent": b.parent.name if b.parent else None,
        "head": r(m @ b.head_local),
        "tail": r(m @ b.tail_local),
        "roll": round(rolls[b.name], 3),
    } for b in obj.data.bones]
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"name": os.path.splitext(os.path.basename(src))[0], "source": os.path.basename(src),
                   "armature": obj.name, "bones": bones}, f, indent=1)
    print("dumped %s: %d bones -> %s" % (obj.name, len(bones), out))


main()
