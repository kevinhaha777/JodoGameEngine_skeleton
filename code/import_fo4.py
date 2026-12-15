"""Blender script: Fallout 4 models (code/models/fo4.json) onto our skeleton, one .glb each.

    blender --background --factory-startup --python code/import_fo4.py -- \
        SKELETON.blend FO4.json MODS_DIR OUT_DIR [ID...]

Each shape of a .nif (code/nif.py) is posed from its own bind pose to our rest pose: the FO4 space turned to ours
(facing -Y, the pelvis at our pelvis's height), then each of our bones' FO4 bones moved so their joint sits on ours,
turned so the bone points the way ours does, and stretched along it to our length; a vertex is moved by its
weights' blend of those. The weights go to our bones as fo4.json maps them, so the model is bound to our
skeleton at rest and plays UAL's clips with no retarget.
"""
import json
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ba2  # noqa: E402
import nif  # noqa: E402

TEXTURE_SIZE = 2048


def mirror(name):
    for a, b in (("LArm_", "RArm_"), ("LLeg_", "RLeg_"), ("LBreast", "RBreast"), ("LButt", "RButt"), ("L_", "R_")):
        if name.startswith(a):
            return b + name[len(a):]
    return name


def full_map(bones):
    out = dict(bones)
    for ours, m in bones.items():
        if ours.endswith("_l"):
            r = {"from": [mirror(n) for n in m["from"]]}
            if "aim" in m:
                r["aim"] = mirror(m["aim"])
            out.setdefault(ours[:-2] + "_r", r)
    return out


class Sources:
    """A file named in fo4.json: a path under the mods folder, or `ba2:ARCHIVE:PATH`, a file in one of the game's
    archives (the first of `game` folders that exists, or JODO_FO4)."""

    def __init__(self, mods, game_dirs, cache):
        self.mods, self.cache, self.archives = mods, cache, {}
        dirs = [os.environ["JODO_FO4"]] if os.environ.get("JODO_FO4") else []
        dirs += [os.path.expanduser(d) for d in game_dirs]
        self.game = next((d for d in dirs if os.path.isdir(d)), None)

    def exists(self, name):
        if not name.startswith("ba2:"):
            return os.path.exists(os.path.join(self.mods, name))
        _, arc, inner = name.split(":", 2)
        return bool(self.game) and os.path.exists(os.path.join(self.game, arc))

    def data(self, name):
        if not name.startswith("ba2:"):
            with open(os.path.join(self.mods, name), "rb") as f:
                return f.read()
        _, arc, inner = name.split(":", 2)
        if arc not in self.archives:
            self.archives[arc] = ba2.Ba2(os.path.join(self.game, arc))
        return self.archives[arc].read(inner)

    def path(self, name):
        """A file Blender can open: a mods file as it is, an archived one written to the cache."""
        if not name.startswith("ba2:"):
            return os.path.join(self.mods, name)
        out = os.path.join(self.cache, name.split(":", 2)[2].replace("/", "_"))
        if not os.path.exists(out):
            os.makedirs(self.cache, exist_ok=True)
            with open(out, "wb") as f:
                f.write(self.data(name))
        return out


def binds(shape):
    """Each FO4 bone's head in the shape's space (the skin-to-bone transform undone)."""
    out = {}
    for n, (t, r, s) in zip(shape["bone_names"], shape["skin_to_bone"]):
        rot = Matrix((r[0:3], r[3:6], r[6:9]))
        out[n] = -(rot.transposed() @ Vector(t)) / s
    return out


def rotation_between(a, b):
    a, b = a.normalized(), b.normalized()
    return a.rotation_difference(b).to_matrix()


