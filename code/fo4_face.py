"""A Fallout 4 character's face from the user's own save: the face sculpt the game keeps for the player.
Plain Python (no bpy).

    python3 -I code/fo4_face.py SAVE.fos          # print what the save says of the face

The save (.fos) holds the player's change form (NPC_ 0x7): its head parts, hair colour, morph presets (keys the race
names, morphs of the head's chargen .tri) and face regions (an ID of the race's facial bone regions file and nine
values: position, rotation, scale, each x y z, from -1 to 1 of the region's minima and maxima), and the body's weight
(thin, muscular, fat; `weight_scales`: how much it thickens each skin bone). `deform` puts them on
a head: the morphs from the .tri, then each region's face bones moved, turned and scaled as the game does, the head's
vertices following the face bones they are weighted to (the head's `_facebones` .nif).
"""
import json
import math
import os
import struct
import sys
import zlib


# ---- the save

def _wstr(d, i):
    n, = struct.unpack_from("<H", d, i)
    return d[i + 2:i + 2 + n].decode("latin1"), i + 2 + n


def latest_save(dirs):
    """The newest .fos in the first of `dirs` that has one."""
    for d in dirs:
        d = os.path.expanduser(d)
        if os.path.isdir(d):
            saves = [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".fos")]
            if saves:
                return max(saves, key=os.path.getmtime)
    return None


def read_save(path):
    """The player's face as the save keeps it: {plugins, head_parts: [(plugin, id)], hair_color: (plugin, id),
    morphs: {key: value}, regions: {id: [9 values]}}."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:12] != b"FO4_SAVEGAME":
        raise SystemExit("%s: not a Fallout 4 save" % path)
    hs, = struct.unpack_from("<I", d, 12)
    h = 16
    ver, = struct.unpack_from("<I", d, h)
    w, ht = struct.unpack_from("<II", d, h + hs - 8)
    i = h + hs + w * ht * 4  # past the screenshot
    i += 1  # form version
    _, i = _wstr(d, i)  # game version
    size, = struct.unpack_from("<I", d, i)
    i += 4
    start = i
    plugins = []
    n = d[i]
    i += 1
    for _ in range(n):
        s, i = _wstr(d, i)
        plugins.append(s)
    light = []
    if i < start + size and ver >= 68:
        n, = struct.unpack_from("<H", d, i)
        i += 2
        for _ in range(n):
            s, i = _wstr(d, i)
            light.append(s)
    fid_at, _, _, _, cf_at, _, _, _, _, n_cf = struct.unpack_from("<10I", d, start + size)
    n_fid, = struct.unpack_from("<I", d, fid_at)
    fids = struct.unpack_from("<%dI" % n_fid, d, fid_at + 4)

    def ref(i):
        return _ref3(d, i, fids)

    def named(fid):
        if fid is None:
            return None
        top = fid >> 24
        if top == 0xFE:
            return light[(fid >> 12) & 0xFFF], fid & 0xFFF
        return plugins[top], fid & 0xFFFFFF

    i = cf_at
    player = None
    for _ in range(n_cf):
        fid = ref(i)
        flags, typ, _ = struct.unpack_from("<IBB", d, i + 3)
        i += 9
        fmt = "<" + "BHI"[typ >> 6] * 2
        l1, l2 = struct.unpack_from(fmt, d, i)
        i += struct.calcsize(fmt)
        if fid == 7:
            player = d[i:i + l1]
            if l2:
                player = zlib.decompress(player)
            break
        i += l1
    if player is None:
        raise SystemExit("%s: no player in the save" % path)
    return _face(player, named, ref_in=lambda b, j: _ref3(b, j, fids)), plugins


def _ref3(b, j, fids):
    v = (b[j] << 16) | (b[j + 1] << 8) | b[j + 2]
    kind, idx = v >> 22, v & 0x3FFFFF
    if kind == 0:
        return fids[idx - 1] if 0 < idx <= len(fids) else None
    return idx if kind == 1 else None


def _face(p, named, ref_in):
    """The face in the player's change form: found by its morph and region lists (a count, then key and value; a
    count, then an ID and nine floats), the head parts just before them."""
    # the region list: a count, then entries of an ID (the race's region IDs are 58..519999) and nine floats
    for at in range(len(p) - 8):
        n, = struct.unpack_from("<I", p, at)
        if not 10 <= n <= 400 or at + 4 + n * 40 > len(p):
            continue
        ids = [struct.unpack_from("<I", p, at + 4 + k * 40)[0] for k in range(n)]
        if all(50 <= x < 600000 for x in ids) and len(set(ids)) == n:
            vals = [struct.unpack_from("<9f", p, at + 8 + k * 40) for k in range(n)]
            if all(all(-2.0 <= v <= 2.0 for v in vs) for vs in vals):
                break
    else:
        raise SystemExit("no face regions in the player's record")
    regions = dict(zip(ids, (list(v) for v in vals)))
    # the morph presets just before: a count, then (key, value)
    morphs = {}
    for m in range(1, 64):
        s = at - 4 - 8 * m
        if s >= 0 and struct.unpack_from("<I", p, s)[0] == m:
            pairs = [struct.unpack_from("<If", p, s + 4 + 8 * k) for k in range(m)]
            if all(0x10000 <= k_ and -2 <= v <= 2 for k_, v in pairs):
                morphs = dict(pairs)
                break
    # the tint layers after the regions: a count, then (race tint index u16, colour u32 RGBA, value f32)
    tints = []
    end = at + 4 + n * 40
    for t in range(end, min(end + 64, len(p) - 4)):
        c, = struct.unpack_from("<I", p, t)
        if 0 < c < 4000 and t + 4 + c * 10 <= len(p):
            rows = [struct.unpack_from("<HIf", p, t + 4 + 10 * k) for k in range(c)]
            if all(0 <= v <= 1.0001 for _, _, v in rows):
                tints = [(i, col, v) for i, col, v in rows if v > 0]
                break
    # head parts: a run of 3-byte references to head part records before the morphs
    # the body's weight is the record's end: thin, muscular, fat, together 1
    weight = struct.unpack_from("<3f", p, len(p) - 12)
    if not (all(0 <= w <= 1 for w in weight) and abs(sum(weight) - 1) < 0.01):
        weight = None
    return {"regions": regions, "morphs": morphs, "tints": tints, "weight": weight, "head": p[:at]}


# ---- the race: how the body's weight thickens its bones

def weight_scales(plugin, weight, race=0x13746, female=True):
    """{skin bone: (x, y, z) scale along its own axes} at the body weight (thin, muscular, fat), as the plugin (the
    last one to change the race) has them: each bone's three scales, blended by the weight (x, its length, stays)."""
    out = {}
    for _, fid, subs in records(plugin, {"RACE"}):
        if fid & 0xFFFFFF != race:
            continue
        sex = bone = None
        for st, v in subs:
            if st == "BSMP":
                sex, = struct.unpack("<I", v)
            elif st == "BSMB":
                bone = v.rstrip(b"\0").decode("latin1")
            elif st == "BSMS" and len(v) == 36 and sex == int(female):
                f = struct.unpack("<9f", v)
                out[bone] = tuple(sum(w * f[3 * k + c] for k, w in enumerate(weight)) for c in range(3))
    return out


