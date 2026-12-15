#!/usr/bin/env bash
# The character editor in JodoGameEngine: swap body, garments, weapons and clip, save outfits.
# Same as ./run_demo_skeleton.sh --edit; extra arguments go to the engine (e.g. --pick "outfit=gunner").
#   Up/Down row, Left/Right change, Enter save, N save as new, Delete remove, R random,
#   A/D or left-drag turn, W/S or wheel zoom, Space pause, P print the picks.
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/run_demo_skeleton.sh" --edit "$@"
