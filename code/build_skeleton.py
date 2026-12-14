"""Blender script: a bone list file -> an armature, saved as .blend and exported as .glb and .fbx.

    blender --background --factory-startup --python code/build_skeleton.py -- SKELETON.json OUT_DIR
"""
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bones as bonelist  # noqa: E402


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    src, out_dir = argv[0], argv[1]
    name, bones = bonelist.load(src)
    os.makedirs(out_dir, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new("Armature", arm)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    bpy.ops.object.mode_set(mode="EDIT")
    for b in bonelist.ordered(bones):
        eb = arm.edit_bones.new(b["name"])
        eb.head = b["head"]
        eb.tail = b["tail"]
        eb.roll = math.radians(b.get("roll", 0.0))
        if b["parent"]:
            eb.parent = arm.edit_bones[b["parent"]]
            eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")

    base = os.path.join(out_dir, name)
    bpy.ops.wm.save_as_mainfile(filepath=base + ".blend")
    bpy.ops.export_scene.gltf(filepath=base + ".glb", export_format="GLB", use_selection=False)
    bpy.ops.export_scene.fbx(filepath=base + ".fbx", object_types={"ARMATURE"}, add_leaf_bones=False)
    print("built %s: %d bones -> %s.{blend,glb,fbx}" % (name, len(bones), base))


main()