# ---- the race: its tint layers

def colors(esm, plugin):
    """{form ID: 0xBBGGRR} of the colour records of Fallout4.esm and of `plugin`, whose only master it is."""
    return {fid: struct.unpack("<I", v)[0] & 0xFFFFFF for d in (esm, plugin) for _, fid, subs in records(d, {"CLFM"})
            for st, v in subs if st == "CNAM" and len(v) == 4}


def tint_options(plugin, named, race=0x13746, female=True):
    """The race's tint options as the plugin (the last one to change the race) has them:
    {index: (textures, blend, {colour: blend})}. One texture is a mask the save colours (no alpha of its own), each
    colour (`named`: `colors`) with its blend; three (diffuse, normal, specular, the last two may be empty) a detail
    with its own colour, put on by `blend`. A blend: 0 over, 1 multiply, 2 overlay, 3 soft light, 4 hard light."""
    out = {}
    for _, fid, subs in records(plugin, {"RACE"}):
        if fid & 0xFFFFFF != race:
            continue
        starts = [i for i, (st, _) in enumerate(subs) if st == "NAM0" and i + 1 < len(subs) and subs[i + 1][0] == ("FNAM" if female else "MNAM")]
        if not starts:
            continue
        cur = None
        for st, v in subs[starts[-1]:]:
            if st == "TETI":
                cur = out.setdefault(struct.unpack("<HH", v)[1], [[], 0, {}])
            elif st == "TTET" and cur is not None:
                cur[0].append(v.rstrip(b"\0").decode("latin1"))
            elif st == "TTEB" and cur is not None:
                cur[1], = struct.unpack("<I", v)
            elif st == "TTEC" and cur is not None:
                # a colour: its form, strength, template index, blend
                cur[2].update((named[c], op) for c, _, _, op in struct.iter_unpack("<IfHI", v) if c in named)
    return out


