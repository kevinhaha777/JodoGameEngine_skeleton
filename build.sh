#!/usr/bin/env bash
# Builds the skeleton (code/skeleton/jodo_humanoid.json) into build_linux/ as .blend, .glb and .fbx, then reads the
# .glb back and checks it against the file. Needs Blender (BLENDER=path, else `blender` on PATH).
#   ./build.sh                 build and check
#   ./build.sh REF.glb...      also check against reference rigs (Quaternius' UAL1 / UAL2 .glb in tmp/): bones, the
#                              joints' rest transforms as an engine reads them, and REF's animations played on ours
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLENDER="${BLENDER:-blender}"
command -v "$BLENDER" >/dev/null || { echo "needs Blender (set BLENDER=/path/to/blender)" >&2; exit 1; }
OUT="$ROOT/build_linux"
SKEL="$ROOT/code/skeleton/jodo_humanoid.json"
mkdir -p "$OUT"
bl() { "$BLENDER" --background --factory-startup --python-exit-code 1 --python "$@" 2>&1 | grep -E '^(built|dumped|several|checked|animations|Error|Traceback|  )'; return "${PIPESTATUS[0]}"; }

bl "$ROOT/code/build_skeleton.py" -- "$SKEL" "$OUT"
bl "$ROOT/code/dump_bones.py" -- "$OUT/jodo_humanoid.glb" "$OUT/roundtrip.json"
python3 -I "$ROOT/code/compare_bones.py" "$SKEL" "$OUT/roundtrip.json"

for arg in "$@"; do
	REF="$(realpath "$arg")"
	echo ">> $(basename "$REF")"
	bl "$ROOT/code/dump_bones.py" -- "$REF" "$OUT/reference.json"
	python3 -I "$ROOT/code/compare_bones.py" "$SKEL" "$OUT/reference.json"
	python3 -I "$ROOT/code/compare_gltf.py" "$OUT/jodo_humanoid.glb" "$REF"
	bl "$ROOT/code/check_animation.py" -- "$OUT/jodo_humanoid.glb" "$REF"
done
