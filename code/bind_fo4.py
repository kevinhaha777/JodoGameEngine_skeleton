"""Built characters on a mod body's skeleton bound in the pose their mesh was made in, as the game binds them (plain
Python, no bpy).

    python3 -I code/bind_fo4.py CATALOG.json SKELETON_DIR MODELS_DIR [ID...]

code/import_fo4.py moves a mod's mesh from the pose it was made in (FO4's bind pose, an A-pose) to our rest pose
(a T-pose), each vertex by its joints' moves blended by its weights, and writes each joint's move beside the
body's skeleton (SKELETON.bind.json). Bound at our rest, a clip then moves that blended mesh again, so where two
joints meet (shoulders, hips) it is bent twice and does not come back to its shape. Here each catalog entry on
such a skeleton (`skeleton`) gets its mesh back as made (each vertex's blended move undone) and each joint's
inverse bind matrix made to bind it there: at rest it is drawn as before, and a clip moves the mesh as made,
once, by its joints' turns from the pose it was made in, as the game does. Each file is marked (asset extras
`bind`) and not done twice.
"""
import json
import math
import os
import struct
import sys

COMPONENTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
FORMATS = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
# Blender's axes to glTF's: x, z, -y
AXES = [[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]]


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def transpose(a):
    return [list(r) for r in zip(*a)]


def inverse(m):
    """An affine 4x4's inverse."""
    a, b, c = m[0][:3], m[1][:3], m[2][:3]
    det = a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
    inv = [[(b[1] * c[2] - b[2] * c[1]) / det, (a[2] * c[1] - a[1] * c[2]) / det, (a[1] * b[2] - a[2] * b[1]) / det],
           [(b[2] * c[0] - b[0] * c[2]) / det, (a[0] * c[2] - a[2] * c[0]) / det, (a[2] * b[0] - a[0] * b[2]) / det],
           [(b[0] * c[1] - b[1] * c[0]) / det, (a[1] * c[0] - a[0] * c[1]) / det, (a[0] * b[1] - a[1] * b[0]) / det]]
    t = [m[0][3], m[1][3], m[2][3]]
    out = [r + [-sum(r[k] * t[k] for k in range(3))] for r in inv]
    return out + [[0, 0, 0, 1]]


def apply(m, p, w=1.0):
    return [m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3] * w for i in range(3)]


def trs(node):
    if "matrix" in node:
        return transpose([node["matrix"][i:i + 4] for i in range(0, 16, 4)])
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    sx, sy, sz = node.get("scale", [1, 1, 1])
    tx, ty, tz = node.get("translation", [0, 0, 0])
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[0][0] * sx, r[0][1] * sy, r[0][2] * sz, tx], [r[1][0] * sx, r[1][1] * sy, r[1][2] * sz, ty],
            [r[2][0] * sx, r[2][1] * sy, r[2][2] * sz, tz], [0, 0, 0, 1]]


class Glb:
    def __init__(self, path):
        with open(path, "rb") as f:
            d = f.read()
        if d[:4] != b"glTF":
            raise SystemExit("not a .glb: " + path)
        n, = struct.unpack_from("<I", d, 12)
        self.json = json.loads(d[20:20 + n])
        at = 20 + n
        m, kind = struct.unpack_from("<I4s", d, at)
        if kind != b"BIN\0":
            raise SystemExit("no binary chunk: " + path)
        self.bin = bytearray(d[at + 8:at + 8 + m])
        self.path = path

    def view(self, i):
        """An accessor: (format, components, count, where each item starts)."""
        a = self.json["accessors"][i]
        v = self.json["bufferViews"][a["bufferView"]]
        fmt, comps = FORMATS[a["componentType"]], COMPONENTS[a["type"]]
        stride = v.get("byteStride") or struct.calcsize("<%d%s" % (comps, fmt))
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return fmt, comps, a["count"], [start + k * stride for k in range(a["count"])]

    def read(self, i):
        a = self.json["accessors"][i]
        fmt, comps, _, at = self.view(i)
        out = [list(struct.unpack_from("<%d%s" % (comps, fmt), self.bin, p)) for p in at]
        if a.get("normalized"):
            top = float((1 << (8 * struct.calcsize(fmt))) - 1)
            out = [[x / top for x in r] for r in out]
        return out

    def write(self, i, rows):
        fmt, comps, _, at = self.view(i)
        if fmt != "f":
            raise SystemExit("%s: accessor %d is not float" % (self.path, i))
        for p, r in zip(at, rows):
            struct.pack_into("<%df" % comps, self.bin, p, *r)

    def save(self):
        js = json.dumps(self.json, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        bn = bytes(self.bin) + b"\0" * (-len(self.bin) % 4)
        with open(self.path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + 8 + len(bn)))
            f.write(struct.pack("<I4s", len(js), b"JSON") + js)
            f.write(struct.pack("<I4s", len(bn), b"BIN\0") + bn)


