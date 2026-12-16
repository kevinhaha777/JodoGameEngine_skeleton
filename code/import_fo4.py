"""Blender script: Fallout 4 models (code/models/fo4.json) onto our skeleton, one .glb each.

    blender --background --factory-startup --python code/import_fo4.py -- \
        SKELETON.blend FO4.json MODS_DIR OUT_DIR [ID...]

Each shape of a .nif (code/nif.py) is posed from its own bind pose to our rest pose: the FO4 space turned to ours
(facing -Y, the pelvis at our pelvis's height), then each of our bones' FO4 bones moved so their joint sits on ours,
turned so the bone points the way ours does, and scaled whole to our length (each part keeps its shape); a vertex is moved by its
weights' blend of those. The weights go to our bones as fo4.json maps them, so the model is bound to our
skeleton at rest and plays UAL's clips with no retarget.
"""
import json
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ba2  # noqa: E402
import fo4_face  # noqa: E402
import nif  # noqa: E402

TEXTURE_SIZE = 2048


METRE = None  # FO4 units a metre, from fo4.json's `metre`
PLACE = ()  # fo4.json's `place`: joints put where the mod body has them (size_skeleton)
TORSO = None  # fo4.json's `torso`: our bones scaled as one part when our skeleton is made a body's size
SKELETONS = None  # where a body's skeleton is written (beside ours)
TWIST = {}  # fo4.json's `twist`, both sides: joints ours lacks that FO4's clips turn, added under ours


def save_skeleton(ours, name):
    """Our skeleton at a body's size, as ours is kept: NAME.blend (the armature alone, for assemble.py) and
    NAME.glb (to compare)."""
    for o in list(bpy.data.objects):
        if o is not ours:
            bpy.data.objects.remove(o, do_unlink=True)
    base = os.path.join(SKELETONS, name)
    bpy.ops.wm.save_as_mainfile(filepath=base + ".blend", copy=True)
    bpy.ops.object.select_all(action="DESELECT")
    ours.select_set(True)
    bpy.ops.export_scene.gltf(filepath=base + ".glb", export_format="GLB", use_selection=True,
                              export_animations=False, export_extras=True)


def save_bind(moves, name):
    """NAME.bind.json beside the skeleton: for each joint, the move (4x4, rows, the armature's space) from where
    the body's mesh is made (FO4's bind pose, in our axes and size) to our rest, as the vertices on that joint
    were moved. code/bind_fo4.py gives the built characters back the mesh as made and binds it there, so a joint
    turns it from the pose it was made in, as the game does, not from ours."""
    out = {}
    for b, (h0, h1, rot, stretch, _) in sorted(moves.items()):
        m = Matrix.Translation(h1) @ (rot * stretch).to_4x4() @ Matrix.Translation(-h0)
        out[b] = [round(x, 7) for row in m for x in row]
    with open(os.path.join(SKELETONS, name + ".bind.json"), "w", encoding="utf-8") as f:
        json.dump({"note": save_bind.__doc__.split("\n")[0] + " (code/import_fo4.py)", "joints": out}, f, indent=1)


def mirror(name):
    for a, b in (("LArm_", "RArm_"), ("LLeg_", "RLeg_"), ("LBreast", "RBreast"), ("LButt", "RButt"), ("L_", "R_")):
        if name.startswith(a):
            return b + name[len(a):]
    return name


def full_twist(twist):
    """fo4.json's `twist` with the right side made from the left."""
    out = dict(twist)
    r = lambda n: n[:-2] + "_r" if n.endswith("_l") else n  # noqa: E731
    for name, t in twist.items():
        if name.endswith("_l"):
            out.setdefault(r(name), dict(t, parent=r(t["parent"]), of=r(t["of"]), **{"from": [mirror(n) for n in t["from"]]}))
    return out