def build(mid, spec, bones, ours, src):
    shapes = []
    for sh in spec["shapes"]:
        shapes.extend((s, sh) for s in nif.Nif(sh["file"], src.data(sh["file"])).shapes())
    heads = {}
    for s, _ in shapes:
        heads.update(binds(s))
    # FO4 to ours: turn 180 about Z, scale so the pelvis is at ours, the floor at 0
    floor = min(p[2] for s, sh in shapes for p in s["positions"] if sh.get("floor", True))
    pelvis = heads[bones["pelvis"]["from"][0]]
    k = ours.data.bones["pelvis"].head_local.z / (pelvis.z - floor)

    def to_ours(p):
        return Vector((-p[0] * k, -p[1] * k, (p[2] - floor) * k))

    # each of our bones: where its FO4 bone is, how it turns and stretches
    moves = {}
    for b in ours.data.bones:
        m = bones.get(b.name)
        first = next((n for n in (m or {}).get("from", []) if n in heads), None)
        if not first:
            continue
        h0, h1 = to_ours(heads[first]), b.head_local
        rot, stretch, axis = Matrix.Identity(3), 1.0, None
        aim = (m or {}).get("aim")
        child = next((c for c in ours.data.bones if c.name in bones and aim in bones[c.name]["from"]), None)
        if aim in heads and child is not None:
            d0 = to_ours(heads[aim]) - h0
            d1 = child.head_local - h1
            rot = rotation_between(d0, d1)
            stretch = d1.length / max(d0.length, 1e-6)
            axis = d1.normalized()
        moves[b.name] = (h0, h1, rot, stretch, axis)
    # bones with no aim turn as their nearest posed parent
    for b in ours.data.bones:
        if b.name in moves and moves[b.name][2] == Matrix.Identity(3) and b.parent:
            p = b.parent
            while p and (p.name not in moves or moves[p.name][2] == Matrix.Identity(3)):
                p = p.parent
            if p:
                h0, h1, _, _, _ = moves[b.name]
                moves[b.name] = (h0, h1, moves[p.name][2], 1.0, None)

    def move(bone, p):
        h0, h1, rot, stretch, axis = moves[bone]
        v = rot @ (p - h0)
        if axis is not None:
            v = v + axis * (v.dot(axis) * (stretch - 1))
        return h1 + v

    owner = {n: ours_name for ours_name, m in bones.items() for n in m["from"]}
    objs = []
    for s, sh in shapes:
        verts, groups = [], []
        lost = set()
        for i, p in enumerate(s["positions"]):
            q = to_ours(p)
            w = {}
            if s["weights"]:
                for bi, wt in zip(s["bones"][i], s["weights"][i]):
                    if wt <= 0:
                        continue
                    name = s["bone_names"][bi]
                    o = owner.get(name)
                    if o is None or o not in moves:
                        lost.add(name)
                        o = "spine_03"
                    w[o] = w.get(o, 0.0) + wt
            total = sum(w.values()) or 1.0
            pos = Vector()
            for o, wt in w.items():
                pos += move(o, q) * (wt / total)
            verts.append(pos if w else q)
            groups.append({o: wt / total for o, wt in w.items()})
        if lost:
            print("%s: FO4 bones not in fo4.json, put on spine_03: %s" % (mid, ", ".join(sorted(lost))))
        mesh = bpy.data.meshes.new(s["name"])
        mesh.from_pydata(verts, [], [tuple(t) for t in s["triangles"]])
        uv = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            u, v = s["uvs"][loop.vertex_index]
            uv.data[loop.index].uv = (u, 1.0 - v)
        mesh.shade_smooth()
        mesh.update()
        obj = bpy.data.objects.new(s["name"], mesh)
        bpy.context.scene.collection.objects.link(obj)
        for o in {o for g in groups for o in g}:
            obj.vertex_groups.new(name=o)
        for i, g in enumerate(groups):
            for o, wt in g.items():
                obj.vertex_groups[o].add([i], wt, "REPLACE")
        obj.parent = ours
        obj.modifiers.new("Armature", "ARMATURE").object = ours
        obj.data.materials.append(material(s["name"], src.path(sh["texture"]), sh.get("tint")) if sh.get("texture") else None)
        objs.append(obj)
    return objs


def material(name, path, tint=None):
    """A material showing the texture; `tint` multiplies its colour (FO4 tints skin in the game)."""
    import numpy as np

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    img = bpy.data.images.load(path)
    if max(img.size) > TEXTURE_SIZE:
        img.scale(TEXTURE_SIZE, TEXTURE_SIZE)
    if tint:
        px = np.empty(len(img.pixels), dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(-1, 4)
        px[:, :3] = np.clip(px[:, :3] * np.array(tint, dtype=np.float32), 0, 1)
        px[:, 3] = 1.0
        img.pixels.foreach_set(px.ravel())
    img.file_format = "PNG"
    img.pack()
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.6
    return mat


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    skeleton, cfg_path, mods, out_dir = argv[:4]
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    bones = full_map(cfg["bones"])
    os.makedirs(out_dir, exist_ok=True)
    src = Sources(mods, cfg.get("game", []), os.path.join(out_dir, "cache"))
    for mid in argv[4:] or [k for k in cfg["models"] if k != "note"]:
        spec = cfg["models"][mid]
        lost = [f for s in spec["shapes"] for f in (s["file"], s.get("texture")) if f and not src.exists(f)]
        if lost:
            print("skipped %s: not in %s: %s" % (mid, mods, ", ".join(lost)))
            continue
        bpy.ops.wm.open_mainfile(filepath=skeleton)
        ours = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        objs = build(mid, spec, bones, ours, src)
        base = os.path.join(out_dir, mid)
        bpy.ops.export_scene.gltf(filepath=base + ".glb", export_format="GLB", export_animations=False,
                                  export_skins=True)
        print("imported %s: %d shapes, %d vertices -> %s.glb" % (
            mid, len(objs), sum(len(o.data.vertices) for o in objs), base))


if __name__ == "__main__":
    main()
