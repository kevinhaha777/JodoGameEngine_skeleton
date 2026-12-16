#!/usr/bin/env bash
# Builds the skeletons (code/skeleton/*.json: the body, jodo_humanoid, and the first-person arms, jodo_fp_arms) into
# build_linux/ as .blend, .glb and .fbx, then reads each .glb back and checks it against its file, and checks that
# the arms' bones are the body's. Needs Blender (BLENDER=path, else `blender` on PATH).
#   ./build.sh                 build and check
#   ./build.sh REF.glb...      also check against reference rigs (Quaternius' UAL1 / UAL2 .glb in tmp/): bones, the
#                              joints' rest transforms as an engine reads them, and REF's animations played on ours
#   ./build.sh --models [ID...]  also assemble the characters of code/models/catalog.json (all, or the IDs) into
#                              build_linux/models/, from the packs in JODO_MODELS (default tmp/), and check that
#                              each one's rest pose is the skeleton's (doc/MODELS.md); also the first-person
#                              clips of code/anims/fp_clips.json (fp_anims.glb)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLENDER="${BLENDER:-blender}"
command -v "$BLENDER" >/dev/null || { echo "needs Blender (set BLENDER=/path/to/blender)" >&2; exit 1; }
OUT="$ROOT/build_linux"
SKEL="$ROOT/code/skeleton/jodo_humanoid.json"
MODELS_DIR="${JODO_MODELS:-$ROOT/tmp}"
mkdir -p "$OUT"
bl() { "$BLENDER" --background --factory-startup --python-exit-code 1 --python "$@" 2>&1 | grep -E '^(built|dumped|several|checked|animations|assembled|imported|skipped|face from|body weight|left out|the save is|index|[a-z_0-9]+: [0-9]+ body|Error|Traceback|  )'; return "${PIPESTATUS[0]}"; }

MODELS="" REFS=() IDS=()
for arg in "$@"; do
	if [[ "$arg" == "--models" ]]; then MODELS=1
	elif [[ -n "$MODELS" ]]; then IDS+=("$arg")
	else REFS+=("$arg"); fi
done