def add_twists(ours, moves, heads, to_ours):
    """The `twist` joints the body has: each under its parent, where FO4 has it along the parent's length,
    turned as the parent, moving its vertices as the parent's; `twist` on the bone (the joint's glTF extras) says
    how the engine turns it. Returns {FO4 bone: twist joint} for the weights."""
    made = {}
    bpy.context.view_layer.objects.active = ours
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ours.data.edit_bones
    for name, t in sorted(TWIST.items()):
        first = next((n for n in t["from"] if n in heads), None)
        if not first or t["parent"] not in moves or t["parent"] not in eb:
            continue
        par = eb[t["parent"]]
        h0, h1, rot, stretch, _ = moves[t["parent"]]
        at = h1 + rot @ (to_ours(heads[first]) - h0) * stretch
        ax = par.tail - par.head
        u = max(0.05, min(0.95, (at - par.head).dot(ax) / ax.length_squared))
        e = eb.get(name) or eb.new(name)
        e.head = par.head + ax * u
        e.tail = e.head + ax * 0.1
        e.roll = par.roll
        e.parent = par
        e.use_connect = False
        made[name] = t
    bpy.ops.object.mode_set(mode="OBJECT")
    owner = {}
    for name, t in made.items():
        ours.pose.bones[name]["twist"] = {"of": t["of"], "share": t["share"]}
        moves[name] = moves[t["parent"]]
        owner.update({n: name for n in t["from"]})
    return owner


def full_map(bones):
    out = dict(bones)
    for ours, m in bones.items():
        if ours.endswith("_l"):
            r = {"from": [mirror(n) for n in m["from"]]}
            if "aim" in m:
                r["aim"] = mirror(m["aim"])
            for k in ("with", "at"):
                if k in m:
                    r[k] = m[k] if isinstance(m[k], str) else [w[:-2] + "_r" if w.endswith("_l") else w for w in m[k]]
            out.setdefault(ours[:-2] + "_r", r)
    return out


class Sources:
    """A file named in fo4.json: a path under the mods folder (`ARCHIVE.ba2:PATH` for one in a mod's archive), or
    `game:PATH`, found as the game finds it in its `Data` folder (the first of fo4.json's `game` that exists, or
    JODO_FO4): a loose file first, then the mods' archives, then the game's own (`Fallout4 - *.ba2`)."""

    def __init__(self, mods, game_dirs, cache):
        self.mods, self.cache = mods, cache
        dirs = [os.environ["JODO_FO4"]] if os.environ.get("JODO_FO4") else []
        dirs += [os.path.expanduser(d) for d in game_dirs]
        self.game = next((d for d in dirs if os.path.isdir(d)), None)
        self.loose, self.archives = {}, []
        if self.game:
            for root, _, files in os.walk(self.game):
                for f in files:
                    full = os.path.join(root, f)
                    self.loose[os.path.relpath(full, self.game).replace(os.sep, "/").lower()] = full
            names = sorted(f for f in os.listdir(self.game) if f.lower().endswith(".ba2"))
            mods_first = [f for f in names if not f.startswith("Fallout4 - ")] + [f for f in names if f.startswith("Fallout4 - ")]
            self.archive_names = mods_first
        self.opened = {}

    def find(self, name):
        """Where a `game:` file is: ("loose", path) or ("ba2", archive), or None."""
        inner = name[5:].lower()
        if inner in self.loose:
            return "loose", self.loose[inner]
        for a in getattr(self, "archive_names", []):
            if a not in self.opened:
                try:
                    self.opened[a] = ba2.Ba2(os.path.join(self.game, a))
                except SystemExit:
                    self.opened[a] = None
            arc = self.opened[a]
            if arc and inner in arc.index:
                return "ba2", a
        return None

    def in_archive(self, name):
        """A mod's archive and the file in it, for `ARCHIVE.ba2:PATH`; None for a loose file."""
        at = name.lower().find(".ba2:")
        if at < 0:
            return None
        a = os.path.join(self.mods, name[:at + 4])
        if a not in self.opened:
            self.opened[a] = ba2.Ba2(a) if os.path.exists(a) else None
        return self.opened[a], name[at + 5:].lower()

    def exists(self, name):
        if name.startswith("game:"):
            return bool(self.game) and self.find(name) is not None
        arc = self.in_archive(name)
        if arc:
            return arc[0] is not None and arc[1] in arc[0].index
        return os.path.exists(os.path.join(self.mods, name))

    def data(self, name):
        arc = None if name.startswith("game:") else self.in_archive(name)
        if arc:
            return arc[0].read(arc[1])
        if not name.startswith("game:"):
            with open(os.path.join(self.mods, name), "rb") as f:
                return f.read()
        kind, where = self.find(name)
        if kind == "loose":
            with open(where, "rb") as f:
                return f.read()
        return self.opened[where].read(name[5:])

    def path(self, name):
        """A file Blender can open: a loose file as it is, an archived one written to the cache."""
        arc = None if name.startswith("game:") else self.in_archive(name)
        if not name.startswith("game:") and not arc:
            return os.path.join(self.mods, name)
        if not arc:
            kind, where = self.find(name)
            if kind == "loose":
                return where
        inner = arc[1] if arc else name[5:]
        out = os.path.join(self.cache, inner.replace("/", "_"))
        if not os.path.exists(out):
            os.makedirs(self.cache, exist_ok=True)
            with open(out, "wb") as f:
                f.write(self.data(name))
        return out


