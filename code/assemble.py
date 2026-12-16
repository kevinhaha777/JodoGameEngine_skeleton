"""Blender script: characters of code/models/catalog.json -> one .glb (and .blend) each, on our skeleton.

    blender --background --factory-startup --python code/assemble.py -- \
        SKELETON.blend CATALOG.json SOCKETS.json MODELS_DIR OUT_DIR [CHARACTER...]

Each part (a skinned body or outfit, any Quaternius rig with our bone names) is conformed to our rest pose: its
armature is posed so every bone sits where ours rests, the mesh (and its shape keys) is baked in that pose, and
the mesh is bound to our armature. So the character's rest pose is ours, and UAL animations play on it with no
retarget. Each weapon is placed in its socket at rest and parented to the socket's bone; every socket is also
exported as an empty (`socket_<name>`) so an engine can swap what is held.
"""
import json
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from manifest import entries, held_ids  # noqa: E402


def frame(origin, forward, up):
    """A matrix whose Z is forward, X is up (made square to forward), at origin."""
    z = Vector(forward).normalized()
    x = Vector(up)
    x = (x - z * x.dot(z)).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = Vector(origin)
    return m


def imported(fn):
    before = set(bpy.data.objects)
    fn()
    return [o for o in bpy.data.objects if o not in before]


def import_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".gltf", ".glb"):
        return imported(lambda: bpy.ops.import_scene.gltf(filepath=path))
    if ext == ".fbx":
        return imported(lambda: bpy.ops.import_scene.fbx(filepath=path))
    raise SystemExit("unknown file kind: " + path)


def depth(bone):
    d = 0
    while bone.parent:
        bone, d = bone.parent, d + 1
    return d


def conform(arm, ours):
    """Pose arm so each bone shared with ours is where ours rests (world space)."""
    inv = arm.matrix_world.inverted()
    for pb in sorted(arm.pose.bones, key=lambda b: depth(b.bone)):
        if pb.name in ours.data.bones:
            pb.matrix = inv @ ours.matrix_world @ ours.data.bones[pb.name].matrix_local
            bpy.context.view_layer.update()


def bake(mesh):
    """Write the evaluated (posed) vertex positions into the mesh and each shape key."""
    keys = mesh.data.shape_keys.key_blocks if mesh.data.shape_keys else None
    shots = []
    if keys:
        old = (mesh.show_only_shape_key, mesh.active_shape_key_index)
        mesh.show_only_shape_key = True
        for i in range(len(keys)):
            mesh.active_shape_key_index = i
            bpy.context.view_layer.update()
            ev = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
            shots.append([v.co.copy() for v in ev.data.vertices])
        mesh.show_only_shape_key, mesh.active_shape_key_index = old
    else:
        bpy.context.view_layer.update()
        ev = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
        shots.append([v.co.copy() for v in ev.data.vertices])
    if len(shots[0]) != len(mesh.data.vertices):
        raise SystemExit("%s: a modifier changes the vertex count" % mesh.name)
    for v, co in zip(mesh.data.vertices, shots[0]):
        v.co = co
    if keys:
        for kb, shot in zip(keys, shots):
            for p, co in zip(kb.data, shot):
                p.co = co
    if mesh.data.has_custom_normals:
        with bpy.context.temp_override(object=mesh, active_object=mesh, selected_objects=[mesh]):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()


def add_part(path, ours):
    objs = import_file(path)
    arms = [o for o in objs if o.type == "ARMATURE"]
    if len(arms) != 1:
        raise SystemExit("%s: needs one armature, has %d" % (path, len(arms)))
    arm = arms[0]
    meshes = [o for o in objs if o.type == "MESH"]
    for m in meshes:
        for md in m.modifiers:
            if md.type == "ARMATURE" and md.object is None:
                md.object = arm
    conform(arm, ours)
    for m in meshes:
        bake(m)
        for md in m.modifiers:
            if md.type == "ARMATURE":
                md.object = ours
        mw = m.matrix_world.copy()
        m.parent = ours
        m.parent_type = "OBJECT"
        m.matrix_world = mw
    for o in objs:
        if o.type not in ("MESH",):
            bpy.data.objects.remove(o, do_unlink=True)
    return meshes


def hide_covered(bodies, covers, reach=0.05, margin=0.015):
    """Delete the vertices of bodies that lie under (or just at) a cover's surface, at rest: skin that would poke
    through clothes in motion. A vertex is covered when the nearest cover point is within reach and the vertex is
    not more than margin outside it."""
    import bmesh
    from mathutils.bvhtree import BVHTree

    bm = bmesh.new()
    dg = bpy.context.evaluated_depsgraph_get()
    for c in covers:
        tmp = bpy.data.meshes.new_from_object(c.evaluated_get(dg))
        tmp.transform(c.matrix_world)
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    gone = 0
    for b in bodies:
        mw = b.matrix_world
        m = bmesh.new()
        m.from_mesh(b.data)
        dead = []
        for v in m.verts:
            p = mw @ v.co
            loc, normal, _, dist = tree.find_nearest(p, reach)
            if loc is not None and (p - loc).dot(normal) < margin:
                dead.append(v)
        bmesh.ops.delete(m, geom=dead, context="VERTS")
        m.to_mesh(b.data)
        m.free()
        gone += len(dead)
    return gone


