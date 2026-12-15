# JodoGameEngine_skeleton

Our own humanoid skeleton with the bones and rest pose of Quaternius' universal humanoid rig (CC0): the 86 animations of
Quaternius' Universal Animation Library 1 and 2 play on it with no retarget, within 1 mm. The skeleton is a bone list file; Blender builds it into .blend, .glb and .fbx.

```
./build.sh                 # build_linux/jodo_humanoid.{blend,glb,fbx}, read back and checked
./build.sh tmp/UAL*.glb    # also checked against Quaternius .glb files: bones, rest transforms, their animations
./run.sh                   # build, then open in Blender
./build.sh --models        # characters (parts + weapons in sockets) on the skeleton: build_linux/models/
./run.sh preview Sword_Idle  # them side by side playing a UAL animation, as a .png
./run_demo_skeleton.sh     # them in JodoGameEngine (../JodoGameEngine), on its fitting map
./run_demo_skeleton.sh --edit  # the character editor there: swap body, garments, weapons, animation
./run_edit.sh               # the same (run_edit.bat on Windows, with models built on Linux/WSL)
```

Needs Blender (tested with 5.3; `BLENDER=/path/to/blender` if not on PATH) and Python 3.

- [doc/SKELETON.md](doc/SKELETON.md): the bones, what is known of Quaternius' rig, how to make it fit
- [doc/MODELS.md](doc/MODELS.md): the model system: parts, weapons, sockets, characters
- [doc/REPO_LAYOUT.md](doc/REPO_LAYOUT.md): where things live
