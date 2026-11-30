#!/usr/bin/env bash
# Remotion's headless renderer hangs ("Waiting for root component to load") when the
# project path contains non-ASCII characters (our repo lives under a CJK folder name).
# Workaround: mirror the project to an ASCII path and render there.
#   scripts/render.sh                    -> out/demo.mp4
#   scripts/render.sh still 1200 f.png   -> single frame
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${REMOTION_WORKDIR:-${TMPDIR:-/tmp}/remotion-ai-sandboxing}"
mkdir -p "$WORK"
rsync -a --delete --exclude out "$SRC/" "$WORK/"
cd "$WORK"
if [ "${1:-}" = "still" ]; then
  npx remotion still SandboxDemo "$3" --frame="$2" --log=error
else
  npx remotion render SandboxDemo "$SRC/out/demo.mp4" --codec=h264 --crf=20 --log=error
fi
