"""Compare the bone nodes of two .glb (or .gltf) files as an engine sees them: local translation, rotation and scale, by name.
Same names, parents and rest transforms mean one file's animations play on the other's skeleton with no retarget.
Plain Python (no bpy). Exit 1 when names or parents differ, or a transform is off by more than the tolerances.

    python3 -I code/compare_gltf.py OURS.glb THEIRS.glb [--tol METRES] [--deg DEGREES] [--part] [--sized]

--part: OURS is a part of THEIRS (first-person arms of the whole body): bones only theirs, and bones only ours
(added at the ends, such as `camera`), are listed but allowed; the bones in both must match.
--sized: OURS is THEIRS made another size (a mod's body: the same bones, each as long as the mod's): bone lengths
may differ, but each bone must point the same way and turn the same, so the same clips play on it.
"""
import argparse
import json
import math
import struct
import sys


def read_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    if path.lower().endswith(".gltf"):
        return json.loads(data)
    magic, _, _ = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise SystemExit("not a .glb: " + path)
    length, kind = struct.unpack_from("<I4s", data, 12)
    if kind != b"JSON":
        raise SystemExit("no JSON chunk: " + path)
    return json.loads(data[20:20 + length])


def bone_nodes(gltf):
    """name -> {parent, t, r, s} for the skin joints, or for every node under the armature when there is no skin."""
    nodes = gltf.get("nodes", [])
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i
    joints = set()
    for skin in gltf.get("skins", []):
        joints.update(skin["joints"])
    if not joints:
        joints = {i for i, n in enumerate(nodes) if "mesh" not in n and "camera" not in n}
    out = {}
    for i in joints:
        n = nodes[i]
        p = parent.get(i)
        out[n.get("name", "#%d" % i)] = {
            "parent": nodes[p].get("name") if p is not None and p in joints else None,
            "t": n.get("translation", [0, 0, 0]),
            "r": n.get("rotation", [0, 0, 0, 1]),
            "s": n.get("scale", [1, 1, 1]),
        }
    return out


def angle(a, b):
    d = abs(sum(x * y for x, y in zip(a, b)))
    return math.degrees(2 * math.acos(min(1.0, d)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("theirs")
    ap.add_argument("--tol", type=float, default=0.001)
    ap.add_argument("--deg", type=float, default=0.1)
    ap.add_argument("--part", action="store_true")
    ap.add_argument("--sized", action="store_true")
    a = ap.parse_args()
    o = bone_nodes(read_glb(a.ours))
    t = bone_nodes(read_glb(a.theirs))
    # the armature node itself has no parent among the joints in a skinless file; compare only shared names
    missing = sorted(set(t) - set(o))
    extra = sorted(set(o) - set(t))
    both = sorted(set(o) & set(t))
    parents = [n for n in both if o[n]["parent"] != t[n]["parent"]]
    if a.sized:
        moved = [(math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(o[n]["t"], t[n]["t"])) /
                                                       (math.hypot(*o[n]["t"]) * math.hypot(*t[n]["t"])))))), n)
                 if math.hypot(*o[n]["t"]) > 1e-6 and math.hypot(*t[n]["t"]) > 1e-6
                 else (abs(math.hypot(*o[n]["t"]) - math.hypot(*t[n]["t"])) * 1000, n) for n in both]
    else:
        moved = [(math.dist(o[n]["t"], t[n]["t"]), n) for n in both]
    turned = [(angle(o[n]["r"], t[n]["r"]), n) for n in both]
    scaled = [(max(abs(x - y) for x, y in zip(o[n]["s"], t[n]["s"])), n) for n in both]

    print("%s: %d bone nodes, %s: %d" % (a.ours, len(o), a.theirs, len(t)))
    if missing:
        print("missing (theirs only): " + ", ".join(missing))
    if extra:
        print("extra (ours only): " + ", ".join(extra))
    for n in parents:
        print("parent of %s: ours %s, theirs %s" % (n, o[n]["parent"], t[n]["parent"]))
    bad = 0
    for what, rows, tol, unit in (("direction" if a.sized else "translation", moved, a.deg if a.sized else a.tol,
                                   "deg" if a.sized else "m"), ("rotation", turned, a.deg, "deg"),
                                  ("scale", scaled, a.tol, "")):
        worst = max(rows) if rows else (0, "-")
        off = [r for r in rows if r[0] > tol]
        bad += len(off)
        print("%s: worst %.5f %s (%s), %d over %.4g" % (what, worst[0], unit, worst[1], len(off), tol))
        for d, n in sorted(off, reverse=True)[:10]:
            print("  %s off by %.5f %s" % (n, d, unit))
    ok = not (parents or bad) and (a.part or not (missing or extra))
    print(("bones as an engine sees them (lengths aside): " if a.sized else "rest pose as an engine sees it: ")
          + ("same" if ok else "DIFFERS"))
    sys.exit(0 if ok else 1)


main()
