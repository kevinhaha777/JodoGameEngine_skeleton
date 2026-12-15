"""Fallout 4 .ba2 archives: list and read files, in plain Python (no bpy). GNRL archives (meshes) hold whole
files; DX10 archives (textures) hold a DDS's mip chunks, given back here with a DDS header made for them.

    python3 -I code/ba2.py ARCHIVE.ba2 [PATTERN]             list the files (whose names contain PATTERN)
    python3 -I code/ba2.py ARCHIVE.ba2 NAME OUT              write one file out
"""
import struct
import sys
import zlib

# DXGI formats DX10 archives use -> (DDS fourCC or None for a DX10 header, bytes per 4x4 block or per pixel, block?)
DXGI = {71: (b"DXT1", 8, True), 74: (b"DXT3", 16, True), 77: (b"DXT5", 16, True), 80: (b"ATI1", 8, True),
        83: (b"ATI2", 16, True), 98: (None, 16, True), 87: (None, 4, False), 28: (None, 4, False), 61: (None, 1, False)}


class Ba2:
    def __init__(self, path):
        self.f = open(path, "rb")
        magic, _ver, kind, n, names_at = struct.unpack("<4sI4sIQ", self.f.read(24))
        if magic != b"BTDX":
            raise SystemExit("not a ba2: " + path)
        self.kind = kind
        self.records = []
        if kind == b"GNRL":
            for _ in range(n):
                _h, _ext, _d, _fl, off, packed, size, _a = struct.unpack("<I4sIIQIII", self.f.read(36))
                self.records.append(("gnrl", off, packed, size))
        elif kind == b"DX10":
            for _ in range(n):
                _h, _ext, _d, _u, nchunks, _cs, h, w, mips, fmt, _x = struct.unpack("<I4sIBBHHHBBH", self.f.read(24))
                chunks = [struct.unpack("<QIIHHI", self.f.read(24)) for _ in range(nchunks)]
                self.records.append(("dx10", (w, h, mips, fmt), chunks))
        else:
            raise SystemExit("unknown ba2 kind %r" % kind)
        self.f.seek(names_at)
        self.names = []
        for _ in range(n):
            ln = struct.unpack("<H", self.f.read(2))[0]
            self.names.append(self.f.read(ln).decode("latin-1").replace("\\", "/").lower())
        self.index = {nm: i for i, nm in enumerate(self.names)}

    def read(self, name):
        rec = self.records[self.index[name.replace("\\", "/").lower()]]
        if rec[0] == "gnrl":
            _, off, packed, size = rec
            self.f.seek(off)
            data = self.f.read(packed or size)
            return zlib.decompress(data) if packed else data
        _, (w, h, mips, fmt), chunks = rec
        body = b""
        for off, packed, size, _s, _e, _a in chunks:
            self.f.seek(off)
            data = self.f.read(packed or size)
            body += zlib.decompress(data) if packed else data
        return dds_header(w, h, mips, fmt) + body


def dds_header(w, h, mips, fmt):
    four, unit, block = DXGI.get(fmt, (None, 16, True))
    pitch = max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * unit if block else w * h * unit
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | (0x80000 if block else 0x8)
    pf = struct.pack("<II4sIIIII", 32, 0x4, four or b"DX10", 0, 0, 0, 0, 0)
    head = struct.pack("<4sIIIIII", b"DDS ", 124, flags, h, w, pitch, 0) + struct.pack("<I", mips) + b"\0" * 44
    head += pf + struct.pack("<IIIII", 0x1000 | (0x400008 if mips > 1 else 0), 0, 0, 0, 0)
    if four is None:
        head += struct.pack("<IIIII", fmt, 3, 0, 1, 0)
    return head


def main():
    a = Ba2(sys.argv[1])
    if len(sys.argv) == 4:
        with open(sys.argv[3], "wb") as f:
            f.write(a.read(sys.argv[2]))
        return
    pat = sys.argv[2].lower() if len(sys.argv) > 2 else ""
    for n in a.names:
        if pat in n:
            print(n)


if __name__ == "__main__":
    main()