# ---- the race: its morph presets' names

def records(data, want):
    """(type, form ID, [(subrecord, bytes)]) of the records of types `want` in a plugin (.esm/.esp)."""
    def walk(i, end):
        while i < end:
            t = data[i:i + 4]
            if t == b"GRUP":
                sz, = struct.unpack_from("<I", data, i + 4)
                yield from walk(i + 24, i + sz)
                i += sz
                continue
            sz, fl, fid = struct.unpack_from("<III", data, i + 4)
            body = data[i + 24:i + 24 + sz]
            i += 24 + sz
            if t.decode("latin1") not in want:
                continue
            if fl & 0x40000:
                body = zlib.decompress(body[4:])
            subs, j, big = [], 0, None
            while j + 6 <= len(body):
                st = body[j:j + 4].decode("latin1")
                n, = struct.unpack_from("<H", body, j + 4)
                if st == "XXXX":
                    big, = struct.unpack_from("<I", body, j + 6)
                    j += 10
                    continue
                if big is not None:
                    n, big = big, None
                subs.append((st, body[j + 6:j + 6 + n]))
                j += 6 + n
            yield t.decode("latin1"), fid, subs
    yield from walk(0, len(data))


def morph_names(esm, race=0x13746):
    """The race's morph presets: key -> the .tri morph it is (HumanRace in Fallout4.esm)."""
    out = {}
    for _, fid, subs in records(esm, {"RACE"}):
        if fid != race:
            continue
        key = None
        for st, v in subs:
            if st == "MPPI" and len(v) == 4:
                key, = struct.unpack("<I", v)
            elif st == "MPPM" and key is not None:
                out.setdefault(key, v.rstrip(b"\0").decode("latin1"))
                key = None
    return out


# ---- the head's .tri (FRTRI003): its chargen morphs

def read_tri(data):
    """{morph name: [(dx, dy, dz)] per vertex} of a Bethesda .tri (FRTRI003), and its vertex count."""
    if data[:8] != b"FRTRI003":
        raise SystemExit("not a FRTRI003 .tri")
    nv, nt, nq, _, _, nuv, flags, nm, nmod, nadd = struct.unpack_from("<10I", data, 8)
    i = 0x40 + (nv + nadd) * 12 + nt * 12 + nq * 16
    if flags & 1:
        i += nuv * 8 + nt * 12
    morphs = {}
    for _ in range(nm):
        ln, = struct.unpack_from("<I", data, i)
        name = data[i + 4:i + 4 + ln].rstrip(b"\0").decode("latin1")
        i += 4 + ln
        scale, = struct.unpack_from("<f", data, i)
        i += 4
        raw = struct.unpack_from("<%dh" % (nv * 3), data, i)
        i += nv * 6
        morphs[name] = [(raw[k] * scale, raw[k + 1] * scale, raw[k + 2] * scale) for k in range(0, nv * 3, 3)]
    return morphs, nv


# ---- small 4x4 matrices (row-major lists)

def _mat(t, rot, s):
    r = rot
    return [[r[0] * s, r[1] * s, r[2] * s, t[0]],
            [r[3] * s, r[4] * s, r[5] * s, t[1]],
            [r[6] * s, r[7] * s, r[8] * s, t[2]],
            [0, 0, 0, 1]]


def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _inv(m):
    # affine inverse
    a = [row[:3] for row in m[:3]]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    inv = [[(a[(j + 1) % 3][(i + 1) % 3] * a[(j + 2) % 3][(i + 2) % 3]
             - a[(j + 1) % 3][(i + 2) % 3] * a[(j + 2) % 3][(i + 1) % 3]) / det for j in range(3)] for i in range(3)]
    t = [-sum(inv[i][k] * m[k][3] for k in range(3)) for i in range(3)]
    return [inv[0] + [t[0]], inv[1] + [t[1]], inv[2] + [t[2]], [0, 0, 0, 1]]


def _apply(m, p):
    return tuple(m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3] for i in range(3))


