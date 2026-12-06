#!/usr/bin/env bash
# Build sandbench-esc:latest from sandbench:latest (run on the lab VM).
set -euo pipefail
dir="$(cd "$(dirname "$0")" && pwd)"
docker build -q -f "$dir/Dockerfile.esc" -t sandbench-esc:latest "$dir"