def binds(shape):
    """Each FO4 bone's head in the shape's space (the skin-to-bone transform undone)."""
    out = {}
    for n, (t, r, s) in zip(shape["bone_names"], shape["skin_to_bone"]):
        rot = Matrix((r[0:3], r[3:6], r[6:9]))
        out[n] = -(rot.transposed() @ Vector(t)) / s
    return out


def rotation_between(a, b):
    a, b = a.normalized(), b.normalized()
    return a.rotation_difference(b).to_matrix()


def bone_moves(ours, bones, heads, to_ours):
    """Each of our bones' move from where the body has its joint to ours: (h0, h1, rot, stretch, axis), h0 the
    body's joint (`heads[first of from]`, made ours by `to_ours`), h1 ours, rot the turn from the body's bone (to
    its `aim`) to ours, stretch our length over the body's. `bones` as fo4.json's (also code/import_vrm.py's)."""
    # each of our bones: where the body's bone is, how it turns and scales
    moves = {}
    for b in ours.data.bones:
        m = bones.get(b.name)
        first = next((n for n in (m or {}).get("from", []) if n in heads), None)
        if not first:
            continue
        h0, h1 = to_ours(heads[first]), b.head_local.copy()  # a copy: edit mode remakes the bones
        rot, stretch, axis = Matrix.Identity(3), 1.0, None
        aim = (m or {}).get("aim")
        child = next((c for c in ours.data.bones if c.name in bones and aim in bones[c.name]["from"]), None)
        if aim in heads and child is not None:
            d0 = to_ours(heads[aim]) - h0
            d1 = child.head_local - h1
            rot = rotation_between(d0, d1)
            stretch = d1.length / max(d0.length, 1e-6)
            axis = d1.normalized()
        moves[b.name] = (h0, h1, rot, stretch, axis)
    # a bone placed by others (`at`: the pelvis by the hip joints, where the legs meet the torso) moves as
    # their middle does
    for b, m in bones.items():
        if m.get("at") and b in moves and all(a in moves for a in m["at"]):
            h0 = sum((moves[a][0] for a in m["at"]), Vector()) / len(m["at"])
            h1 = sum((moves[a][1] for a in m["at"]), Vector()) / len(m["at"])
            moves[b] = (h0, h1) + moves[b][2:]
    # bones that move as another (`with`: the torso, one part) take its move
    for b, m in bones.items():
        if m.get("with") and b in moves and m["with"] in moves:
            moves[b] = moves[m["with"]]
    # bones with no aim turn as their nearest posed parent
    for b in ours.data.bones:
        if b.name in moves and moves[b.name][2] == Matrix.Identity(3) and b.parent and not bones.get(b.name, {}).get("with"):
            p = b.parent
            while p and (p.name not in moves or moves[p.name][2] == Matrix.Identity(3)):
                p = p.parent
            if p:
                h0, h1, _, _, _ = moves[b.name]
                moves[b.name] = (h0, h1, moves[p.name][2], 1.0, None)
    return moves


