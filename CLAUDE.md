# CLAUDE.md

- Follow [doc/REPO_LAYOUT.md](doc/REPO_LAYOUT.md): source in `code/`, docs in `doc/`, build/run only through
  `build.*` / `run.*`, scratch in `tmp/`.
- [doc/SKELETON.md](doc/SKELETON.md) first. The skeleton is `code/skeleton/*.json`; the Blender scripts only build,
  read and compare it. `code/bones.py`, `code/compare_bones.py` and `code/compare_gltf.py` are plain Python (no bpy).
- Bone names, parents and rest pose follow Quaternius' rig (read from UAL1_Standard.glb); after any change to the
  skeleton, `./build.sh <UAL .glb>` must still say `same` and `play the same`.
- Quaternius' files are not kept here: put them in `tmp/` (ignored).
- Code comments are English only.
