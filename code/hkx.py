"""Havok 2014 packfiles as Fallout 4 has them (.hkx, 64-bit, little endian): its skeleton and its spline-compressed
clips, in plain Python. Only what FO4's clips use: 8/16-bit positions and scales, 40/48-bit rotations.

    python3 -I code/hkx.py FILE.hkx [SKELETON.hkx]   # what the file holds; a clip's first frame by bone name
"""
import math
import struct
import sys


class Pack:
    """A packfile's data section: its objects by class, pointers by fixups."""

    def __init__(self, d):
        self.d = d
        if struct.unpack_from("<II", d, 0) != (0x57E0E057, 0x10C0C010):
            raise ValueError("not a Havok packfile")
        version, = struct.unpack_from("<i", d, 12)
        nsec, = struct.unpack_from("<i", d, 20)
        self.version = d[40:56].split(b"\0")[0].decode()
        maxpred, predsz = struct.unpack_from("<hh", d, 60)
        at = 64 + (predsz if maxpred != -1 else 0)
        sec = {}
        for _ in range(nsec):
            name = d[at:at + 20].split(b"\0")[0].decode()
            start, lf, gf, vf, _ex, _im, end = struct.unpack_from("<7I", d, at + 20)
            sec[name] = (start, lf, gf, vf, end)
            at += 64 if version >= 11 else 48
        start, lf, _, _, _ = sec["__classnames__"]
        names, p = {}, start
        while p + 5 < start + lf and d[p + 4] == 9:
            e = d.index(b"\0", p + 5)
            names[p + 5 - start] = d[p + 5:e].decode()
            p = e + 1
        start, lf, gf, vf, end = sec["__data__"]
        self.base = start
        self.fix = {}
        for q in range(start + lf, min(start + gf, len(d)) - 7, 8):
            s, t = struct.unpack_from("<II", d, q)
            if s != 0xFFFFFFFF:
                self.fix[s] = t
        for q in range(start + gf, min(start + vf, len(d)) - 11, 12):
            s, _, t = struct.unpack_from("<III", d, q)
            if s != 0xFFFFFFFF:
                self.fix[s] = t
        self.objects = []
        for q in range(start + vf, min(start + end, len(d)) - 11, 12):
            s, _, t = struct.unpack_from("<III", d, q)
            if s != 0xFFFFFFFF:
                self.objects.append((s, names.get(t, "?")))
        self.objects.sort()

    def of(self, cls):
        return [o for o, c in self.objects if c == cls]

    def i32(self, off):
        return struct.unpack_from("<i", self.d, self.base + off)[0]

    def f32(self, off):
        return struct.unpack_from("<f", self.d, self.base + off)[0]

    def ptr(self, off):
        return self.fix.get(off)

    def string(self, off):
        p = self.ptr(off)
        if p is None:
            return None
        a = self.base + p
        return self.d[a:self.d.index(b"\0", a)].decode("latin1")

    def array(self, off):
        """An hkArray: (where its items are, how many)."""
        return self.ptr(off), self.i32(off + 8)

    def raw(self, off, n):
        return self.d[self.base + off:self.base + off + n]


def skeleton(pack):
    """The first hkaSkeleton: (bone names, parent indices, reference pose [(t, q, s)] in parent space; q is xyzw)."""
    o = pack.of("hkaSkeleton")[0]
    at, n = pack.array(o + 40)
    names = [pack.string(at + 16 * i) for i in range(n)]
    at, _ = pack.array(o + 24)
    parents = list(struct.unpack_from("<%dh" % n, pack.d, pack.base + at))
    at, _ = pack.array(o + 56)
    ref = []
    for i in range(n):
        v = struct.unpack_from("<12f", pack.d, pack.base + at + 48 * i)
        ref.append((v[0:3], v[4:8], v[8:11]))
    return names, parents, ref


def root_motion(pack):
    """A clip's root motion (its hkaDefaultAnimatedReferenceFrame): [(x, y, z, turn)] a sample a frame, from where
    it starts; [] without one."""
    o = pack.of("hkaDefaultAnimatedReferenceFrame")
    if not o:
        return []
    at, n = pack.array(o[0] + 72)
    return [struct.unpack_from("<4f", pack.d, pack.base + at + 16 * i) for i in range(n or 0)]


def _align(p, n):
    return (p + n - 1) // n * n