def size_skeleton(ours, bones, torso, fo4, place=()):
    """Our skeleton made the mod body's size, part by part: each bone still turns as ours, so the same clips
    play on it, but is as long as the body's. The torso (`torso`: the bones between the pelvis and the neck, which
    FO4 splits otherwise) is one part, scaled whole to the body's pelvis-to-neck height; every other bone FO4 has
    is as long as FO4's; the rest (finger tips, toes' ends) as their parent is scaled. The pelvis is at the
    body's height. The joints in `place` (where a limb leaves the torso: shoulders, neck, hips; and the head's)
    are where the body has them, moved as the torso is (by the hips' middle), so the limb turns where its mesh
    does and the neck keeps the body's lean (on ours, more upright, the head tips back and the neck shows long).
    `fo4`: our bone -> its FO4 joint, in our space, at the mod's size."""
    rest = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in ours.data.bones}
    top = rest["neck_01"][0] - rest["pelvis"][0]
    t_scale = (fo4["neck_01"] - fo4["pelvis"]).length / top.length
    order = sorted(ours.data.bones, key=lambda b: len(b.parent_recursive))

    def heads(at):
        head, scale = {}, {}
        for b in order:
            h, _ = rest[b.name]
            p = b.parent.name if b.parent else None
            if p is None:
                head[b.name], scale[b.name] = h.copy(), 1.0
                continue
            off = h - rest[p][0]
            if b.name in at:
                head[b.name] = at[b.name]
            elif b.name == "pelvis":
                head[b.name] = head[p] + off * (fo4["pelvis"].z - head[p].z) / off.z
            elif b.name in torso:
                head[b.name] = head[p] + off * t_scale
            elif b.name in fo4 and p in fo4 and off.length > 1e-6:
                head[b.name] = head[p] + off.normalized() * (fo4[b.name] - fo4[p]).length
            else:
                head[b.name] = head[p] + off * scale[p]
            # how this bone's own length scales: its aimed child's, else its parent's
            aim = bones.get(b.name, {}).get("aim")
            kid = next((c.name for c in b.children if aim and aim in bones.get(c.name, {}).get("from", [])), None)
            if b.name in torso or b.name == "pelvis":
                scale[b.name] = t_scale
            elif kid and kid in fo4 and b.name in fo4:
                scale[b.name] = (fo4[kid] - fo4[b.name]).length / (rest[kid][0] - h).length
            else:
                scale[b.name] = scale[p]
        return head, scale

    head, scale = heads({})
    if place:
        hips = (head["thigh_l"] + head["thigh_r"]) / 2 - (fo4["thigh_l"] + fo4["thigh_r"]) / 2
        head, scale = heads({b: fo4[b] + hips for b in place if b in fo4})
    bpy.context.view_layer.objects.active = ours
    bpy.ops.object.mode_set(mode="EDIT")
    for e in ours.data.edit_bones:
        e.use_connect = False
    for e in ours.data.edit_bones:
        h, t = rest[e.name]
        roll = e.roll
        e.head = head[e.name]
        e.tail = head[e.name] + (t - h) * scale[e.name]
        e.roll = roll
    bpy.ops.object.mode_set(mode="OBJECT")
    return t_scale


def read_shapes(spec, src):
    """The shapes of a model's files (an `optional` one left out when its files are not there: a part only the
    game has); with the user's save (its face, its body weight) unless the model says `save`: false, and when
    the game's files the save is read through are there (`the_save`)."""
    out = []
    save = spec.get("save", True)
    for sh in spec["shapes"]:
        if sh.get("optional") and not all(src.exists(f) for f in files_of(sh)):
            print("left out %s: not found" % sh["file"])
            continue
        for s in nif.Nif(sh["file"], src.data(sh["file"])).shapes():
            if sh.get("only") and s["name"] not in sh["only"]:
                continue
            if not save:
                out.append((s, sh))
                continue
            if sh.get("face"):
                s = dict(s, positions=save_face(s, src, sh["face"]))
            s = dict(s, positions=weighted(s, src))
            out.append((s, sh))
    return out


def files_of(sh):
    """The files a shape is read from: its mesh, its texture, its face's."""
    return [f for f in (sh["file"], sh.get("texture"), *(sh.get("face") or {}).values()) if f]


def weighted(shape, src):
    """The shape's vertices at the body weight of the user's latest save: the game scales each skin bone (neck,
    collarbones, belly, hips, ...) across its length by it, and the vertices follow by their weights."""
    save = the_save(src)
    if not save or not shape["weights"]:
        return shape["positions"]
    scales = save["scales"]
    parts = []
    for n, (t, r, s) in zip(shape["bone_names"], shape["skin_to_bone"]):
        rot = Matrix((r[0:3], r[3:6], r[6:9]))
        parts.append((rot * s, Vector(t), rot.transposed() * (1 / s), Vector(scales[n]) - Vector((1, 1, 1))) if n in scales else None)
    out = []
    for p, bs, ws in zip(shape["positions"], shape["bones"], shape["weights"]):
        p = Vector(p)
        total = sum(w for w in ws if w > 0) or 1.0
        move = Vector()
        for b, w in zip(bs, ws):
            if w > 0 and parts[b]:
                rot, t, back, more = parts[b]
                q = rot @ p + t
                move += back @ Vector((q.x * more.x, q.y * more.y, q.z * more.z)) * (w / total)
        out.append(tuple(p + move))
    return out


