"""How Fallout 4's clips turn the arm's twist bones, measured from the game's own clips (plain Python), for
fo4.json's `twist`: our skeleton has none, so the engine turns them from the clip as FO4's clips do.

    python3 -I code/fo4_twist.py [FO4_DATA] [--every N]

FO4's arm: UpperArm -> ForeArm1 -> ForeArm2 -> ForeArm3 -> Hand, and UpperArm -> UpperTwist1 -> UpperTwist2 beside
it. Each clip turns all of them. Here each one's twist about the limb's axis (its turn from rest, split into a
swing and a twist about the axis) is fitted, over every frame of the clips, as a share of a twist our skeleton
has: the forearm's bones as a share of the hand's twist under the forearm (our hand_* under lowerarm_*), the upper
arm's as a share of the upper arm's own twist under the collarbone and of the hand's. Prints each share, how much
of the bone's twist it explains (r2), and the `twist` entries for fo4.json.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ba2  # noqa: E402
import hkx  # noqa: E402


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]


def qinv(q):
    return [-q[0], -q[1], -q[2], q[3]]


def twist(q, axis):
    """The angle q turns about a unit axis (its twist, the swing taken off), in (-pi, pi]."""
    d = q[0] * axis[0] + q[1] * axis[1] + q[2] * axis[2]
    a = 2.0 * math.atan2(d, q[3])
    return (a + math.pi) % (2 * math.pi) - math.pi


def unit(v):
    m = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / m for x in v]


def chain(local, names, frm, to):
    """The turn of `to` in the frame of its ancestor `frm`: the product of the locals between."""
    path = []
    while to != frm:
        path.append(to)
        to = names["parent"][to]
    q = [0.0, 0.0, 0.0, 1.0]
    for b in reversed(path):
        q = qmul(q, local[b])
    return q


def fit(xs, ys):
    """y = k x through the origin: k and how much of y it explains; turns past 120 degrees left out (there a
    twist read as an angle can wrap round)."""
    keep = [(x, y) for x, y in zip(xs, ys) if abs(x) < 2.1 and abs(y) < 2.1]
    xs, ys = [x for x, _ in keep], [y for _, y in keep]
    sxx = sum(x * x for x in xs)
    if not sxx:
        return 0.0, 0.0
    k = sum(x * y for x, y in zip(xs, ys)) / sxx
    syy = sum(y * y for y in ys)
    res = sum((y - k * x) ** 2 for x, y in zip(xs, ys))
    return k, (1.0 - res / syy) if syy else 0.0


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    every = int(sys.argv[sys.argv.index("--every") + 1]) if "--every" in sys.argv else 1
    if "--every" in sys.argv:
        args.remove(str(every))
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "models", "fo4.json"), encoding="utf-8") as f:
        game = [os.path.expanduser(d) for d in json.load(f)["game"]]
    data = args[0] if args else next((d for d in game if os.path.isdir(d)), None)
    if not data:
        raise SystemExit("no Fallout 4 Data folder: give it")
    arc = ba2.Ba2(os.path.join(data, "Fallout4 - Animations.ba2"))
    bones, parents, ref = hkx.skeleton(hkx.Pack(arc.read("meshes/actors/character/characterassets/skeleton.hkx")))
    idx = {n: i for i, n in enumerate(bones)}
    names = {"parent": {n: bones[p] if p >= 0 else None for n, p in zip(bones, parents)}}
    rest = {n: r[1] for n, r in zip(bones, ref)}
    clips = sorted(n for n in arc.index if n.startswith("meshes/actors/character/animations/") and n.endswith(".hkx"))
    clips = clips[::every]
    sides = {s: {k: "%sArm_%s" % (s, k) for k in ("Collarbone", "UpperArm", "UpperTwist1", "UpperTwist2",
                                                   "ForeArm1", "ForeArm2", "ForeArm3", "Hand")} for s in "LR"}
    want = {idx[b] for s in sides.values() for b in s.values()}
    # each limb's axis in its own frame: toward the next joint at rest
    axis = {}
    for s, b in sides.items():
        axis[s, "upper"] = unit(ref[idx[b["ForeArm1"]]][0])
        axis[s, "fore"] = unit(ref[idx[b["ForeArm2"]]][0])
    samples = {s: [] for s in sides}
    read = 0
    for name in clips:
        try:
            clip = hkx.Clip(hkx.Pack(arc.read(name)))
        except (ValueError, KeyError, IndexError, struct_error):
            continue
        tracks = {t: b for t, b in enumerate(clip.tracks) if b in want}
        if len(tracks) < len(want):
            continue
        read += 1
        for f in range(clip.frames):
            pose = clip.pose(f, set(tracks))
            local = dict(rest)
            for t, b in tracks.items():
                local[bones[b]] = pose[t][1]
            for s, b in sides.items():
                def turned(frm, to):
                    now = chain(local, names, frm, to)
                    was = chain(rest, names, frm, to)
                    return qmul(now, qinv(was))  # in frm's frame: from rest to now

                def own(bone):
                    return qmul(qinv(rest[bone]), local[bone])  # in the bone's own frame at rest
                ax_f = axis[s, "fore"]
                ax_u = axis[s, "upper"]
                samples[s].append((
                    twist(turned(b["ForeArm1"], b["Hand"]), ax_f),
                    twist(turned(b["ForeArm1"], b["ForeArm2"]), ax_f),
                    twist(turned(b["ForeArm1"], b["ForeArm3"]), ax_f),
                    twist(own(b["ForeArm1"]), ax_f),
                    twist(own(b["UpperArm"]), ax_u),
                    twist(turned(b["UpperArm"], b["UpperTwist1"]), ax_u),
                    twist(turned(b["UpperArm"], b["UpperTwist2"]), ax_u),
                ))
    print("%d clips, %d frames a side" % (read, len(samples["L"])))
    out = {}
    for s, rows in samples.items():
        hand, f2, f3, f1, upper, t1, t2 = zip(*rows)
        rms = lambda v: math.sqrt(sum(x * x for x in v) / len(v)) * 180 / math.pi  # noqa: E731
        print("%s: twist (rms deg): hand under ForeArm1 %.1f, ForeArm1 under UpperArm %.1f, UpperArm under "
              "Collarbone %.1f, UpperTwist1 %.1f, UpperTwist2 %.1f" % (s, rms(hand), rms(f1), rms(upper), rms(t1), rms(t2)))
        for label, ys in (("ForeArm2", f2), ("ForeArm3", f3)):
            k, r2 = fit(hand, ys)
            print("  %s = %.3f x hand's (r2 %.3f)" % (label, k, r2))
        for label, ys in (("UpperTwist1", t1), ("UpperTwist2", t2)):
            for dname, xs in (("upper arm's own", upper), ("hand's", hand), ("ForeArm1's", f1)):
                k, r2 = fit(xs, ys)
                print("  %s = %.3f x %s (r2 %.3f)" % (label, k, dname, r2))
        out[s] = {
            "fore2": fit(hand, f2)[0], "fore3": fit(hand, f3)[0],
            "up1": fit(upper, t1)[0], "up2": fit(upper, t2)[0],
        }
    print(json.dumps({k: round((out["L"][k] + out["R"][k]) / 2, 3) for k in out["L"]}))


struct_error = __import__("struct").error

if __name__ == "__main__":
    main()
