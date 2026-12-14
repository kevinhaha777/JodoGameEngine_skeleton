#!/usr/bin/env bash
# Builds, then shows.
#   ./run.sh                               the skeleton in Blender
#   ./run.sh model ID                      the character ID (code/models/catalog.json) in Blender
#   ./run.sh preview [ACTION[@F]] [ID...]  the characters (default all) side by side playing a UAL1/UAL2 animation
#                                          (default Sword_Idle; F: 0..1 through it; "rest": the rest pose),
#                                          rendered to build_linux/models/preview_ACTION.png and opened
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLENDER="${BLENDER:-blender}"
MODELS_DIR="${JODO_MODELS:-$ROOT/tmp}"
OUT="$ROOT/build_linux"
case "${1:-}" in
	"")
		"$ROOT/build.sh"
		exec "$BLENDER" "$OUT/jodo_humanoid.blend" ;;
	model)
		[[ -n "${2:-}" ]] || { sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
		"$ROOT/build.sh" --models "$2"
		exec "$BLENDER" "$OUT/models/$2.blend" ;;
	preview)
		WHAT="${2:-Sword_Idle}"
		shift $(( $# >= 2 ? 2 : 1 ))
		"$ROOT/build.sh" --models "$@"
		NAME="${WHAT%@*}"
		UAL="$(find "$MODELS_DIR" -name 'UAL1_Standard.glb' -path '*Unreal-Godot*' | head -1)"
		if [[ "$NAME" != rest && -n "$UAL" ]] && ! python3 -I - "$UAL" "$NAME" <<'EOF'
import json, struct, sys
d = open(sys.argv[1], "rb").read(); n = struct.unpack_from("<I", d, 12)[0]
sys.exit(0 if any(a["name"] == sys.argv[2] for a in json.loads(d[20:20 + n]).get("animations", [])) else 1)
EOF
		then UAL="$(find "$MODELS_DIR" -name 'UAL2_Standard.glb' -path '*Unreal-Godot*' | head -1)"; fi
		[[ -n "$UAL" ]] || { echo "no UAL1_Standard.glb / UAL2_Standard.glb under $MODELS_DIR" >&2; exit 1; }
		CHARS=()
		if [[ $# -gt 0 ]]; then for id in "$@"; do CHARS+=("$OUT/models/$id.glb"); done
		else for g in "$OUT"/models/*.glb; do CHARS+=("$g"); done; fi
		PNG="$OUT/models/preview_$NAME.png"
		"$BLENDER" --background --factory-startup --python-exit-code 1 --python "$ROOT/code/preview.py" -- \
			"$UAL" "$PNG" "$WHAT" "${CHARS[@]}" 2>&1 | grep -E '^(rendered|Error|Traceback)'
		{ command -v xdg-open >/dev/null && xdg-open "$PNG"; } >/dev/null 2>&1 || open "$PNG" || true ;;
	*)
		sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
