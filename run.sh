#!/usr/bin/env bash
# Builds the skeleton, then opens it in Blender.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$ROOT/build.sh" "$@"
exec "${BLENDER:-blender}" "$ROOT/build_linux/jodo_humanoid.blend"