def opaque(mat):
    """Weapons are solid: some old FBX packs (Quaternius' 2018 Medieval Weapons) carry alpha 0, which exports
    as an invisible glTF material."""
    if not mat:
        return
    c = mat.diffuse_color
    mat.diffuse_color = (c[0], c[1], c[2], 1.0)
    if mat.node_tree:
        for n in mat.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                if not n.inputs["Alpha"].is_linked:
                    n.inputs["Alpha"].default_value = 1.0
                bc = n.inputs["Base Color"]
                if not bc.is_linked:
                    v = bc.default_value
                    bc.default_value = (v[0], v[1], v[2], 1.0)


def add_weapon(wid, w, socket_name, s, ours, models):
    objs = import_file(os.path.join(models, w["file"]))
    meshes = [o for o in objs if o.type == "MESH"]
    if not meshes:
        raise SystemExit(wid + ": no mesh")
    for m in meshes:
        mw = m.matrix_world.copy()
        m.parent = None
        m.matrix_world = mw
    for o in objs:
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    if len(meshes) > 1:
        with bpy.context.temp_override(active_object=meshes[0], selected_editable_objects=meshes):
            bpy.ops.object.join()
    obj = meshes[0]
    obj.name = "%s@%s" % (wid, socket_name)
    for mat in obj.data.materials:
        opaque(mat)
    k = w.get("scale", 1.0)
    grip = [c * k for c in w.get("grip", [0, 0, 0])]
    how = w["carry"] if s.get("carry") and "carry" in w else w
    held = frame(grip, how.get("forward", [0, 0, 1]), how.get("up", [1, 0, 0]))
    at_rest = frame(s["at"], s["forward"], s["up"])
    target = at_rest @ held.inverted() @ Matrix.Scale(k, 4) @ obj.matrix_world
    obj.parent = ours
    obj.parent_type = "BONE"
    obj.parent_bone = s["bone"]
    bpy.context.view_layer.update()
    obj.matrix_world = target
    return obj


def add_socket(name, s, ours):
    e = bpy.data.objects.new("socket_" + name, None)
    e.empty_display_type = "ARROWS"
    e.empty_display_size = 0.08
    bpy.context.scene.collection.objects.link(e)
    e.parent = ours
    e.parent_type = "BONE"
    e.parent_bone = s["bone"]
    bpy.context.view_layer.update()
    e.matrix_world = frame(s["at"], s["forward"], s["up"])


def skin_to_bone(obj, ours, bone):
    """A rigid mesh made a skinned one, every vertex all on one bone: an engine that draws only skinned
    meshes takes it as a model of its own, and it moves as that bone does."""
    mw = obj.matrix_world.copy()
    obj.parent = None
    obj.data.transform(mw)
    obj.matrix_world = Matrix.Identity(4)
    obj.parent = ours
    obj.parent_type = "OBJECT"
    obj.matrix_parent_inverse = ours.matrix_world.inverted()
    g = obj.vertex_groups.new(name=bone)
    g.add(range(len(obj.data.vertices)), 1.0, "REPLACE")
    obj.modifiers.new("Armature", "ARMATURE").object = ours


def export(base):
    bpy.ops.wm.save_as_mainfile(filepath=base + ".blend")
    bpy.ops.export_scene.gltf(filepath=base + ".glb", export_format="GLB", export_animations=False,
                              export_morph=True, export_skins=True, export_extras=True)


def assemble_held(hid, wid, socket_name, cat, sockets, skeleton, models, out_dir):
    """A weapon alone in one socket, on our skeleton: w_<weapon>_<socket>."""
    bpy.ops.wm.open_mainfile(filepath=skeleton)
    ours = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    s = sockets[socket_name]
    obj = add_weapon(wid, cat["weapons"][wid], socket_name, s, ours, models)
    skin_to_bone(obj, ours, s["bone"])
    export(os.path.join(out_dir, hid))
    print("assembled %s: %s in %s, on %s" % (hid, wid, socket_name, s["bone"]))


def swell(meshes, spec, scale):
    """Push the vertices near spec's `at` (and its mirror) out from it: by `scale` at the centre, easing to none at
    `radius`; with `front`, only those in front of the centre, easing in over a few centimetres. Shape keys too."""
    centres = [Vector(spec["at"])]
    if spec.get("mirror"):
        centres.append(Vector((-spec["at"][0], spec["at"][1], spec["at"][2])))
    r = spec["radius"]

    def moved(p):
        for c in centres:
            d = (p - c).length
            if d >= r:
                continue
            w = (1 - (d / r) ** 2) ** 2
            if spec.get("front"):
                w *= min(1.0, max(0.0, (c.y + 0.02 - p.y) / 0.05))
            p = p + (p - c) * (scale - 1) * w
        return p

    for m in meshes:
        mw, inv = m.matrix_world, m.matrix_world.inverted()
        keys = m.data.shape_keys.key_blocks if m.data.shape_keys else []
        for coords in [m.data.vertices] + [k.data for k in keys]:
            for v in coords:
                v.co = inv @ moved(mw @ v.co)