FACE = None  # fo4.json's `face`: where the player's face is read from (fo4_face.py)
_face_cache = {}


def the_save(src):
    """What the user's latest save says of the body (code/fo4_face.py), read once: {morphs, skel, offsets, tints,
    scales}; None without a save, or without the game's files it is read through."""
    if not FACE:
        return None
    if "save" not in _face_cache:
        save = fo4_face.latest_save(FACE["saves"])
        lost = [FACE[k] for k in ("race", "skeleton", "regions", "tint_race") if not src.exists(FACE[k])]
        if save and lost:
            # the save keeps keys into the game's race (its morphs, its tint colours): read through these
            print("the save is read through %s, not found: the body and head as they are" % ", ".join(lost))
            _face_cache["save"] = None
        elif not save:
            print("no save in %s: the body and head as they are" % ", ".join(FACE["saves"]))
            _face_cache["save"] = None
        else:
            face, _ = fo4_face.read_save(save)
            names = fo4_face.morph_names(src.data(FACE["race"]))
            skel = nif.Nif(FACE["skeleton"], src.data(FACE["skeleton"])).nodes()
            regions = json.loads(src.data(FACE["regions"]).decode("utf-8"))
            offsets = fo4_face.bone_offsets(regions, face["regions"])
            morphs = {names[k]: v for k, v in face["morphs"].items() if k in names}
            print("face from %s: morphs %s, %d regions moving %d face bones, %d tint layers" % (
                os.path.basename(save), morphs, len(face["regions"]), len(offsets), len(face["tints"])))
            scales = fo4_face.weight_scales(src.data(FACE["tint_race"]), face["weight"]) if face["weight"] else {}
            print("body weight %s: %d bones scaled" % (face["weight"] and tuple(round(w, 3) for w in face["weight"]), len(scales)))
            _face_cache["save"] = {"morphs": morphs, "skel": skel, "offsets": offsets, "tints": face["tints"], "scales": scales}
    return _face_cache["save"]


def save_face(shape, src, part):
    """A head part's vertices with the face of the user's latest save: `part` names its chargen `tri` and its
    `facebones` shape (the same vertices, weighted to the face bones)."""
    save = the_save(src)
    if not save:
        return shape["positions"]
    tri = fo4_face.read_tri(src.data(part["tri"]))[0] if part.get("tri") else {}
    fb = nif.Nif(part["facebones"], src.data(part["facebones"])).shapes()[0]
    if len(shape["positions"]) != len(fb["positions"]):
        print("%s: %d vertices, its facebones %d: as it is" % (shape["name"], len(shape["positions"]), len(fb["positions"])))
        return shape["positions"]
    return fo4_face.deform(shape["positions"], save["morphs"], tri, fb, save["skel"], save["offsets"])


