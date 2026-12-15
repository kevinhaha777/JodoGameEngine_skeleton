#!/usr/bin/env bash
# Builds the skeleton (code/skeleton/jodo_humanoid.json) into build_linux/ as .blend, .glb and .fbx, then reads the
# .glb back and checks it against the file. Needs Blender (BLENDER=path, else `blender` on PATH).
#   ./build.sh                 build and check
#   ./build.sh REF.glb...      also check against reference rigs (Quaternius' UAL1 / UAL2 .glb in tmp/): bones, the
#                              joints' rest transforms as an engine reads them, and REF's animations played on ours
#   ./build.sh --models [ID...]  also assemble the characters of code/models/catalog.json (all, or the IDs) into
#                              build_linux/models/, from the packs in JODO_MODELS (default tmp/), and check that
#                              each one's rest pose is the skeleton's (doc/MODELS.md)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLENDER="${BLENDER:-blender}"
command -v "$BLENDER" >/dev/null || { echo "needs Blender (set BLENDER=/path/to/blender)" >&2; exit 1; }
OUT="$ROOT/build_linux"
SKEL="$ROOT/code/skeleton/jodo_humanoid.json"
MODELS_DIR="${JODO_MODELS:-$ROOT/tmp}"
mkdir -p "$OUT"
bl() { "$BLENDER" --background --factory-startup --python-exit-code 1 --python "$@" 2>&1 | grep -E '^(built|dumped|several|checked|animations|assembled|skipped|index|[a-z_0-9]+: [0-9]+ body|Error|Traceback|  )'; return "${PIPESTATUS[0]}"; }

MODELS="" REFS=() IDS=()
for arg in "$@"; do
	if [[ "$arg" == "--models" ]]; then MODELS=1
	elif [[ -n "$MODELS" ]]; then IDS+=("$arg")
	else REFS+=("$arg"); fi
done

bl "$ROOT/code/build_skeleton.py" -- "$SKEL" "$OUT"
bl "$ROOT/code/dump_bones.py" -- "$OUT/jodo_humanoid.glb" "$OUT/roundtrip.json"
python3 -I "$ROOT/code/compare_bones.py" "$SKEL" "$OUT/roundtrip.json"

for arg in ${REFS[@]+"${REFS[@]}"}; do
	REF="$(realpath "$arg")"
	echo ">> $(basename "$REF")"
	bl "$ROOT/code/dump_bones.py" -- "$REF" "$OUT/reference.json"
	python3 -I "$ROOT/code/compare_bones.py" "$SKEL" "$OUT/reference.json"
	python3 -I "$ROOT/code/compare_gltf.py" "$OUT/jodo_humanoid.glb" "$REF"
	bl "$ROOT/code/check_animation.py" -- "$OUT/jodo_humanoid.glb" "$REF"
done

if [[ -n "$MODELS" ]]; then
	echo ">> models from $MODELS_DIR"
	mkdir -p "$OUT/models"
	bl "$ROOT/code/assemble.py" -- "$OUT/jodo_humanoid.blend" "$ROOT/code/models/catalog.json" \
		"$ROOT/code/models/sockets.json" "$MODELS_DIR" "$OUT/models" ${IDS[@]+"${IDS[@]}"}
	for glb in "$OUT"/models/*.glb; do
		[[ -e "$glb" ]] || continue
		[[ ${#IDS[@]} -eq 0 || " ${IDS[*]} " == *" $(basename "$glb" .glb) "* ]] || continue
		printf '%s: ' "$(basename "$glb" .glb)"
		python3 -I "$ROOT/code/compare_gltf.py" "$glb" "$OUT/jodo_humanoid.glb" | tail -1
	done
	python3 -I "$ROOT/code/manifest.py" "$ROOT/code/models/catalog.json" "$OUT/models"
fi