def _span(n, p, u, knots):
    """The knot span of u (The NURBS Book, A2.1): n+1 control points, degree p."""
    if u >= knots[n + 1]:
        return n
    if u <= knots[p]:
        return p
    low, high = p, n + 1
    mid = (low + high) // 2
    while u < knots[mid] or u >= knots[mid + 1]:
        if u < knots[mid]:
            high = mid
        else:
            low = mid
        mid = (low + high) // 2
    return mid


def _basis(i, u, p, knots):
    """The p+1 nonzero basis functions at u in span i (The NURBS Book, A2.2)."""
    out, left, right = [1.0] + [0.0] * p, [0.0] * (p + 1), [0.0] * (p + 1)
    for j in range(1, p + 1):
        left[j] = u - knots[i + 1 - j]
        right[j] = knots[i + j] - u
        saved = 0.0
        for r in range(j):
            den = right[r + 1] + left[j - r]
            t = out[r] / den if den else 0.0
            out[r] = saved + right[r + 1] * t
            saved = left[j - r] * t
        out[j] = saved
    return out


def _spline(curve, u):
    n, p, knots, points = curve
    if n == 0 or p == 0:
        return points[min(int(u), n)] if p == 0 else points[0]
    i = _span(n, p, u, knots)
    w = _basis(i, u, p, knots)
    dim = len(points[0])
    return [sum(w[r] * points[i - p + r][k] for r in range(p + 1)) for k in range(dim)]


_FRACTAL40 = 0.000345436  # sqrt(1/2) / 2047
_FRACTAL48 = 0.000043161  # sqrt(1/2) / 16383


def _quat(b, kind):
    """A quantized rotation: the three smallest parts and which part was left out (its sign, by `invert`)."""
    if kind == 1:  # 40 bits: 3 x 12, 2 for the part left out, 1 for its sign
        v = int.from_bytes(b[:5], "little")
        c = [((v >> (12 * k)) & 0xFFF) - 2047 for k in range(3)]
        c = [x * _FRACTAL40 for x in c]
        shift, invert = (v >> 36) & 3, (v >> 38) & 1
    elif kind == 2:  # 48 bits: 3 x 15, the part left out in the top bits of the first two, its sign in the third's
        x, y, z = struct.unpack("<3H", b[:6])
        shift = ((y >> 14) & 2) | ((x >> 15) & 1)
        invert = (z >> 15) & 1
        c = [((k & 0x7FFF) - 16383) * _FRACTAL48 for k in (x, y, z)]
    else:
        raise ValueError("rotation quantization %d: not one FO4 uses" % kind)
    w = math.sqrt(max(0.0, 1.0 - sum(x * x for x in c)))
    if invert:
        w = -w
    c.insert(shift, w)
    return c


_QSIZE = {1: 5, 2: 6}
_QALIGN = {1: 1, 2: 2}