def build(mid, spec, bones, ours, src, models):
    shapes = read_shapes(spec, src)
    # a garment is placed as the body it is made for (`on`): that body's joints and floor
    frame = read_shapes(models[spec["on"]], src) if spec.get("on") else shapes
    heads = {}
    for s, _ in frame + shapes:
        for n, h in binds(s).items():
            heads.setdefault(n, h)
    # FO4 to ours: turn 180 about Z, the floor at 0, at the mod's own size (METRE units a metre), else scaled
    # so the pelvis is at ours
    floor = min(p[2] for s, sh in frame for p in s["positions"] if sh.get("floor", True))
    pelvis = heads[bones["pelvis"]["from"][0]]
    k = 1.0 / METRE if METRE else ours.data.bones["pelvis"].head_local.z / (pelvis.z - floor)

    def to_ours(p):
        return Vector((-p[0] * k, -p[1] * k, (p[2] - floor) * k))

    # our skeleton made the body's size, part by part (doc/MODELS.md); written out for the body's characters
    if TORSO is not None:
        fo4 = {b: to_ours(heads[first]) for b, m in bones.items()
               for first in [next((n for n in m["from"] if n in heads), None)] if first}
        t = size_skeleton(ours, bones, TORSO, fo4, PLACE)

    moves = bone_moves(ours, bones, heads, to_ours)

    def move(bone, p):
        h0, h1, rot, stretch, axis = moves[bone]
        # each part is scaled whole to its bone's length, so it keeps its shape
        return h1 + rot @ (p - h0) * stretch

    owner = {n: ours_name for ours_name, m in bones.items() for n in m["from"]}
    # the twist joints FO4's clips turn, under ours, taking their FO4 bones' weights
    twists = add_twists(ours, moves, heads, to_ours)
    owner.update(twists)
    if TORSO is not None and spec.get("skeleton"):
        save_skeleton(ours, spec["skeleton"])
        save_bind(moves, spec["skeleton"])
        print("%s: skeleton %s, torso x%.3f, %d twist joints" % (mid, spec["skeleton"], t, len(set(twists.values()))))
    objs = []
    for s, sh in shapes:
        verts, groups = [], []
        lost = set()
        for i, p in enumerate(s["positions"]):
            q = to_ours(p)
            w = {}
            if s["weights"]:
                for bi, wt in zip(s["bones"][i], s["weights"][i]):
                    if wt <= 0:
                        continue
                    name = s["bone_names"][bi]
                    o = owner.get(name)
                    if o is None or o not in moves:
                        lost.add(name)
                        o = "spine_03"
                    w[o] = w.get(o, 0.0) + wt
            total = sum(w.values()) or 1.0
            pos = Vector()
            for o, wt in w.items():
                pos += move(o, q) * (wt / total)
            verts.append(pos if w else q)
            groups.append({o: wt / total for o, wt in w.items()})
        if lost:
            print("%s: FO4 bones not in fo4.json, put on spine_03: %s" % (mid, ", ".join(sorted(lost))))
        mesh = bpy.data.meshes.new(s["name"])
        mesh.from_pydata(verts, [], [tuple(t) for t in s["triangles"]])
        uv = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            u, v = s["uvs"][loop.vertex_index]
            uv.data[loop.index].uv = (u, 1.0 - v)
        mesh.shade_smooth()
        mesh.update()
        obj = bpy.data.objects.new(s["name"], mesh)
        bpy.context.scene.collection.objects.link(obj)
        for o in {o for g in groups for o in g}:
            obj.vertex_groups.new(name=o)
        for i, g in enumerate(groups):
            for o, wt in g.items():
                obj.vertex_groups[o].add([i], wt, "REPLACE")
        obj.parent = ours
        obj.modifiers.new("Armature", "ARMATURE").object = ours
        obj.data.materials.append(material(s["name"], src.path(sh["texture"]), sh.get("tint"), sh.get("alpha", False),
                                                tint_layers(src) if sh.get("tints") else ()) if sh.get("texture") else None)
        objs.append(obj)
    return objs


def fit_over(objs, body_glb, gap):
    """Push the vertices of a garment that lie inside a body (made for another body's shape) out to just over
    its surface, at rest: the game's own garments on a bigger body."""
    from mathutils.bvhtree import BVHTree
    import bmesh

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=body_glb)
    new = [o for o in bpy.data.objects if o not in before]
    bm = bmesh.new()
    for o in new:
        if o.type == "MESH":
            tmp = o.data.copy()
            tmp.transform(o.matrix_world)
            bm.from_mesh(tmp)
            bpy.data.meshes.remove(tmp)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    moved = 0
    for g in objs:
        for v in g.data.vertices:
            loc, normal, _, _ = tree.find_nearest(v.co, 0.1)
            if loc is not None and (v.co - loc).dot(normal) < gap:
                v.co = loc + normal * gap
                moved += 1
    return moved


def tint_layers(src):
    """The save's tint layers as the face texture takes them: [(texture path, colour or None, value, blend)], the
    colour None for a detail that has its own (brows, moles, freckles). Skin tone is the shape's own tint."""
    save = the_save(src)
    if not save or not save["tints"]:
        return []
    plugin = src.data(FACE["tint_race"])
    opts = fo4_face.tint_options(plugin, fo4_face.colors(src.data(FACE["race"]), plugin))
    out = []
    for idx, col, val in save["tints"]:
        texs, blend, by_color = opts.get(idx, ([], 0, {}))
        if not texs or not texs[0] or "skintone" in texs[0].lower():
            continue
        name = "game:textures/" + texs[0].replace("\\", "/").lower()
        if not src.find(name):
            print("tint %s: not found" % name)
            continue
        path = src.path(name)
        rgb = None if len(texs) > 1 else [(col >> k & 255) / 255 for k in (0, 8, 16)]
        out.append((path, rgb, val, by_color.get(col & 0xFFFFFF, blend)))
    return out


