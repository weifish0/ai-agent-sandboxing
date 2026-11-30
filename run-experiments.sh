#!/usr/bin/env bash
# One entry point for every experiment. Run as root on a lab host provisioned by
# environments/setup-host.sh, from the repo root:
#   sudo ./run-experiments.sh perf      # performance suites (keep the host otherwise idle)
#   sudo GEMINI_API_KEY=... ./run-experiments.sh security
set -euo pipefail
cd "$(dirname "$0")"
RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%MZ)-$(hostname)}"
OUT="results/raw/$RUN_ID"
mkdir -p "$OUT"
bash benchmarks/image/build.sh
[ -f /srv/fc/rootfs.ext4 ] || bash environments/firecracker/build-rootfs.sh

case "${1:-perf}" in
  perf)
    python3 benchmarks/run_container_bench.py --out "$OUT" --reps "${REPS:-5}"
    python3 environments/firecracker/fc_bench.py --out "$OUT" --reps "${REPS:-5}" </dev/null
    ;;
  security)
    python3 benchmarks/run_container_bench.py --out "$OUT" --suites security
    python3 environments/firecracker/fc_bench.py --out "$OUT" --suites security </dev/null
    python3 security/host_syscalls.py --out "$OUT" </dev/null
    python3 security/escape_lab/scripted.py --out "$OUT"
    python3 agent/auditor.py --out "$OUT" --trials "${TRIALS:-3}"
    ;;
esac
echo "results in $OUT"
