#!/usr/bin/env bash
# Copy the data the video depends on into src/data (bundled at build time).
set -euo pipefail
cd "$(dirname "$0")/.."
cp ../results/summary.json src/data/summary.json
cp capture/sessions.json src/data/sessions.json
if [ -f public/vo/manifest.json ]; then cp public/vo/manifest.json src/data/manifest.json; fi
echo synced
