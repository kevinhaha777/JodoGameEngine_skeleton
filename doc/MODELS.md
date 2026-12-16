# The model system

Characters made of parts (bodies, outfits) on our skeleton, holding weapons in sockets. Built from Quaternius'
CC0 packs for now; low-poly weapons and props, better models only where they matter (the characters).

```
./build.sh --models [ID...]              build_linux/models/<ID>.glb and .blend, each checked against the skeleton
./run.sh preview [ACTION[@F]] [ID...]    the characters side by side playing a UAL1/UAL2 animation, as a .png
./run.sh model ID                        one character in Blender
```

`./run.sh preview` takes `PREVIEW_VIEW=side` (from the right) and `PREVIEW_CLOSE=Z,W` (a close look, W metres
across at height Z: shoulders 1.4,0.9, a face 1.76,0.3).

## Files

- `code/models/sockets.json`: where things are held. Each socket is a bone and, at rest, a point, a `forward`
  (the way a held weapon's length points) and an `up` (the way its edge or top points), in Blender space.
  In `grip_r` and `grip_l` the third axis, forward x up, runs along the fingers in both hands, so a gun's barrel
  does too: `up` is the back of the right hand but the palm of the left (swords are symmetric, unaffected).
  `back` and `hip_l` are `carry` sockets: a weapon with `carry` axes hangs by those there.
- `code/anims/fp_clips.json` and `code/fp_anims.py`: first-person clips (First-person motions, below).
- `code/manifest.py`: plain Python; what is built (characters, garments, bodies, held weapons) and the
  `index.json` an engine swaps parts from (Parts to swap, below).
- `code/models/catalog.json`:
  - `parts`: skinned meshes (a body, an outfit) with our bone names, any rest pose.
  - `weapons`: rigid meshes, each with its `scale`, its `grip` (the point the hand closes on) and its own
    `forward` and `up`, in the file's units and axes; `carry`: other `forward` and `up` for the carry sockets.
    A gun: `forward` is its handle axis taken straight up the gun ([0, 0, 1]: the fist in UAL's aiming clips is
    square to the aim, so the real handle tilt would raise the barrel 15-40°), `up` is [0, -1, 0] (its barrel
    then runs along the fingers), `grip` the middle of the handle (or a long gun's stock wrist); `carry` is its
    barrel as forward and its top as up.
  - `characters`: `parts`, `hold` (socket -> weapon), `shapes` (shape key values) and `hide_covered`.
  - `garments`: built as characters are (`parts`, `shapes`), each alone: a body and the clothes that go over it,
    one `.glb` each, for an engine to layer (JodoGameEngine draws a garment only where its panels are whole). The
    female set: `f_body` (Superhero, underwear), `f_shirt`, `f_trousers` (Peasant), `f_vest`, `f_hood` (Ranger).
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

## Parts to swap

Besides the characters, `./build.sh --models` builds every part alone, for an engine to put together (JodoGameEngine's
character editor, `--edit`):
- `bodies` in the catalog: the characters with nothing in their hands (`b_ranger_m`, `b_peasant_f`, …), and the
  garments' `f_body`.
- `garments`: each with its `slot` (`top`, `legs`, `armor`, `head`), the body limbs it `covers` whole (the
  engine does not draw the body there; a hood covers none, its face shows) and the bodies it `fits`: the base
  parts (a body's first part) it is made for, none for any. A male set is only more catalog entries: its parts,
  then garments with `"fits": ["superhero_m"]`; an editor then offers them on the male bodies only.
- `held`: every weapon in each socket of its `sockets` (default: a shield in `shield_l`, the rest in `grip_r`), as
  `w_<weapon>_<socket>.glb`: the weapon placed at rest as in a character, then made a skinned mesh with every vertex
  on the socket's bone, so it is a model of its own that moves with that bone. A weapon's `stance` (`pistol`,
  `sword`) says how a body holding it in the right hand moves.

- Hair (`h_long`, `h_buns`, `h_parted`, `h_buzzed`, `h_buzzed_f`; slot `hair`) and a beard (`h_beard`, slot
  `beard`): garments from Universal Base Characters' `Hairstyles/Rigged to Head Bone` files, so they move with `Head`.
  An editor makes a row for each slot it finds.
- `swells` in the catalog: named, scaled swellings of a body at rest, which an entry's `swell` applies
  (`{"bust": 1.7}`): `f_body_curvy`, and `f_shirt_curvy` / `f_vest_curvy` with the same swell, so they still fit it.
  A bigger or smaller one is a new entry, or another scale; the same swell on the garments keeps them over it.

`code/manifest.py` then writes `build_linux/models/index.json`: the bodies, garments (slot, covers), held weapons
(weapon, socket, stance), characters that were built, and `bases` (each body's first part, for `fits`). All are on our skeleton (`same`), so an engine draws a body, its
garments and its weapons with the same clip.

## Fallout 4 models (CBBE)

`code/import_fo4.py` brings Fallout 4 models the user has onto our skeleton made their size, as `fo4/<id>.glb` in
the models folder, which the catalog then uses as parts. Nothing of them is kept in this repo: `code/models/fo4.json`
names the files, as paths under JODO_MODS or as `game:PATH`, found as the game finds it in its `Data` folder (the
first of `game` that exists, or JODO_FO4): a loose file first (what BodySlide built), then the mods' archives, then
the game's (`Fallout4 - *.ba2`). So it is what the user's game shows. `./build.sh --models` runs it first and skips
what is not there. These files are the mods' and the game's: for the user's own use, never shipped.

- `code/nif.py` (plain Python) reads FO4 .nif shapes: vertices, UVs, triangles, bone weights, each bone's
  skin transform. `code/ba2.py` (plain Python) reads GNRL and DX10 .ba2 archives.
- The mod's size (`metre`: 70 FO4 units a metre). Our skeleton is made the body's size part by part and written
  beside ours (`build_linux/fo4_cbbe.{blend,glb}`, the body's `skeleton`): each bone still points and turns as ours,
  so the same clips play on it, but is as long as the body's. The torso (`torso`: spine to neck and the clavicles,
  which FO4 splits otherwise) is one part, scaled whole to the body's pelvis-to-neck height; every other bone FO4
  has (arms, legs, hands, fingers, neck, head) is as long as FO4's. `./build.sh` checks it with
  `compare_gltf.py --sized` against ours: the same bones, each turning the same; where the joints are may differ.
  The joints where a limb leaves the torso (fo4.json's `place`: shoulders, neck, hips), and the
  head's, so the neck leans as the mod's, are where the body has them,
  so a limb turns where its mesh does; the clavicles' mesh stays with the torso. The engine plays clips from each
  model's own rest places (`anim::on_rig`'s `rest`), so the same clips play.
- `bones` maps each of our bones to the FO4 bones whose weights it takes (twist, fat, breast, finger and the KS
  hairs' cloth bones included) and the FO4 bone it points at (`aim`). The FO4 bind pose (A-pose, facing +Y) is
  turned to ours: each limb part is moved to its joint and turned to point as ours; the torso moves whole, not
  turned (`with`: pelvis), so the breasts and back keep their shape, placed by the hip joints (`at`: our pelvis bone
  is further back than FO4's). A body's characters (catalog `skeleton`: `fo4_cbbe`) are `same` against its skeleton (its twist joints aside).
- Clips keep the body's lengths: the engine turns each joint as the clip does and keeps the model's distance from
  its parent; what moves (the hips) moves as much more as the hips are higher, and a walk goes as much further.
- `cbbe_curvy` (body `f_cbbe`): the body BodySlide built, the game's female hands, HiPolyFaces' head (front and
  rear) and the eyes, textures tinted (`tint`) as the game tints skin. `fo4_underwear_f` (`f_cbbe_underwear`, slot
  `under`): the game's underwear, its own shape only (`only`), placed as the body (`on`) and pushed out over it
  where it would sink in (`fit_over`). `fo4_hair_traveler` (`h_ks_traveler`, slot `hair`): KS Hairdos' Traveler,
  its alpha cutting the strands (`alpha`), tinted. More are more `models` entries.
- `cbbe_alone` (body `f_cbbe_alone`, skeleton `fo4_cbbe_alone`): made of the mods' own downloads, unpacked under
  JODO_MODS: CBBE's Curvy body and hands with their textures, HiPolyFaces' seamless head and its rear read from its
  archive (`ARCHIVE.ba2:PATH`) with Simple Clean Face's texture. The skeleton needs nothing of the game either: as
  for every body here, it is read from the body's own bind pose (each bone's skin transform in the .nif), not from
  the game's skeleton.nif. With the game, the save's face, tint layers and body weight, and the game's eyes and
  lashes (`optional`: only the game has their meshes) with The Eyes of Beauty's textures; it then matches
  `cbbe_curvy`'s face. Without the game the save cannot be read (its morphs and tint colours are keys into the
  game's race, Fallout4.esm, and the face bones are the game's skeleton): the head is as HiPolyFaces made it, with
  no eyes. `save`: false leaves the save out.
- Bound as made (`code/bind_fo4.py`, plain Python, run by `./build.sh` after assembling): a body's character keeps
  the mod's mesh in the A-pose it was made in, and each joint binds it there (its inverse bind matrix is ours times
  the joint's move from FO4's place to ours, `<skeleton>.bind.json` from the importer). At rest it is the same
  mesh; in a pose each joint moves its vertices once, from where they were made, as the game does, not first
  bent into our T-pose and then bent again (which creased the shoulders, hips and knees).
- FO4's own clips (fo4.json's `clips`, `code/fo4_clips.py`, run by `./build.sh --models` when the game is there):
  the clips `list` names, read from the user's `Fallout4 - Animations.ba2` (`code/hkx.py`), each of our bones turned
  as its FO4 bone turns from FO4's rest, starting from where our bone was in that rest (its move in
  `<bind>.bind.json`), the hips moved as FO4's pelvis under its root (in place) and how far a clip goes in a play (FO4's root
  motion: glTF extras `metres`), both made our size (the engine makes them each body's size); written as
  `build_linux/models/fo4_clips.glb`, clips `FO4_*` on our rig (a speck of mesh skinned to it, so a glTF reader
  makes it a skeleton). FO4's rest is the bind the mod body's mesh was made in, so on `f_cbbe_alone` the mesh
  moves as the game moves it; on our other characters the same moves. The engine adds them to Quaternius' clips
  (models.json `anims.more`). Without the game none is made.
- Twist joints (fo4.json's `twist`): FO4's upper arm and forearm twist bones (UpperTwist1/2, ForeArm2/3) are
  joints of their own under our upper arm and forearm, not folded into them. The clips do not turn them: the
  engine does, each a `share` of a twist (glTF extras `{"twist": {"of", "share"}}` on the joint): the forearm's
  0.32 and 0.64 of the hand's twist under the forearm, the upper arm's -0.92 and -0.46 of its own twist under the
  clavicle. The shares are FO4's, measured once from its clips (`python3 -I code/fo4_twist.py [FO4 Data]`, which
  reads the Havok animations with `code/hkx.py`: hk_2014 packfiles, spline-compressed tracks), so the build needs
  no game file. `compare_gltf.py` allows these joints (helper joints, the engine turns them) beside our bones.
- The face of the user's latest save (`face`, `code/fo4_face.py`, plain Python): the player's record in the .fos
  gives its morph presets (named by HumanRace in Fallout4.esm, morphs of the head's chargen .tri) and face regions
  (`HumanRaceFacialBoneRegionsFemale.txt`: each moves face bones of `skeleton_female_facebones.nif` between its
  minima and maxima); the head follows the face bones by its `_facebones` weights. `python3 -I code/fo4_face.py
  SAVE.fos` prints them. With it the save's head parts: HiPolyFaces' seamless head, The Eyes of Beauty's eyes and
  lashes, KS Hairdos' Da Bomb Hat with the game's longshoreman's cap (`fo4_hair_dabomb`, `h_ks_dabomb`).
- The save's body weight (thin, muscular, fat: the end of the player's record) thickens the body as the race says:
  HumanRace gives each skin bone (neck, collarbones, arms, belly, hips, ...) a scale across its length for each of the
  three, blended by the weight; the vertices follow (`weighted`), body, head and garments alike. Without it the neck
  and waist are too thin.
- The save's make-up and marks (tint layers) are painted on the head's texture: an option of the race with one
  texture is a mask in the save's colour, one with three a detail in its own (by its alpha); each is put on by the
  blend the race gives it (over, soft light, ...).
- Not yet: the save's skin tone, the hair colour (a tint near Orchid), BodySlide sliders
  and LooksMenu body morphs, mouth and teeth; a dark line at the
  wrists, where the hands' texture meets the body's.

## First-person arms

`fp_arms` in the catalog: arms for a first-person view, each built alone on `code/skeleton/jodo_fp_arms.json` (the
body's bones less the legs, plus `camera`; doc/SKELETON.md). A part's vertices that hang half or more on the bones
the section's `arms` prefixes name (upper arm down to the fingertips) are kept, the rest cut away: `fp_superhero_m`,
`fp_superhero_f`, `fp_mannequin`, `fp_ranger_m`, `fp_ranger_f`, and sleeves over an arms body (`fp_f_shirt`, slot
`top`, `fits` as for garments). Each is checked `same` against the arms skeleton. More are only catalog entries.

They play the body's clips and hold the same `w_<weapon>_grip_r` models (the grips are on the hand bones); the
engine draws them from the `camera` bone. index.json lists them in `fp_arms`, with `fp_skeleton`. To see them:

    PREVIEW_VIEW=fp blender --background --factory-startup --python code/preview.py -- \
        UAL1_Standard.glb out.png Pistol_Aim_Neutral build_linux/models/fp_superhero_m.glb build_linux/models/w_pistol_grip_r.glb

## First-person motions

`code/anims/fp_clips.json`, built by `code/fp_anims.py` (in `./build.sh --models`) into
`build_linux/models/fp_anims.glb`: clips on the arms skeleton for melee weapons seen from the eyes.

| Set | Clips | Weapons (`fp` in the catalog) |
|---|---|---|
| knife | `FP_Knife_Idle`, `FP_Knife_Slash` (upper right to lower left), `FP_Knife_Stab` | dagger |
| sword | `FP_Sword_Idle`, `FP_Sword_Slash`, `FP_Sword_Chop` (overhead) | sword, sword_bronze |
| hammer | `FP_Hammer_Idle`, `FP_Hammer_Smash` | hammer, hammer_double, axe, axe_bronze, pickaxe_bronze |

A clip is keys in time. Each key says where the right hand's grip is in the camera's view (right, up, forward, in
metres), which way the weapon points and which way the back of the hand faces; the script solves the arm to it
(the clavicle swings forward as far as the reach needs, up to 35°), closes the fingers as in a frame of UAL's
`Sword_Idle`, and keys only the arm bones, so the camera does not move. The left hand stays low, out of view. To
change a swing or add one (`FP_<Set>_<Move>`), edit the JSON and rebuild; a key out of reach is printed.
index.json lists the file (`fp_clips`), the clips by set (`fp_motions`) and each held weapon's `fp`.
`hammer` and `hammer_double` are Quaternius' Medieval Weapons hammers, new in the catalog (third person: stance
`sword`). To look at one, frame by frame (FRAME a fraction of the clip):

    PREVIEW_VIEW=fp blender --background --factory-startup --python code/preview.py -- \
        build_linux/models/fp_anims.glb out.png FP_Sword_Slash@0.4 build_linux/models/fp_superhero_m.glb build_linux/models/w_sword_grip_r.glb

## A weapon in an engine

Put the weapon's grip on the socket: weapon node = `socket_<name>` x inverse(grip frame) x scale, where the grip
frame is the weapon's `grip` point with its `forward` as Z and `up` as X. That is what assemble.py does at rest.

## Sockets, checked

Rendered with `./run.sh preview` on UAL clips: `grip_r` in Sword_Idle, Sword_Attack, Walk_Loop, and with guns
in Pistol_Idle_Loop, Pistol_Aim_Neutral, Pistol_Shoot (side view, `PREVIEW_VIEW=side`: barrels level with the
arms); `grip_l` with a pistol in Idle_Loop (mirrors the right); `shield_l` in Idle_Shield_Loop and Shield_OneShot
(face out, the back of the hand); `back` with a two-handed axe, a rifle and a shotgun in Walk_Loop (barrel up).
`hip_l` is not yet checked by eye. UAL has no two-handed rifle clip: long guns in `grip_r` use the pistol clips.

## VRM characters (VRoid)

`code/import_vrm.py` brings VRM characters (what VRoid Studio exports; VRM 0.x and 1.0) onto our skeleton made
their size, as `vrm/<id>.glb` in the models folder, from `.vrm` files there (`code/models/vrm.json`'s `models`:
`file`, `skeleton`, and `credit`, what the model's licence asks to be shown). `./build.sh --models` runs it after
the Fallout 4 import and skips a file that is not there; no .vrm is kept in this repo.

- A .vrm is a .glb whose VRM extension (`VRMC_vrm` in 1.0, `VRM` in 0.x) names its humanoid bones (hips, spine,
  chest, upperChest, neck, head, leftShoulder, leftUpperArm, ..., leftIndexProximal, ...): vrm.json's `bones` map
  ours to those names, not to the file's own, so one map fits every VRoid character. Only the left side is
  written. upperChest is optional: without it, chest is our spine_03 and spine_02 takes nothing.
- Every bone outside the humanoid (hair, skirt, breasts, a tail: VRM's spring bones) goes with its nearest
  humanoid parent: it moves with the body, but does not swing.
- As a Fallout 4 body: our skeleton made the character's size part by part (`torso`, `place`, the same code), its
  `skeleton` (`build_linux/vrm_<id>.{blend,glb}`) and each joint's move (`.bind.json`), so `code/bind_fo4.py`
  binds it in the pose it was made in. VRM 1.0 makes characters in a T-pose, so the moves are small.
- A VRM 0.x character faces glTF's -Z (1.0's and ours +Z): it is turned a half turn.
- Its expressions (shape keys), spring bones, MToon shading (outline, shade colour) and look-at are left out:
  the materials keep their base colour and texture. A mesh not skinned to the rig is left out.
- The engine wears one as an outfit with the character as its body (`seed_san` in JodoGameEngine's
  outfits.json), and plays the same clips (UAL's, Fallout 4's).
- Tried with Seed-san (the VRM Consortium's sample, github.com/vrm-c/vrm-specification `samples/Seed-san`,
  VRM Public License 1.0, "Seed-san model by VirtualCast, Inc."), put in `tmp/vrm/Seed-san.vrm`.
- One's own character: made in VRoid Studio (free on Steam; on Linux through Proton), exported as VRM 1.0 to
  `tmp/vrm/vroid_f.vrm` (vrm.json's `vroid_f`), then `./build.sh --models` builds it as the body `f_vroid`, to
  pick in the editor's BODY row. Another: a line in vrm.json's `models`, a part and a garment in the catalog.
- VRoid Studio's own sample models (AvatarSample_A - Z, pixiv's: anyone may use and alter them, no credit
  needed, vroid.pixiv.help/hc/en-us/articles/4402394424089) are exported from it as they are: `avatar_sample_q`
  (an elf, the body `f_avatar_sample_q`, JodoGameEngine's outfit `elf_q`), from `tmp/vrm/AvatarSample_Q.vrm`.
  Under Proton, the export did not reach the path chosen in the save dialog (/data/ai_zone): it was left in
  the prefix's `AppData/Local/Temp/pixiv/VRoid Studio/`, and copied from there. The licence fields in the exported file are
  VRoid's export defaults, not the sample's terms.

## Packs used (free Standard versions, CC0)

| Pack | Where | Use |
|---|---|---|
| Universal Base Characters | quaternius.itch.io/universal-base-characters | bodies (Superhero male, female) |
| Modular Character Outfits - Fantasy | quaternius.itch.io/modular-character-outfits-fantasy | outfits (Ranger with body, Peasant) |
| Fantasy Props MegaKit | quaternius.itch.io/fantasy-props-megakit | glTF, metres, grip at origin: sword, axe, pickaxe, shield |
| Medieval Weapons Pack (2018) | quaternius.com/packs/medievalweapons.html (Google Drive) | FBX, about 5x size: sword, axe, dagger, round shield |
| Ultimate Gun Pack (2019) | opengameart.org/content/low-poly-guns-pack | FBX, 40 guns, not to scale (own `scale` each): pistol, revolver, SMG, rifle, shotgun, sniper |
| Kenney Blaster Kit 2.1 | opengameart.org/content/blaster-kit | GLB, sci-fi toy blasters (downloaded, not in the catalog yet) |
| Universal Animation Library 1, 2 | quaternius.itch.io | the animations |

## Not yet

- Kenney's blasters: their axes and grips are not measured yet.
- Two-handed holds (the left hand on a two-handed weapon) are left to the animation.
- Garments fit only the Superhero female body (`f_body`, `b_peasant_f`); on other bodies they clip.
- `b_peasant_f` shows a little skin at the hip in a jog.
- First-person arms take UAL's whole-body clips as they are: aiming and shooting look right from `camera`, but in
  UAL's idles and melee clips the hands leave the view; melee uses the first-person clips instead.
- First-person clips: one-handed only (the left hand stays out of view), and the wrist twists where the hand
  turns far from the forearm.
