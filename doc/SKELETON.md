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

## Quaternius' files

- `Unreal-Godot/UAL1_Standard.glb` is the reference: glTF, Y up (Blender's importer turns it to Z up), faces -Y.
- `Unity/UAL1_Standard.fbx` is the same rig turned 180° about Z (faces +Y).
- `_RM` files are the same with root motion baked in.
- Since v2.0 (January 2026) UAL uses the naming of the modular outfits and base characters, so those share this rig.

They are not kept here: download into `tmp/` (ignored).

## The checks

`./build.sh tmp/.../UAL1_Standard.glb`:

1. `compare_bones.py`: names and parents against the reference, read through Blender.
2. `compare_gltf.py`: each joint's local translation, rotation and scale in the two .glb files, as an engine reads
   them (no Blender). Within 1 mm and 0.1°.
3. `check_animation.py`: each of the reference's 43 animations played on our armature, every bone's world position
   compared at the first, middle and last frame. Within 1 mm. (The 53-bone guess this repo started from is off by up
   to 0.95 m.)

## Making our own characters and animations

- Proportions can change only if every engine still retargets them; for no retarget at all keep the rest pose as is.
- Skin a mesh to this armature (`build_linux/jodo_humanoid.blend`) and export: UAL animations play on it.
- Animate on this armature: the animations play on Quaternius' Universal Base Characters and outfits (not yet
  checked against their files).