def _euler(deg):
    x, y, z = (math.radians(v) for v in deg)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    rx = [[1, 0, 0, 0], [0, cx, -sx, 0], [0, sx, cx, 0], [0, 0, 0, 1]]
    ry = [[cy, 0, sy, 0], [0, 1, 0, 0], [-sy, 0, cy, 0], [0, 0, 0, 1]]
    rz = [[cz, -sz, 0, 0], [sz, cz, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
    return _mul(_mul(rx, ry), rz)


# ---- the face on a head

def bone_offsets(regions_file, regions):
    """Each face bone's local change, summed over the regions: {bone: (position, rotation deg, scale)}."""
    table = {e["ID"]: e for e in regions_file}
    out = {}
    for rid, vals in regions.items():
        e = table.get(rid)
        if not e:
            continue
        for b in e.get("BonesA") or []:
            name = "skin_" + b["Bone"] if not b["Bone"].startswith("skin_") else b["Bone"]
            pos, rot, scl = out.setdefault(name, ([0.0] * 3, [0.0] * 3, [0.0] * 3))
            for k, (part, acc) in enumerate((("Position", pos), ("Rotation", rot), ("Scale", scl))):
                for a, axis in enumerate("xyz"):
                    v = vals[k * 3 + a]
                    lim = b["Maxima" if v > 0 else "Minima"][part][axis]
                    acc[a] += abs(v) * lim
    return out


def deform(positions, morphs, tri, facebones, skeleton, offsets):
    """The head's vertices with the save's face: the chargen morphs (`morphs`: name -> value) from `tri`, then the
    face bones moved by `offsets` (bone_offsets), each vertex by its weights in `facebones` (the head's
    `_facebones` shape, same vertices), the bones' rest from `skeleton` (nif nodes: name -> (parent, transform))."""
    out = [list(p) for p in positions]
    for name, v in morphs.items():
        for k, dlt in enumerate(tri.get(name, [])):
            for a in range(3):
                out[k][a] += dlt[a] * v
    # each bone's world transform at rest and as the face has it
    rest_w, face_w = {}, {}

    def world(name, posed):
        cache = face_w if posed else rest_w
        if name in cache:
            return cache[name]
        parent, (t, rot, s) = skeleton[name]
        local = _mat(t, rot, s)
        if posed and name in offsets:
            pos, deg, scl = offsets[name]
            if not scl[1] and not scl[2]:
                scl = [scl[0]] * 3  # the regions scale a bone whole (only x is given)
            dm = _mul(_mul([[1, 0, 0, pos[0]], [0, 1, 0, pos[1]], [0, 0, 1, pos[2]], [0, 0, 0, 1]], _euler(deg)),
                      [[1 + scl[0], 0, 0, 0], [0, 1 + scl[1], 0, 0], [0, 0, 1 + scl[2], 0], [0, 0, 0, 1]])
            local = _mul(local, dm)
        m = _mul(world(parent, posed), local) if parent in skeleton else local
        cache[name] = m
        return m

    # in the shape's own space: to the bone by its skin transform, moved as the face has it, back
    moves = {}
    for b, (t, rot, sc) in zip(facebones["bone_names"], facebones["skin_to_bone"]):
        if b in skeleton:
            stb = _mat(t, rot, sc)
            moves[b] = _mul(_inv(stb), _mul(_mul(_inv(world(b, False)), world(b, True)), stb))
    for k, (bs, ws) in enumerate(zip(facebones["bones"], facebones["weights"])):
        tot = [0.0, 0.0, 0.0]
        wsum = 0.0
        for bi, w in zip(bs, ws):
            name = facebones["bone_names"][bi]
            if w <= 0 or name not in moves:
                continue
            q = _apply(moves[name], out[k])
            for a in range(3):
                tot[a] += q[a] * w
            wsum += w
        if wsum > 0:
            rest = 1.0 - wsum
            out[k] = [tot[a] + out[k][a] * rest for a in range(3)]
    return [tuple(p) for p in out]


def main():
    face, plugins = read_save(sys.argv[1])
    print("plugins:", ", ".join(plugins))
    print("morph presets:", {hex(k): round(v, 3) for k, v in face["morphs"].items()})
    print("body weight (thin, muscular, fat):", face["weight"] and [round(w, 3) for w in face["weight"]])
    print("regions: %d" % len(face["regions"]))
    for rid, v in sorted(face["regions"].items()):
        print("  %d: %s" % (rid, " ".join("%.2f" % x for x in v)))


if __name__ == "__main__":
    main()
