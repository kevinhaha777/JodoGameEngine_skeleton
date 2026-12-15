"""Fallout 4 .nif files (Gamebryo 20.2.0.7, Bethesda stream 130): the skinned triangle shapes in one, read in
plain Python (no bpy). Only what a skinned body needs: each BSTriShape / BSSubIndexTriShape's vertices (position,
UV, normal, bone weights), triangles, its transform, and its skin: the bones' names and their skin-to-bone
transforms (BSSkin::Instance, BSSkin::BoneData).

    python3 -I code/nif.py FILE.nif      lists the blocks and the shapes
"""
import struct
import sys


class Reader:
    def __init__(self, data, at=0):
        self.d, self.at = data, at

    def take(self, fmt):
        v = struct.unpack_from("<" + fmt, self.d, self.at)
        self.at += struct.calcsize("<" + fmt)
        return v

    def one(self, fmt):
        return self.take(fmt)[0]

    def sized(self):
        n = self.one("I")
        s = self.d[self.at:self.at + n].decode("latin-1")
        self.at += n
        return s

    def export(self):
        n = self.one("B")
        s = self.d[self.at:self.at + n].rstrip(b"\0").decode("latin-1")
        self.at += n
        return s


def half(h):
    return struct.unpack("<e", struct.pack("<H", h))[0]


class Nif:
    def __init__(self, path, data=None):
        if data is None:
            with open(path, "rb") as f:
                data = f.read()
        r = Reader(data, data.index(b"\n") + 1)
        version, _endian, self.user_version, n = r.take("IBII")
        if version != 0x14020007:
            raise SystemExit("%s: not a 20.2.0.7 nif" % path)
        self.bs_version = r.one("I")
        r.export()
        if self.bs_version > 130:
            r.one("I")
        if self.bs_version < 131:
            r.export()
        r.export()
        if self.bs_version >= 103:
            r.export()
        types = [r.sized() for _ in range(r.one("H"))]
        kinds = [types[i & 0x7FFF] for i in r.take("%dH" % n)]
        sizes = r.take("%dI" % n)
        nstr, _ = r.take("II")
        self.strings = [r.sized() for _ in range(nstr)]
        r.take("%dI" % r.one("I"))
        self.blocks = []
        at = r.at
        for k, s in zip(kinds, sizes):
            self.blocks.append((k, at, s))
            at += s
        self.data = data

    def reader(self, i):
        return Reader(self.data, self.blocks[i][1])

    def string(self, i):
        return self.strings[i] if 0 <= i < len(self.strings) else ""

    def name(self, i):
        """The name of a block that starts with one (NiObjectNET)."""
        return self.string(self.reader(i).one("i"))

    def av_object(self, r):
        """NiObjectNET then NiAVObject (stream 130): name, its transform (translation, 3x3 rows, scale)."""
        name = self.string(r.one("i"))
        r.take("%di" % r.one("I"))  # extra data
        r.one("i")  # controller
        r.one("I")  # flags
        t = r.take("3f")
        rot = r.take("9f")
        s = r.one("f")
        r.one("i")  # collision
        return name, (t, rot, s)

    def nodes(self):
        """Every NiNode (and kin): {name: (parent name or None, (translation, 3x3 rows, scale))}."""
        kinds = ("NiNode", "BSFadeNode", "BSLeafAnimNode", "BSMultiBoundNode", "BSOrderedNode", "BSValueNode")
        out, parent = {}, {}
        for i, (k, _, _) in enumerate(self.blocks):
            if k not in kinds:
                continue
            r = self.reader(i)
            name, xf = self.av_object(r)
            kids = r.take("%di" % r.one("I"))
            out[i] = (name, xf)
            for c in kids:
                if c >= 0:
                    parent[c] = i
        return {name: (out[parent[i]][0] if i in parent and parent[i] in out else None, xf)
                for i, (name, xf) in out.items()}

    def shapes(self):
        out = []
        for i, (kind, _, _) in enumerate(self.blocks):
            if kind in ("BSTriShape", "BSSubIndexTriShape", "BSMeshLODTriShape"):
                out.append(self.shape(i))
        return out

    def shape(self, i):
        r = self.reader(i)
        name, xf = self.av_object(r)
        r.take("4f")  # bounding sphere
        skin, shader, _alpha = r.take("3i")
        desc = r.one("Q")
        ntri = r.one("I") if self.bs_version >= 130 else r.one("H")
        nvert = r.one("H")
        r.one("I")  # data size
        size = (desc & 0xF) * 4
        ofs = {k: ((desc >> (4 * j)) & 0xF) * 4 for j, k in enumerate(
            ("size", "dynamic", "uv", "uv2", "normal", "tangent", "color", "skin", "land", "eye"))}
        flags = desc >> 44
        has = {k: bool(flags & (1 << b)) for b, k in enumerate(
            ("vertex", "uv", "uv2", "normal", "tangent", "color", "skin", "land", "eye", "instance", "full"))}
        full = has["full"] or self.bs_version == 100
        pos, uv, nrm, bones, weights = [], [], [], [], []
        base = r.at
        for v in range(nvert):
            at = base + v * size
            if full:
                pos.append(struct.unpack_from("<3f", self.data, at))
            else:
                pos.append(tuple(half(h) for h in struct.unpack_from("<3H", self.data, at)))
            if has["uv"]:
                uv.append(tuple(half(h) for h in struct.unpack_from("<2H", self.data, at + ofs["uv"])))
            if has["normal"]:
                b = struct.unpack_from("<3B", self.data, at + ofs["normal"])
                nrm.append(tuple(x / 127.5 - 1.0 for x in b))
            if has["skin"]:
                w = struct.unpack_from("<4H", self.data, at + ofs["skin"])
                weights.append(tuple(half(h) for h in w))
                bones.append(struct.unpack_from("<4B", self.data, at + ofs["skin"] + 8))
        r.at = base + nvert * size
        tris = [r.take("3H") for _ in range(ntri)]
        bone_names, skin_to_bone = [], []
        if skin >= 0 and self.blocks[skin][0] == "BSSkin::Instance":
            s = self.reader(skin)
            _root, data = s.take("2i")
            refs = s.take("%di" % s.one("I"))
            bone_names = [self.name(b) for b in refs]
            d = self.reader(data)
            for _ in range(d.one("I")):
                d.take("4f")  # bounding sphere
                rot = d.take("9f")
                t = d.take("3f")
                sc = d.one("f")
                skin_to_bone.append((t, rot, sc))
        textures = []
        if shader >= 0:
            sr = self.reader(shader)
            textures = [self.string(sr.one("i"))]  # the shader's name: a material (.bgsm) path in FO4
        return {"name": name, "transform": xf, "positions": pos, "uvs": uv, "normals": nrm, "triangles": tris,
                "bones": bones, "weights": weights, "bone_names": bone_names, "skin_to_bone": skin_to_bone,
                "material": textures[0] if textures else ""}


def main():
    n = Nif(sys.argv[1])
    kinds = {}
    for k, _, _ in n.blocks:
        kinds[k] = kinds.get(k, 0) + 1
    print("bs version %d, %d blocks: %s" % (n.bs_version, len(n.blocks), kinds))
    for s in n.shapes():
        print("%s: %d vertices, %d triangles, %d bones, material %s" % (
            s["name"], len(s["positions"]), len(s["triangles"]), len(s["bone_names"]), s["material"]))
        print("  bones: " + ", ".join(s["bone_names"]))


if __name__ == "__main__":
    main()
