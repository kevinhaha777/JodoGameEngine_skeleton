# The skeleton

Goal: our own humanoid skeleton that Quaternius' animations play on without retargeting: the same bone names,
parents and rest pose as Quaternius' "universal humanoid rig" (Universal Animation Library 1 and 2, Universal Base
Characters, all CC0). Our characters then take the 250+ UAL animations, and our animations fit their characters.

## What is known (not yet checked against a Quaternius file)

From community projects, not from Quaternius:

- UE-style names, about 65 bones: `root` > `pelvis` > `spine_01`..`spine_03` > `neck_01` > `Head`
  ([Kokanee25/Western#529](https://github.com/Kokanee25/Western/issues/529)).
- In glTF the root carries a -90° rotation about X (Y-up export); Blender's importer takes it away.
- The rest pose differs between packs even with the same names: pelvis height 0.9167 in UAL, 0.9318 and 0.9491 in the
  female and male base bodies ([obsidianrockofthestars/twingrid#117](https://github.com/obsidianrockofthestars/twingrid/pull/117)).
  Animations follow UAL's rest pose, so that is the one to match.
- Some UAL clips use curve modifiers (fewer keys); check in the target engine
  ([Godot forum](https://forum.godotengine.org/t/bone-poses-getting-messed-up-when-going-from-one-retargeted-animation-to-another/130611)).

## code/skeleton/jodo_humanoid.json

53 bones: root, pelvis, 3 spine, neck, Head; per side clavicle, upper and lower arm, hand, 5 fingers x 3, thigh,
calf, foot, ball. Blender space: metres, Z up, facing -Y, T-pose. Pelvis at UAL's 0.9167; the rest is a guess.
The ~12 bones it lacks against 65 (twist, IK or end bones?) are unknown until a UAL file is read.

## Making it fit

1. Put a UAL file (the free Standard download, e.g. its .glb) in `tmp/`.
2. `./build.sh tmp/UAL.glb` reads its armature into `build_linux/reference.json` and lists missing and extra
   bones, parent differences and heads that are off.
3. Take the names, parents and rest heads from `reference.json` into `jodo_humanoid.json` (same format), then keep
   only what is our own: proportions are free as long as names, parents and bone directions (rolls) stay.
4. Check in an engine: a UAL clip on our skeleton with no retarget step.
