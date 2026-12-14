"""Bone list file: read, mirror, check. Plain Python (no bpy), shared by the Blender scripts and the checks.

A file is {"name", "bones": [{"name", "parent", "head", "tail", "roll"?}]}, heads and tails in Blender space
(metres, Z up, facing -Y). A bone whose name ends in _l, and that has no _r entry, is mirrored to _r (X negated).
"""
import json


def mirror_name(name):
    return name[:-2] + "_r" if name.endswith("_l") else name


def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("name", ""), expand(data["bones"])


def expand(bones):
    names = {b["name"] for b in bones}
    out = []
    for b in bones:
        out.append(dict(b))
    for b in bones:
        r = mirror_name(b["name"])
        if r != b["name"] and r not in names:
            out.append({
                "name": r,
                "parent": mirror_name(b["parent"]) if b["parent"] else None,
                "head": [-b["head"][0], b["head"][1], b["head"][2]],
                "tail": [-b["tail"][0], b["tail"][1], b["tail"][2]],
                "roll": -b.get("roll", 0.0),
            })
    check(out)
    return out


def check(bones):
    """Unique names, one root, every parent present, no cycle."""
    by = {}
    for b in bones:
        if b["name"] in by:
            raise ValueError("bone twice: " + b["name"])
        by[b["name"]] = b
    roots = [b["name"] for b in bones if not b["parent"]]
    if len(roots) != 1:
        raise ValueError("needs one root, has %s" % roots)
    for b in bones:
        seen, p = set(), b["name"]
        while p:
            if p in seen:
                raise ValueError("cycle at " + p)
            seen.add(p)
            if p not in by:
                raise ValueError("%s: no parent %s" % (b["name"], p))
            p = by[p]["parent"]


def ordered(bones):
    """Parents before children (file order kept otherwise)."""
    by = {b["name"]: b for b in bones}
    done, out = set(), []

    def add(b):
        if b["name"] in done:
            return
        if b["parent"]:
            add(by[b["parent"]])
        done.add(b["name"])
        out.append(b)

    for b in bones:
        add(b)
    return out
