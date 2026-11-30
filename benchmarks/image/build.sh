#!/usr/bin/env bash
# Build `sandbench:latest` (run on the lab host from the repo root).
set -euo pipefail
ctx=$(mktemp -d)
mkdir -p "$ctx/bin"
gcc -O2 -w -static -o "$ctx/bin/sysbench" benchmarks/microbench/sysbench.c
gcc -O2 -w -static -o "$ctx/bin/syscall_scan" security/syscall_scan.c
cp -r benchmarks/workloads "$ctx/workloads"
cp -r security/probe.sh "$ctx/workloads/"
mkdir -p "$ctx/tasks" && cp agent/tasks/tasks.jsonl "$ctx/tasks/"
cp benchmarks/image/Dockerfile "$ctx/"
docker build -q -t sandbench:latest "$ctx"
rm -rf "$ctx"
# Same binary for the native (no sandbox) baseline.
gcc -O2 -w -static -o /tmp/sysbench-host benchmarks/microbench/sysbench.c
install -D -m 0755 /tmp/sysbench-host /opt/bench-host/sysbench
