# CLAUDE.md

- Follow [doc/REPO_LAYOUT.md](doc/REPO_LAYOUT.md): source in `code/`, docs in `doc/`, build/run only through
  `build.*` / `run.*`, scratch in `tmp/`.
- [doc/SKELETON.md](doc/SKELETON.md) first. The skeleton is `code/skeleton/*.json`; the Blender scripts only build,
  read and compare it. `code/bones.py`, `code/compare_bones.py` and `code/compare_gltf.py` are plain Python (no bpy).
- Bone names, parents and rest pose follow Quaternius' rig (read from UAL1_Standard.glb); after any change to the
  skeleton, `./build.sh <UAL .glb>` must still say `same` and `play the same`.
- [doc/MODELS.md](doc/MODELS.md) for the model system (code/models/*.json, code/assemble.py): characters must stay
  `same` as the skeleton after `./build.sh --models` (a mod body's twist
  joints aside: the engine turns them); check holds by eye with `./run.sh preview`. A mod body
  (Fallout 4) or a VRM character (code/import_vrm.py) keeps the mod's size: our skeleton made its size part by part (`--sized`: same bones and turns, joints where the mod has them),
  and its characters `same` as that; without a mod, our size.
- Weapons and props are low-poly; only characters need good models.
- Quaternius' files are not kept here: put them in `tmp/` (ignored), or point JODO_MODELS at them.
- Code comments are English only.