def keep_arms(meshes, ours, keep):
    """First-person arms: delete the vertices that do not hang mostly (half their weight or more) on bones named
    with one of the `keep` prefixes, and the vertex groups of bones the arms skeleton lacks."""
    import bmesh

    gone = 0
    for m in meshes:
        arm_groups = {g.index for g in m.vertex_groups if g.name.startswith(tuple(keep))}
        bm = bmesh.new()
        bm.from_mesh(m.data)
        deform = bm.verts.layers.deform.verify()
        dead = [v for v in bm.verts if sum(w for g, w in v[deform].items() if g in arm_groups) < 0.5]
        bmesh.ops.delete(bm, geom=dead, context="VERTS")
        bm.to_mesh(m.data)
        bm.free()
        gone += len(dead)
        for g in [g for g in m.vertex_groups if g.name not in ours.data.bones]:
            m.vertex_groups.remove(g)
    return gone


def assemble(cid, ch, cat, sockets, skeleton, models, out_dir):
    bpy.ops.wm.open_mainfile(filepath=skeleton)
    ours = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    keep_actions = set(bpy.data.actions)
    parts = [add_part(os.path.join(models, cat["parts"][pid]["file"]), ours) for pid in ch["parts"]]
    if "arms" in ch:
        gone = keep_arms([m for p in parts for m in p], ours, ch["arms"])
        parts = [[m for m in p if len(m.data.vertices)] for p in parts]
        for o in [o for o in bpy.data.objects if o.type == "MESH" and not len(o.data.vertices)]:
            bpy.data.objects.remove(o, do_unlink=True)
        print("%s: %d vertices off the arms removed" % (cid, gone))
    for name, value in ch.get("shapes", {}).items():
        for m in (m for p in parts for m in p):
            keys = m.data.shape_keys
            if keys and name in keys.key_blocks:
                keys.key_blocks[name].value = value
    for name, scale in ch.get("swell", {}).items():
        swell([m for p in parts for m in p], cat["swells"][name], scale)
    bpy.context.view_layer.update()
    if ch.get("hide_covered") and len(parts) > 1:
        gone = hide_covered(parts[0], [m for p in parts[1:] for m in p])
        print("%s: %d body vertices under clothes removed" % (cid, gone))
    for a in [a for a in bpy.data.actions if a not in keep_actions]:
        bpy.data.actions.remove(a)
    for name, s in sockets.items():
        if s["bone"] in ours.data.bones:
            add_socket(name, s, ours)
    held = []
    for socket_name, wid in ch.get("hold", {}).items():
        if socket_name not in sockets:
            raise SystemExit("%s: no socket %s" % (cid, socket_name))
        held.append(add_weapon(wid, cat["weapons"][wid], socket_name, sockets[socket_name], ours, models).name)
    base = os.path.join(out_dir, cid)
    export(base)
    nverts = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH" and o.parent_type == "OBJECT")
    print("assembled %s: %d parts (%d vertices), holds %s -> %s.{glb,blend}"
          % (cid, len(ch["parts"]), nverts, ", ".join(held) or "nothing", base))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    skeleton, cat_path, sock_path, models, out_dir = argv[:5]
    with open(cat_path, encoding="utf-8") as f:
        cat = json.load(f)
    with open(sock_path, encoding="utf-8") as f:
        sockets = json.load(f)["sockets"]
    os.makedirs(out_dir, exist_ok=True)
    built = entries(cat)
    held = held_ids(cat)
    ids = argv[5:] or list(built) + list(held)
    for cid in ids:
        if cid in held:
            wid, sk = held[cid]
            if not os.path.exists(os.path.join(models, cat["weapons"][wid]["file"])):
                print("skipped %s: not in %s: %s" % (cid, models, cat["weapons"][wid]["file"]))
                continue
            assemble_held(cid, wid, sk, cat, sockets, skeleton, models, out_dir)
            continue
        ch = built[cid]
        files = [cat["parts"][p]["file"] for p in ch["parts"]] + [cat["weapons"][w]["file"] for w in ch.get("hold", {}).values()]
        lost = [f for f in files if not os.path.exists(os.path.join(models, f))]
        if lost:
            print("skipped %s: not in %s: %s" % (cid, models, ", ".join(lost)))
            continue
        rig = os.path.join(os.path.dirname(skeleton), ch["skeleton"] + ".blend") if "skeleton" in ch else skeleton
        assemble(cid, ch, cat, sockets, rig, models, out_dir)


if __name__ == "__main__":
    main()
