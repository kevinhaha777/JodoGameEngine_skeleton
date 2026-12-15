"""What the model system builds, and the manifest an engine swaps parts from (plain Python, no bpy).

    python3 code/manifest.py CATALOG OUT_DIR

writes OUT_DIR/index.json from the catalog, naming only the models built there (doc/MODELS.md, Parts to swap):
bodies, garments by slot with the body limbs each hides, and each weapon in each socket it goes in.
"""
import json
import os
import sys


def entries(cat):
    """Everything built as a character: characters; garments and bodies, each alone, for an engine to layer and
    arm."""
    out = dict(cat["characters"])
    for sec in ("garments", "bodies"):
        out.update({k: v for k, v in cat.get(sec, {}).items() if k != "note"})
    return out


def held_ids(cat):
    """Every weapon in each socket it goes in (its `sockets`; else a shield on the arm, the rest in the right
    hand): id -> (weapon, socket)."""
    out = {}
    for wid, w in cat["weapons"].items():
        if wid == "note":
            continue
        for sk in w.get("sockets") or (["shield_l"] if wid.startswith("shield") else ["grip_r"]):
            out["w_%s_%s" % (wid, sk)] = (wid, sk)
    return out


def index(cat, built):
    """The manifest, for the ids in `built`."""
    bodies = [k for k in cat.get("bodies", {}) if k in built]
    garments = {}
    for k, g in cat.get("garments", {}).items():
        if k == "note" or k not in built:
            continue
        if g.get("slot") == "body":
            bodies.insert(0, k)
        else:
            garments[k] = {"slot": g.get("slot", k), "covers": g.get("covers", [])}
    held = {k: {"weapon": w, "socket": s} for k, (w, s) in held_ids(cat).items() if k in built}
    characters = [k for k in cat["characters"] if k in built]
    return {
        "note": "Written by code/manifest.py: the models in this folder an engine can swap (doc/MODELS.md, Parts "
                "to swap). Each is on the same skeleton: draw a body, any garments over it (hiding the body limbs a "
                "garment covers) and any held weapons, all with the same clip.",
        "bodies": bodies,
        "garments": garments,
        "held": held,
        "characters": characters,
    }


def main():
    cat_path, out_dir = sys.argv[1:3]
    with open(cat_path, encoding="utf-8") as f:
        cat = json.load(f)
    built = {f[:-4] for f in os.listdir(out_dir) if f.endswith(".glb")}
    m = index(cat, built)
    with open(os.path.join(out_dir, "index.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1)
        f.write("\n")
    print("index.json: %d bodies, %d garments, %d held, %d characters"
          % (len(m["bodies"]), len(m["garments"]), len(m["held"]), len(m["characters"])))


if __name__ == "__main__":
    main()
