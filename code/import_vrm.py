"""VRM characters (VRoid Studio's, VRM 0.x and 1.0) onto our skeleton (Blender), as code/import_fo4.py brings a
Fallout 4 body: code/models/vrm.json maps our bones to VRM's humanoid bones, and each character keeps its own
size on our skeleton made its size, written beside ours with each joint's move, so code/bind_fo4.py binds it in
the pose its mesh was made in.

    blender --background --python code/import_vrm.py -- SKELETON.blend vrm.json MODELS_DIR OUT_DIR [ID...]

A .vrm is a .glb with a VRM extension naming its humanoid bones (VRMC_vrm in 1.0, VRM in 0.x). Here: the file is
read as glTF; every bone outside the humanoid (hair, skirt, breasts: spring bones) goes with its nearest humanoid
parent; the meshes skinned to the rig are moved onto ours part by part (as import_fo4.py moves a mod body), their
expressions (shape keys) left out; materials keep what glTF gives (the base colour). VRM 0.x faces glTF's -Z and
1.0 its +Z, ours 1.0's: a 0.x character is turned a half turn.
"""
import json
import math
import os
import struct
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import import_fo4  # noqa: E402
from import_fo4 import bone_moves, save_bind, save_skeleton, size_skeleton  # noqa: E402

# VRM 0.x's thumb names, as 1.0 has them
THUMB0 = {"ThumbProximal": "ThumbMetacarpal", "ThumbIntermediate": "ThumbProximal"}


