# The skeleton

Our humanoid skeleton has the bone names, parents and rest pose of Quaternius' universal humanoid rig (Universal
Animation Library 1 and 2, Universal Base Characters, all CC0). Quaternius' animations play on it with no retarget
step, and animations made on it play on Quaternius' characters.

## code/skeleton/jodo_humanoid.json

65 bones, read from `UAL1_Standard.glb` (Universal Animation Library v3.0, Standard, the free download):

- `root` > `pelvis` > `spine_01` > `spine_02` > `spine_03` > `neck_01` > `Head`
- per side, under `spine_03`: `clavicle` > `upperarm` > `lowerarm` > `hand` > five fingers (`thumb`, `index`,
  `middle`, `ring`, `pinky`), each `_01` > `_02` > `_03` > `_04_leaf`
- per side, under `pelvis`: `thigh` > `calf` > `foot` > `ball` > `ball_leaf`
- `_l` / `_r` suffixes; `Head` is the one capitalised name.

The 12 `*_leaf` bones are end bones (fingertips, toe tips); they carry no animation, but they are part of the rig, so
they are kept. Blender space: metres, Z up, facing -Y, T-pose, pelvis at 0.9167. Both sides are written out:
UAL's right side is not an exact mirror of the left (leg rolls), and a mirrored right side turns `foot_r` and
`ball_r` by about 0.1°.

## code/skeleton/jodo_fp_arms.json: first-person arms

Made from jodo_humanoid.json (`"from"`, `"drop"`; code/bones.py): every bone less the legs (`thigh` down), 56 with
one added, `camera` under `Head`, at the eyes (0, -0.09, 1.66), pointing forward (-Y) with Z up. The bones it keeps
are the body's exactly (`./build.sh` checks: `jodo_fp_arms in jodo_humanoid: same`, and with reference files,
`jodo_fp_arms: animations: play the same`), so UAL's clips and anything made on the body play on it. The spine and
head are kept so the arms move with the body as in the clip; an engine puts its view at `camera` and draws the arms
(doc/MODELS.md, First-person arms) from there.

## What fits, checked

| Quaternius file (free Standard downloads) | Names, parents | Rest pose | Animations on ours |
|---|---|---|---|
| UAL1 `UAL1_Standard.glb` (v3.0) | same | same | 43 play the same |
| UAL2 `UAL2_Standard.glb` | same | same | 43 play the same |
| UAL2 `Female Mannequin/Mannequin_F.glb` | same | differs: arms (clavicles 9°, arm lengths) | - |
| Universal Base Characters `Superhero_Male_FullBody.gltf` | same | differs: proportions, up to 17° (neck), 5 cm | - |
| Universal Base Characters `Superhero_Female_FullBody.gltf` | same | differs: up to 23° (neck), 8 cm | - |

So this skeleton is the UAL animation rig. Quaternius' characters share its names and
hierarchy but not its rest pose; Quaternius' own README says the female mannequin takes the animations by
retargeting, in Blender or the engine. With the same names, an engine's humanoid retarget maps them with no bone map
(Godot's SkeletonProfileHumanoid, Unity's Humanoid avatar, Unreal's IK Retargeter).

- Characters made on this skeleton take UAL animations with no retarget.
- Animations made on this skeleton play on Quaternius' characters through the engine's retarget, as UAL's do.

## Quaternius' files

- `Unreal-Godot/UAL1_Standard.glb` is the reference: glTF, Y up (Blender's importer turns it to Z up), faces -Y.
- `Unity/UAL1_Standard.fbx` is the same rig turned 180° about Z (faces +Y).
- `_RM` files are the same with root motion baked in.
- Since v2.0 (January 2026) UAL uses the naming of the modular outfits and base characters, so those share this rig.

They are not kept here: download into `tmp/` (ignored).

## The checks

`./build.sh tmp/.../UAL1_Standard.glb tmp/.../UAL2_Standard.glb` (each file in turn):

1. `compare_bones.py`: names and parents against the reference, read through Blender.
2. `compare_gltf.py`: each joint's local translation, rotation and scale in the two .glb files, as an engine reads
   them (no Blender). Within 1 mm and 0.1°.
3. `check_animation.py`: each of the reference's animations (43 in each library) played on our armature, every bone's world position
   compared at the first, middle and last frame. Within 1 mm. (The 53-bone guess this repo started from is off by up
   to 0.95 m.)

## Making our own characters and animations

- Proportions can change only if every engine still retargets them; for no retarget at all keep the rest pose as is.
- Skin a mesh to this armature (`build_linux/jodo_humanoid.blend`) and export: UAL animations play on it.
- Animate on this armature: the animations play on Quaternius' characters through the engine's retarget.
