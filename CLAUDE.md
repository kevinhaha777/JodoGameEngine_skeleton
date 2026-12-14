# CLAUDE.md

- Follow [doc/REPO_LAYOUT.md](doc/REPO_LAYOUT.md): source in `code/`, docs in `doc/`, build/run only through
  `build.*` / `run.*`, scratch in `tmp/`.
- [doc/SKELETON.md](doc/SKELETON.md) first. The skeleton is `code/skeleton/*.json`; the Blender scripts only build,
  read and compare it. `code/bones.py` and `code/compare_bones.py` are plain Python (no bpy).
- Bone names, parents and rest pose follow Quaternius' rig; never rename a bone without checking against a UAL file.
- Quaternius' files are not kept here: put them in `tmp/` (ignored).
- Code comments are English only.