class Clip:
    """An hkaSplineCompressedAnimation: `tracks` (the bone index of each transform track), `frames`, `fps`;
    pose(f): each track's (t, q, s) at frame f."""

    def __init__(self, pack):
        a = pack.of("hkaSplineCompressedAnimation")[0]
        self.duration = pack.f32(a + 20)
        ntt = pack.i32(a + 24)
        self.frames = pack.i32(a + 56)
        nblocks = pack.i32(a + 60)
        self.per_block = pack.i32(a + 64)
        mqs = pack.i32(a + 68)
        self.fps = 1.0 / pack.f32(a + 80)
        boff, _ = pack.array(a + 88)
        blocks = struct.unpack_from("<%dI" % nblocks, pack.d, pack.base + boff)
        dat, size = pack.array(a + 152)
        self.data = pack.raw(dat, size)
        self.tracks = list(range(ntt))
        for b in pack.of("hkaAnimationBinding"):
            at, n = pack.array(b + 32)
            if at is not None and n:
                self.tracks = list(struct.unpack_from("<%dh" % n, pack.d, pack.base + at))
        self.blocks = [self._block(o, ntt, mqs) for o in blocks]

    def _block(self, start, ntt, mqs):
        d = self.data
        masks = [d[start + 4 * t:start + 4 * t + 4] for t in range(ntt)]
        p = start + mqs
        out = []
        for qt, pt, rt, st in masks:
            pos, p = self._vector(p, pt, qt & 3, 0.0)
            rot, p = self._rotation(p, rt, (qt >> 2) & 15)
            scl, p = self._vector(p, st, (qt >> 6) & 3, 1.0)
            out.append((pos, rot, scl))
        return out

    def _head(self, p):
        n, deg = struct.unpack_from("<HB", self.data, p)
        knots = list(self.data[p + 3:p + 3 + n + deg + 2])
        return n, deg, knots, p + 3 + n + deg + 2

    def _vector(self, p, flags, quant, default):
        """Three parts, each static, a spline or the default: ("c", [x, y, z]) or ("s", curve, [static or None])."""
        d = self.data
        if flags & 0xF0:
            n, deg, knots, p = self._head(p)
            p = _align(p, 4)
            ranges, fixed = [], [default] * 3
            for k in range(3):
                if flags & (0x10 << k):
                    ranges.append((k,) + struct.unpack_from("<2f", d, p))
                    p += 8
                elif flags & (1 << k):
                    fixed[k] = struct.unpack_from("<f", d, p)[0]
                    p += 4
            size, top = (2, 65535.0) if quant == 1 else (1, 255.0)
            points = []
            for _ in range(n + 1):
                pt = []
                for _k, lo, hi in ranges:
                    v = struct.unpack_from("<H" if size == 2 else "<B", d, p)[0]
                    p += size
                    pt.append(lo + (hi - lo) * v / top)
                points.append(pt)
            p = _align(p, 4)
            return ("s", (n, deg, knots, points), ranges, fixed), p
        fixed = [default] * 3
        for k in range(3):
            if flags & (1 << k):
                fixed[k] = struct.unpack_from("<f", d, p)[0]
                p += 4
        return ("c", fixed), _align(p, 4)

    def _rotation(self, p, flags, quant):
        d = self.data
        if flags & 0xF0:
            n, deg, knots, p = self._head(p)
            p = _align(p, _QALIGN[quant])
            points = []
            for _ in range(n + 1):
                points.append(_quat(d[p:p + _QSIZE[quant]], quant))
                p += _QSIZE[quant]
            return ("s", (n, deg, knots, points)), _align(p, 4)
        if flags & 0x0F:
            p = _align(p, _QALIGN[quant])
            q = _quat(d[p:p + _QSIZE[quant]], quant)
            return ("c", q), _align(p + _QSIZE[quant], 4)
        return ("c", [0.0, 0.0, 0.0, 1.0]), _align(p, 4)

    def pose(self, frame, only=None):
        """Each track's (t, q, s) at a frame (0 .. frames-1), blocks sharing their edge frame; `only`: the track
        numbers to read (the others None)."""
        step = self.per_block - 1
        b = min(int(frame) // step, len(self.blocks) - 1)
        u = frame - b * step
        out = []
        for k, (pos, rot, scl) in enumerate(self.blocks[b]):
            out.append((_vec(pos, u), _rot(rot, u), _vec(scl, u)) if only is None or k in only else None)
        return out


def _vec(v, u):
    if v[0] == "c":
        return list(v[1])
    _, curve, ranges, fixed = v
    got = _spline(curve, u)
    out = list(fixed)
    for (k, _lo, _hi), x in zip(ranges, got):
        out[k] = x
    return out


def _rot(r, u):
    if r[0] == "c":
        return list(r[1])
    q = _spline(r[1], u)
    m = math.sqrt(sum(x * x for x in q)) or 1.0
    return [x / m for x in q]


def main():
    with open(sys.argv[1], "rb") as f:
        p = Pack(f.read())
    print(p.version, sorted({c for _, c in p.objects}))
    if p.of("hkaSkeleton"):
        names, parents, _ = skeleton(p)
        print("%d bones: %s" % (len(names), ", ".join(names)))
    if p.of("hkaSplineCompressedAnimation"):
        c = Clip(p)
        print("%d tracks, %d frames at %g fps, %d blocks" % (len(c.tracks), c.frames, c.fps, len(c.blocks)))
        if len(sys.argv) > 2:
            with open(sys.argv[2], "rb") as f:
                names, _, _ = skeleton(Pack(f.read()))
            for i, (t, q, s) in zip(c.tracks, c.pose(0)):
                print("  %-24s t %s q %s" % (names[i], [round(x, 3) for x in t], [round(x, 3) for x in q]))


if __name__ == "__main__":
    main()
