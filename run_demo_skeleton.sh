#!/usr/bin/env bash
# The skeleton's characters in JodoGameEngine: builds them (./build.sh --models), then runs the engine next to
# this repo on its `fitting` map, where three bodies drawn from build_linux/models/*.glb walk about, playing
# UAL's clips on our rig with no retarget. The engine picks which character each body is
# (its code/assets/render/models.json `rig` and look.json `bodies`).
#   ./run_demo_skeleton.sh                              the window (WASD, mouse look; click to capture, Esc lets go)
#   ./run_demo_skeleton.sh --at-tick 240 --shot f.bmp   run 4 seconds, save the last frame, quit
#   ./run_demo_skeleton.sh --edit                       the character editor: swap body, garments, weapons, clip
#                                                       (up/down row, left/right change, A/D turn, W/S zoom)
#   JODO_ENGINE=DIR    the engine's repo (default ../JodoGameEngine)
#   JODO_MODS=DIR      where the engine finds this repo's folder (default: the folder both repos are in)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENGINE="${JODO_ENGINE:-$ROOT/../JodoGameEngine}"
[[ -x "$ENGINE/run.sh" ]] || { echo "no JodoGameEngine at $ENGINE (set JODO_ENGINE)" >&2; exit 1; }
export JODO_MODS="${JODO_MODS:-$(cd "$ROOT/.." && pwd)}"
[[ "$(basename "$ROOT")" == "JodoGameEngine_skeleton" ]] || echo "note: the engine looks for JodoGameEngine_skeleton/ under $JODO_MODS" >&2
"$ROOT/build.sh" --models >/dev/null
echo ">> characters: $(ls "$ROOT"/build_linux/models/*.glb | xargs -n1 basename | tr '\n' ' ')"
exec "$ENGINE/run.sh" fitting "$@"
