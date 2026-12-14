#!/usr/bin/env bash
# Builds the skeleton (code/skeleton/jodo_humanoid.json) into build_linux/ as .blend, .glb and .fbx, then reads the
# .glb back and checks it against the file. Needs Blender (BLENDER=path, else `blender` on PATH).
#   ./build.sh                 build and check
#   ./build.sh REF.{glb,fbx}   also compare against a reference rig (e.g. a Quaternius UAL file in tmp/)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLENDER="${BLENDER:-blender}"
command -v "$BLENDER" >/dev/null || { echo "needs Blender (set BLENDER=/path/to/blender)" >&2; exit 1; }
OUT="$ROOT/build_linux"
SKEL="$ROOT/code/skeleton/jodo_humanoid.json"
mkdir -p "$OUT"
bl() { "$BLENDER" --background --factory-startup --python-exit-code 1 --python "$@" 2>&1 | grep -E '^(built|dumped|several|Error|Traceback|  )' || true; }

bl "$ROOT/code/build_skeleton.py" -- "$SKEL" "$OUT"
bl "$ROOT/code/dump_bones.py" -- "$OUT/jodo_humanoid.glb" "$OUT/roundtrip.json"
python3 -I "$ROOT/code/compare_bones.py" "$SKEL" "$OUT/roundtrip.json"

if [[ $# -gt 0 ]]; then
	REF="$(realpath "$1")"
	bl "$ROOT/code/dump_bones.py" -- "$REF" "$OUT/reference.json"
	python3 -I "$ROOT/code/compare_bones.py" "$SKEL" "$OUT/reference.json"
fi