def humanoid(path):
    """The file's humanoid bones: ({humanoid name (1.0's): node name}, VRM version "0" or "1")."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:4] != b"glTF":
        raise SystemExit("%s: not a binary glTF (.vrm)" % path)
    n = struct.unpack_from("<I", d, 12)[0]
    j = json.loads(d[20:20 + n])
    ext = j.get("extensions", {})
    nodes = [x.get("name", "") for x in j["nodes"]]
    if "VRMC_vrm" in ext:
        return {k: nodes[v["node"]] for k, v in ext["VRMC_vrm"]["humanoid"]["humanBones"].items()}, "1"
    if "VRM" in ext:
        out = {}
        for b in ext["VRM"]["humanoid"]["humanBones"]:
            name = b["bone"]
            for old, new in THUMB0.items():
                if name.endswith(old):
                    name = name[:-len(old)] + new
            out[name] = nodes[b["node"]]
        return out, "0"
    raise SystemExit("%s: no VRM humanoid (VRMC_vrm or VRM extension)" % path)


def resolve(bones, human):
    """vrm.json's `bones`, both sides, its humanoid names made the file's node names (the ones it has)."""
    def side(x):
        return x.replace("left", "right") if isinstance(x, str) else [side(y) for y in x]

    full = dict(bones)
    for ours, m in bones.items():
        if ours.endswith("_l"):
            full[ours[:-2] + "_r"] = {k: (side(v) if k in ("from", "aim") else
                                          [w[:-2] + "_r" if w.endswith("_l") else w for w in v] if isinstance(v, list)
                                          else v[:-2] + "_r" if v.endswith("_l") else v) for k, v in m.items()}
    if "upperChest" not in human:
        # chest is where the arms hang: our spine_03; spine_02 takes nothing
        full["spine_02"] = dict(full["spine_02"], **{"from": [], "aim": None})
        full["spine_03"] = dict(full["spine_03"], **{"from": ["chest"]})
        full["spine_01"] = dict(full["spine_01"], aim="chest")
    out = {}
    for ours, m in full.items():
        out[ours] = dict(m, **{"from": [human[h] for h in m.get("from", []) if h in human],
                               "aim": human.get(m.get("aim"))})
    return out


def build(mid, spec, cfg, path, skeleton, out_dir):
    human, version = humanoid(path)
    bones = resolve(cfg["bones"], human)
    bpy.ops.wm.open_mainfile(filepath=skeleton)
    ours = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)  # a .glb, whatever it is named
    new = [o for o in bpy.data.objects if o not in before]
    rig = next(o for o in new if o.type == "ARMATURE")
    turn = Matrix.Rotation(math.pi, 4, "Z") if version == "0" else Matrix.Identity(4)
    heads = {b.name: turn @ rig.matrix_world @ b.head_local for b in rig.data.bones}
    parent = {b.name: b.parent.name if b.parent else None for b in rig.data.bones}
    owner = {n: o for o, m in bones.items() for n in m["from"]}

    def owner_of(n):
        while n and n not in owner:
            n = parent.get(n)
        return owner.get(n, "pelvis")

    # the meshes skinned to the rig: their vertices where the file has them, their weights on our bones
    shapes = []
    # the shape Blender's importer draws the bones with (an Icosphere) is not the character's
    drawn = {b.custom_shape for b in rig.pose.bones if b.custom_shape}
    for o in new:
        if o.type != "MESH" or o in drawn:
            continue
        if not any(m.type == "ARMATURE" and m.object is rig for m in o.modifiers) or not o.vertex_groups:
            print("left out %s's %s: not skinned to the rig" % (mid, o.name))
            continue
        me = o.data
        if me.shape_keys:
            o.shape_key_clear()
        me.transform(turn @ o.matrix_world)
        names = {g.index: g.name for g in o.vertex_groups}
        weights = []
        for v in me.vertices:
            w = {}
            for g in v.groups:
                if g.weight > 0 and g.group in names:
                    b = owner_of(names[g.group])
                    w[b] = w.get(b, 0.0) + g.weight
            weights.append(w)
        o.vertex_groups.clear()
        shapes.append((o.name, me, weights))
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)

    # our skeleton made the character's size; each joint's move from where the character has it
    joints = {b: heads[m["from"][0]].copy() for b, m in bones.items() if m["from"] and m["from"][0] in heads}
    t = size_skeleton(ours, bones, cfg["torso"], joints, cfg.get("place", ()))
    moves = bone_moves(ours, bones, heads, lambda p: p.copy())
    save_skeleton(ours, spec["skeleton"])
    save_bind(moves, spec["skeleton"])

    def move(bone, p):
        h0, h1, rot, stretch, _ = moves[bone]
        return h1 + rot @ (p - h0) * stretch

    count = 0
    for name, me, weights in shapes:
        for v, w in zip(me.vertices, weights):
            w = {b: x for b, x in w.items() if b in moves} or {"pelvis": 1.0}
            total = sum(w.values())
            p = v.co.copy()
            v.co = sum((move(b, p) * (x / total) for b, x in w.items()), Vector())
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        if me.has_custom_normals:
            bpy.context.view_layer.objects.active = obj
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        for b in {b for w in weights for b in w if b in moves} | {"pelvis"}:
            obj.vertex_groups.new(name=b)
        for i, w in enumerate(weights):
            w = {b: x for b, x in w.items() if b in moves} or {"pelvis": 1.0}
            total = sum(w.values())
            for b, x in w.items():
                obj.vertex_groups[b].add([i], x / total, "REPLACE")
        obj.parent = ours
        obj.modifiers.new("Armature", "ARMATURE").object = ours
        count += len(me.vertices)
    base = os.path.join(out_dir, mid)
    bpy.ops.export_scene.gltf(filepath=base + ".glb", export_format="GLB", export_animations=False,
                              export_skins=True, export_extras=True)
    print("imported %s: VRM %s, %d humanoid bones, %d shapes, %d vertices, on %s (torso x%.3f) -> %s.glb"
          % (mid, version, len(human), len(shapes), count, spec["skeleton"], t, base))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    skeleton, cfg_path, models, out_dir = argv[:4]
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    import_fo4.SKELETONS = os.path.dirname(os.path.abspath(skeleton))
    os.makedirs(out_dir, exist_ok=True)
    for mid in argv[4:] or [k for k in cfg["models"] if k != "note"]:
        spec = cfg["models"][mid]
        path = os.path.join(models, spec["file"])
        if not os.path.exists(path):
            print("skipped %s: not in %s: %s" % (mid, models, spec["file"]))
            continue
        build(mid, spec, cfg, path, skeleton, out_dir)


if __name__ == "__main__":
    main()
