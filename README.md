# JodoGameEngine_skeleton

Our own humanoid skeleton, made to fit Quaternius' universal humanoid rig (CC0), so Quaternius' animations play on our
characters and ours on theirs. The skeleton is a bone list file; Blender builds it into .blend, .glb and .fbx.

```
./build.sh                 # build_linux/jodo_humanoid.{blend,glb,fbx}, read back and checked
./build.sh tmp/UAL.glb     # also compared against a Quaternius rig
./run.sh                   # build, then open in Blender
```

Needs Blender (tested with 5.3; `BLENDER=/path/to/blender` if not on PATH) and Python 3.

- [doc/SKELETON.md](doc/SKELETON.md): the bones, what is known of Quaternius' rig, how to make it fit
- [doc/REPO_LAYOUT.md](doc/REPO_LAYOUT.md): where things live
