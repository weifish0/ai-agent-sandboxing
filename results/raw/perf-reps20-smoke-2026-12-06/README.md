# Smoke test for log 17 (correctness only, not results)

`--reps 2` on `sandbox-lab`, 2026-12-06 20:42:58–20:49:59 UTC, code = `b8bf24b` (main, no patch). Commands:

```bash
sudo python3 benchmarks/run_container_bench.py --out results/raw/perf-reps20-smoke-2026-12-06 --reps 2 --suites network,agent,density
sudo python3 environments/firecracker/fc_bench.py --out results/raw/perf-reps20-smoke-2026-12-06 --reps 2 --suites network,agent,density </dev/null
```

Used to check the go/no-go criteria fixed before the run: both commands `RC=0`; agent 20/20 PASS on all 7 runtimes;
8 `net` rows per runtime (2 reps × 4 metrics, including `http_mean_ms`); one `density` row per runtime.
All passed. Do not use these numbers as results; the timing run is `results/raw/perf-reps20-20261206T2050Z/`.