def bind(path, moves):
    """Give one file its mesh as made and its joints' binds there; how many vertices were moved back."""
    g = Glb(path)
    js = g.json
    if (js.get("asset", {}).get("extras") or {}).get("bind"):
        return None
    nodes = js["nodes"]
    parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    world = {}

    def at(i):
        if i not in world:
            world[i] = mul(at(parent[i]), trs(nodes[i])) if i in parent else trs(nodes[i])
        return world[i]

    moved = 0
    for skin_i, skin in enumerate(js.get("skins", [])):
        joints = skin["joints"]
        names = [nodes[j].get("name") for j in joints]
        ibm = [transpose([m[k:k + 4] for k in range(0, 16, 4)]) for m in g.read(skin["inverseBindMatrices"])]
        # what a joint's rest times its bind gives (the mesh's place): the same for every joint
        place = [mul(at(j), b) for j, b in zip(joints, ibm)]
        p = place[0]
        if any(abs(a - b) > 1e-4 for q in place for ra, rb in zip(q, p) for a, b in zip(ra, rb)):
            raise SystemExit("%s: its joints bind the mesh in different places" % path)
        # each joint's move in the file's space: glTF's axes, under the armature's node
        top = parent.get(joints[0])
        arm = at(top) if top is not None else [[float(i == k) for k in range(4)] for i in range(4)]
        conv = mul(arm, AXES)
        conv_inv = inverse(conv)
        mv = []
        for n in names:
            m = moves.get(n)
            if m is None:
                mv.append(None)
            else:
                mv.append(mul(mul(conv, [m[k:k + 4] for k in range(0, 16, 4)]), conv_inv))
        p_inv = inverse(p)
        rot = [r[:3] for r in p[:3]]
        for mesh_node in (n for n in nodes if n.get("skin") == skin_i and "mesh" in n):
            for prim in js["meshes"][mesh_node["mesh"]]["primitives"]:
                if prim.get("targets"):
                    raise SystemExit("%s: morph targets: not done" % path)
                att = prim["attributes"]
                pos, ws, jn = g.read(att["POSITION"]), g.read(att["WEIGHTS_0"]), g.read(att["JOINTS_0"])
                nrm = g.read(att["NORMAL"]) if "NORMAL" in att else None
                for k, (x, w, j) in enumerate(zip(pos, ws, jn)):
                    total = sum(w)
                    if not total:
                        continue
                    blend = [[0.0] * 4 for _ in range(4)]
                    for wi, ji in zip(w, j):
                        if wi > 0:
                            m = mv[int(ji)] or [[float(a == b) for b in range(4)] for a in range(4)]
                            for r in range(4):
                                for c in range(4):
                                    blend[r][c] += m[r][c] * wi / total
                    back = inverse(blend)
                    pos[k] = apply(p_inv, apply(back, apply(p, x)))
                    if nrm:
                        n = [sum(rot[i][c] * nrm[k][c] for c in range(3)) for i in range(3)]
                        n = [sum(blend[c][i] * n[c] for c in range(3)) for i in range(3)]
                        n = [sum(rot[c][i] * n[c] for c in range(3)) for i in range(3)]
                        s = math.sqrt(sum(v * v for v in n)) or 1.0
                        nrm[k] = [v / s for v in n]
                    moved += 1
                g.write(att["POSITION"], pos)
                acc = js["accessors"][att["POSITION"]]
                acc["min"] = [min(v[i] for v in pos) for i in range(3)]
                acc["max"] = [max(v[i] for v in pos) for i in range(3)]
                if nrm:
                    g.write(att["NORMAL"], nrm)
        # each joint binds the mesh where it was made: its rest bind, then its move
        new = [b if m is None else mul(mul(mul(b, p_inv), m), p) for b, m in zip(ibm, mv)]
        g.write(skin["inverseBindMatrices"], [[x for col in transpose(b) for x in col] for b in new])
    js.setdefault("asset", {}).setdefault("extras", {})["bind"] = "as made (code/bind_fo4.py)"
    g.save()
    return moved


def main():
    args = sys.argv[1:]
    if len(args) < 3:
        raise SystemExit(__doc__)
    cat_path, skel_dir, models_dir, ids = args[0], args[1], args[2], set(args[3:])
    with open(cat_path, encoding="utf-8") as f:
        cat = json.load(f)
    for section in ("bodies", "garments", "characters"):
        for cid, entry in cat.get(section, {}).items():
            if cid == "note" or not isinstance(entry, dict) or (ids and cid not in ids):
                continue
            skel = entry.get("skeleton")
            moves_path = os.path.join(skel_dir, "%s.bind.json" % skel) if skel else ""
            path = os.path.join(models_dir, cid + ".glb")
            if not (skel and os.path.exists(moves_path) and os.path.exists(path)):
                continue
            with open(moves_path, encoding="utf-8") as f:
                moves = json.load(f)["joints"]
            n = bind(path, moves)
            if n is None:
                print("bound %s: already" % cid)
            else:
                print("bound %s: %d vertices as made, on %s" % (cid, n, skel))


if __name__ == "__main__":
    main()