def blended(base, top, blend):
    """`top` on `base` (colours 0..1) as the race's blend says: 0 over, 1 multiply, 2 overlay, 3 soft light,
    4 hard light."""
    import numpy as np

    if blend == 1:
        return base * top
    if blend == 3:
        return np.where(top < 0.5, 2 * base * top + base * base * (1 - 2 * top),
                        2 * base * (1 - top) + np.sqrt(base) * (2 * top - 1))
    if blend in (2, 4):
        return np.where((base if blend == 2 else top) < 0.5, 2 * base * top, 1 - 2 * (1 - base) * (1 - top))
    return top


def paint(px, size, layers):
    """The face's pixels (rows of RGBA) with the tint layers painted over, as the game does: a mask's colour by
    mask x value, a detail's own colour by its alpha x value, each put on by its blend."""
    import numpy as np

    for path, rgb, val, blend in layers:
        img = bpy.data.images.load(path)
        if tuple(img.size) != tuple(size):
            img.scale(*size)
        t = np.empty(len(img.pixels), dtype=np.float32)
        img.pixels.foreach_get(t)
        t = t.reshape(-1, 4)
        bpy.data.images.remove(img)
        if rgb is None:
            a, top = t[:, 3:4] * val, t[:, :3]
        else:
            a, top = t[:, 0:1] * val, np.array(rgb, dtype=np.float32)
        px[:, :3] = px[:, :3] * (1 - a) + blended(px[:, :3], top, blend) * a
    return px


def material(name, path, tint=None, alpha=False, layers=()):
    """A material showing the texture; `tint` multiplies its colour (FO4 tints skin and hair in the game);
    `alpha`: the texture's alpha cuts the surface out (hair)."""
    import numpy as np

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    img = bpy.data.images.load(path)
    if max(img.size) > TEXTURE_SIZE:
        img.scale(TEXTURE_SIZE, TEXTURE_SIZE)
    if tint or layers:
        px = np.empty(len(img.pixels), dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(-1, 4)
        if tint:
            px[:, :3] = np.clip(px[:, :3] * np.array(tint, dtype=np.float32), 0, 1)
        if layers:
            px = paint(px, img.size, layers)
        if not alpha:
            px[:, 3] = 1.0
        img.pixels.foreach_set(px.ravel())
    img.file_format = "PNG"
    img.pack()
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.6
    if alpha:
        mat.node_tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        mat.blend_method = "CLIP"
    return mat


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    skeleton, cfg_path, mods, out_dir = argv[:4]
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    bones = full_map(cfg["bones"])
    global METRE, TORSO, SKELETONS, FACE, PLACE, TWIST
    METRE = cfg.get("metre")
    FACE = cfg.get("face")
    PLACE = cfg.get("place", [])
    TORSO = cfg.get("torso")
    TWIST = full_twist(cfg.get("twist", {}))
    SKELETONS = os.path.dirname(os.path.abspath(skeleton))
    os.makedirs(out_dir, exist_ok=True)
    src = Sources(mods, cfg.get("game", []), os.path.join(out_dir, "cache"))
    for mid in argv[4:] or [k for k in cfg["models"] if k != "note"]:
        spec = cfg["models"][mid]
        lost = [f for s in spec["shapes"] if not s.get("optional") for f in files_of(s) if not src.exists(f)]
        if lost:
            print("skipped %s: not in %s: %s" % (mid, mods, ", ".join(lost)))
            continue
        bpy.ops.wm.open_mainfile(filepath=skeleton)
        ours = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        objs = build(mid, spec, bones, ours, src, cfg["models"])
        if spec.get("fit_over"):
            body = os.path.join(out_dir, spec["fit_over"] + ".glb")
            print("%s: %d vertices moved out over %s" % (mid, fit_over(objs, body, spec.get("gap", 0.004)), spec["fit_over"]))
        base = os.path.join(out_dir, mid)
        bpy.ops.export_scene.gltf(filepath=base + ".glb", export_format="GLB", export_animations=False,
                                  export_skins=True, export_extras=True)
        print("imported %s: %d shapes, %d vertices -> %s.glb" % (
            mid, len(objs), sum(len(o.data.vertices) for o in objs), base))


if __name__ == "__main__":
    main()
