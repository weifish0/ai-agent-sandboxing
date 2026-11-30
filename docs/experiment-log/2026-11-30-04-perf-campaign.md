# Performance campaign (host A)

| | |
| --- | --- |
| Date / time (UTC) | 2026-11-30 07:32–08:36 |
| Run by | Claude Opus 5.5 |
| Status | done; some Firecracker rows **superseded** twice |
| Host | `sandbox-lab` (n2-standard-8), `results/raw/perf-n2s8/host.json` |
| Code | `run-experiments.sh perf`, `benchmarks/run_container_bench.py`, `environments/firecracker/fc_bench.py` |
| Raw data | `results/raw/perf-n2s8/*.jsonl` · invalidated rows: `results/raw/perf-n2s8/superseded/` |

## Procedure
- Command: `sudo ./run-experiments.sh perf`, run with `nohup` on the VM.
- Repetitions:
  - cold start 20×, shuffled across runtimes every round
  - exec 30×
  - micro, I/O, and network 5×
  - agent workload 2× over the 20 tasks
  - density 2× with 10 sandboxes
- Analysis: `python3 results/analysis/analyze.py results/raw/perf-n2s8 results/raw/security-n2s8` produces
  `results/summary.json` and `results/RESULTS.md`.

## Results
See `results/RESULTS.md`. Headline numbers: cold start p50 runc 230 ms, gVisor 206 ms, Kata+CLH 2,732 ms,
Firecracker 399 ms. Agent geomean vs runc: gVisor 1.30×, Kata+CLH 2.09×, Firecracker 1.00×.

## Problems & changes after seeing data
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| Firecracker agent tasks `socket_echo` and `http_localhost` failed: `Network is unreachable` (36/40 PASS) | `fc-init` brought up `lo` only when a NIC was configured | `ip link set lo up` unconditionally; re-ran the FC agent suite. Old rows: `superseded/agent-firecracker-no-loopback.jsonl` | Firecracker only (containers already had loopback) |
| After the loopback fix, Firecracker looked **faster** than runc (0.93×) on `/tmp`-heavy tasks | `fc-init` mounted `/tmp` as tmpfs (RAM), while containers write `/tmp` to disk | Bind-mount `/tmp` from the scratch disk; re-ran the FC agent, sysbench, fileops, fio, and pip suites. Old rows: `superseded/*-tmp-on-tmpfs.jsonl` | Firecracker only, to match the containers |

The second fix moved Firecracker's number *against* the microVM (0.93× → 1.00×). It was made because the condition
was unfair, not because of the direction of the result. Both superseded sets are excluded from analysis
(see `superseded/README.md`).