for json in "$ROOT"/code/skeleton/*.json; do
	name="$(basename "$json" .json)"
	bl "$ROOT/code/build_skeleton.py" -- "$json" "$OUT"
	bl "$ROOT/code/dump_bones.py" -- "$OUT/$name.glb" "$OUT/roundtrip.json"
	python3 -I "$ROOT/code/compare_bones.py" "$json" "$OUT/roundtrip.json"
done
printf 'jodo_fp_arms in jodo_humanoid: '
python3 -I "$ROOT/code/compare_gltf.py" --part "$OUT/jodo_fp_arms.glb" "$OUT/jodo_humanoid.glb" | tail -1

for arg in ${REFS[@]+"${REFS[@]}"}; do
	REF="$(realpath "$arg")"
	echo ">> $(basename "$REF")"
	bl "$ROOT/code/dump_bones.py" -- "$REF" "$OUT/reference.json"
	python3 -I "$ROOT/code/compare_bones.py" "$SKEL" "$OUT/reference.json"
	python3 -I "$ROOT/code/compare_gltf.py" "$OUT/jodo_humanoid.glb" "$REF"
	bl "$ROOT/code/check_animation.py" -- "$OUT/jodo_humanoid.glb" "$REF"
	printf 'jodo_fp_arms: '
	bl "$ROOT/code/check_animation.py" -- "$OUT/jodo_fp_arms.glb" "$REF" | tail -1
done

if [[ -n "$MODELS" ]]; then
	echo ">> models from $MODELS_DIR"
	mkdir -p "$OUT/models"
	# Fallout 4 models from the user's own mods and game (code/models/fo4.json); skipped when they are not there
	bl "$ROOT/code/import_fo4.py" -- "$OUT/jodo_humanoid.blend" "$ROOT/code/models/fo4.json" \
		"${JODO_MODS:-$(cd "$ROOT/.." && pwd)}" "$MODELS_DIR/fo4"
	# VRM characters (VRoid's) from .vrm files in the models folder (code/models/vrm.json); skipped when not there
	bl "$ROOT/code/import_vrm.py" -- "$OUT/jodo_humanoid.blend" "$ROOT/code/models/vrm.json" "$MODELS_DIR" \
		"$MODELS_DIR/vrm"
	# the catalog's ids (fp_anims and fo4_clips are clip files, made below)
	CAT=()
	for i in ${IDS[@]+"${IDS[@]}"}; do [[ "$i" == fp_anims || "$i" == fo4_clips ]] || CAT+=("$i"); done
	if [[ ${#IDS[@]} -eq 0 || ${#CAT[@]} -gt 0 ]]; then
		bl "$ROOT/code/assemble.py" -- "$OUT/jodo_humanoid.blend" "$ROOT/code/models/catalog.json" \
			"$ROOT/code/models/sockets.json" "$MODELS_DIR" "$OUT/models" ${CAT[@]+"${CAT[@]}"}
		# characters on a mod body's skeleton: bound in the pose their mesh was made in, as the game binds it
		python3 -I "$ROOT/code/bind_fo4.py" "$ROOT/code/models/catalog.json" "$OUT" "$OUT/models" ${CAT[@]+"${CAT[@]}"}
	fi
	# Fallout 4's own clips on our skeleton, from the user's game (fo4.json `clips`); skipped without it
	if [[ ${#IDS[@]} -eq 0 || " ${IDS[*]} " == *" fo4_clips "* ]]; then
		bl "$ROOT/code/fo4_clips.py" -- "$OUT/jodo_humanoid.blend" "$ROOT/code/models/fo4.json" "$OUT" \
			"$OUT/models/fo4_clips.glb"
	fi
	FINGERS="$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["fingers"]["file"])' "$ROOT/code/anims/fp_clips.json")"
	if [[ ${#IDS[@]} -eq 0 || " ${IDS[*]} " == *" fp_anims "* ]]; then
		if [[ -e "$MODELS_DIR/$FINGERS" ]]; then
			bl "$ROOT/code/fp_anims.py" -- "$OUT/jodo_fp_arms.blend" "$ROOT/code/anims/fp_clips.json" \
				"$ROOT/code/models/sockets.json" "$MODELS_DIR" "$OUT/models/fp_anims.glb"
		else
			echo "skipped fp_anims: not in $MODELS_DIR: $FINGERS"
		fi
	fi
	for glb in "$OUT"/models/*.glb; do
		[[ -e "$glb" ]] || continue
		[[ ${#IDS[@]} -eq 0 || " ${IDS[*]} " == *" $(basename "$glb" .glb) "* ]] || continue
		printf '%s: ' "$(basename "$glb" .glb)"
		rig=jodo_humanoid; [[ "$(basename "$glb")" == fp_* ]] && rig=jodo_fp_arms
		# a mod body's or VRM's characters are on our skeleton made its size (code/import_fo4.py, import_vrm.py)
		own="$(python3 -I -c 'import json,sys; c=json.load(open(sys.argv[1])); i=sys.argv[2]
print(next((s[i].get("skeleton","") for s in (c.get("characters",{}),c.get("garments",{}),c.get("bodies",{})) if i in s),""))' \
			"$ROOT/code/models/catalog.json" "$(basename "$glb" .glb)")"
		[[ -n "$own" && "$own" != jodo_* && -e "$OUT/$own.glb" ]] && rig="$own"
		python3 -I "$ROOT/code/compare_gltf.py" "$glb" "$OUT/$rig.glb" | tail -1
	done
	# a mod body's or VRM's skeleton: our bones, each pointing and turning as ours, only longer or shorter
	for glb in "$OUT"/fo4_*.glb "$OUT"/vrm_*.glb; do
		[[ -e "$glb" ]] || continue
		printf '%s in jodo_humanoid: ' "$(basename "$glb" .glb)"
		python3 -I "$ROOT/code/compare_gltf.py" --sized "$glb" "$OUT/jodo_humanoid.glb" | tail -1
	done
	python3 -I "$ROOT/code/manifest.py" "$ROOT/code/models/catalog.json" "$OUT/models"
fi
