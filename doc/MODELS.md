# The model system

Characters made of parts (bodies, outfits) on our skeleton, holding weapons in sockets. Built from Quaternius'
CC0 packs for now; low-poly weapons and props, better models only where they matter (the characters).

```
./build.sh --models [ID...]              build_linux/models/<ID>.glb and .blend, each checked against the skeleton
./run.sh preview [ACTION[@F]] [ID...]    the characters side by side playing a UAL1/UAL2 animation, as a .png
./run.sh model ID                        one character in Blender
```

## Files

- `code/models/sockets.json`: where things are held. Each socket is a bone and, at rest, a point, a `forward`
  (the way a held weapon's length points) and an `up` (the way its edge or top points), in Blender space.
- `code/models/catalog.json`:
  - `parts`: skinned meshes (a body, an outfit) with our bone names, any rest pose.
  - `weapons`: rigid meshes, each with its `scale`, its `grip` (the point the hand closes on) and its own
    `forward` and `up`, in the file's units and axes.
  - `characters`: `parts`, `hold` (socket -> weapon), `shapes` (shape key values) and `hide_covered`.
- The packs themselves are not in the repo: `JODO_MODELS` (default `tmp/`) holds them, at the catalog's paths.

## assemble.py

1. Opens the skeleton (`build_linux/jodo_humanoid.blend`).
2. Each part is **conformed**: its armature is posed so every bone sits where ours rests, its meshes are baked in
   that pose (shape keys too), and bound to our armature by the same vertex groups. Quaternius' packs each have
   their own rest pose (doc/SKELETON.md); after this the character's rest pose is ours, so UAL animations play on it
   with no retarget. `./build.sh --models` checks each .glb's joints against the skeleton (`same`).
3. `shapes`: shape key values, e.g. `Size: 1` on the Fantasy outfits, which fits them to the Superhero bodies.
4. `hide_covered`: the first part is the body; its vertices under (or up to 1.5 cm over) a later part are removed,
   so skin does not poke through clothes in motion. Quaternius' outfits come without heads, so a character is a
   body plus an outfit.
5. Each weapon is placed in its socket at rest and parented to the socket's bone; it follows the hand in every
   animation. Weapon materials are made opaque (the 2018 Medieval Weapons FBX carry alpha 0).
6. Every socket is exported as an empty, `socket_<name>`, under its bone: an engine can put any weapon there.
7. Exports `<ID>.glb` (skin, shape keys, no animation: the engine takes UAL's) and `<ID>.blend`.

## A weapon in an engine

Put the weapon's grip on the socket: weapon node = `socket_<name>` x inverse(grip frame) x scale, where the grip
frame is the weapon's `grip` point with its `forward` as Z and `up` as X. That is what assemble.py does at rest.

## Sockets, checked

Rendered with `./run.sh preview` on UAL clips: `grip_r` in Sword_Idle, Sword_Attack, Walk_Loop; `shield_l` in
Idle_Shield_Loop and Shield_OneShot (face out, the back of the hand); `back` (a two-handed axe). `grip_l`
and `hip_l` are not yet checked by eye.

## Packs used (free Standard versions, CC0)

| Pack | Where | Use |
|---|---|---|
| Universal Base Characters | quaternius.itch.io/universal-base-characters | bodies (Superhero male, female) |
| Modular Character Outfits - Fantasy | quaternius.itch.io/modular-character-outfits-fantasy | outfits (Ranger with body, Peasant) |
| Fantasy Props MegaKit | quaternius.itch.io/fantasy-props-megakit | glTF, metres, grip at origin: sword, axe, pickaxe, shield |
| Medieval Weapons Pack (2018) | quaternius.com/packs/medievalweapons.html (Google Drive) | FBX, about 5x size: sword, axe, dagger, round shield |
| Universal Animation Library 1, 2 | quaternius.itch.io | the animations |

## Not yet

- Guns: no gun pack yet (Kenney's Blaster Kit or Quaternius' guns, CC0); the pistol clips of UAL1 are there.
- Two-handed holds (the left hand on a two-handed weapon) are left to the animation.
- JodoGameEngine still draws Fallout 4 mods (its doc/MODELS.md); reading these .glb files there is next.
