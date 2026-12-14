"""Compare two bone list files: names, parents, rest heads. Exit 1 when names or parents differ.

    python3 -I code/compare_bones.py OURS.json THEIRS.json [--tol METRES]
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bones as bonelist  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("theirs")
    ap.add_argument("--tol", type=float, default=0.005)
    a = ap.parse_args()
    _, ours = bonelist.load(a.ours)
    _, theirs = bonelist.load(a.theirs)
    o = {b["name"]: b for b in ours}
    t = {b["name"]: b for b in theirs}

    missing = sorted(set(t) - set(o))
    extra = sorted(set(o) - set(t))
    parents = sorted(n for n in set(o) & set(t) if o[n]["parent"] != t[n]["parent"])
    moved = sorted(((math.dist(o[n]["head"], t[n]["head"]), n) for n in set(o) & set(t)), reverse=True)
    moved = [(d, n) for d, n in moved if d > a.tol]

    print("%s: %d bones, %s: %d bones" % (a.ours, len(o), a.theirs, len(t)))
    if missing:
        print("missing (theirs only): " + ", ".join(missing))
    if extra:
        print("extra (ours only): " + ", ".join(extra))
    for n in parents:
        print("parent of %s: ours %s, theirs %s" % (n, o[n]["parent"], t[n]["parent"]))
    for d, n in moved[:20]:
        print("head of %s off by %.4f m" % (n, d))
    if len(moved) > 20:
        print("... %d more heads off" % (len(moved) - 20))
    same = not (missing or extra or parents)
    print("names and parents: " + ("same" if same else "DIFFER"))
    sys.exit(0 if same else 1)


main()
