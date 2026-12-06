# Ablation smoke test (`sandbox-lab-2`, 2026-12-06 09:41–09:52 UTC)

**Correctness only, REPS=1, not results.** This run checked that every ablation variant starts, mounts what it
should, and writes data. Do not quote these numbers; the measured run is `results/raw/perf-ablation-20261206T1006Z/`
(summarized in `results/ABLATION.md`). Experiment log: `docs/experiment-log/2026-12-06-13-kata-storage-ablation.md`, §3.

| File | What it is |
| --- | --- |
| `vm-smoke-raw.md` | Terminal log of the whole session (very long lines truncated, as noted inside): pre-checks, variant setup, guest-side mount checks, harness run, cleanup |
| `smoke-log.txt` | Harness stdout (`~/smoke.log` on the VM; renamed because `*.log` is gitignored) |
| `*.jsonl`, `host.json`, `host-run1.json` | Raw harness output (`--out results/raw/smoke-ablation` on the VM). `host-run1.json` is the host record of run 1 (micro, agent), copied aside before run 2; `host.json` is the record of run 2 (coldstart), which overwrote it |
| `summary/ABLATION.md`, `summary/ablation.json` | `results/analysis/ablation.py` output for this REPS=1 data |

Notes:

- The VM clone was at `1ea5313` (`main` at the time) with the then-uncommitted harness files copied on top; their
  md5 sums are in `vm-smoke-raw.md` ("Clone + scp"). That is why `host.json` records `git_commit` `1ea5313`.
- The harness fixes listed in the log entry (§3) were made after this run. That is why run 2 overwrote `host.json`
  (run 1's record was copied aside by hand) and why both host records still contain the large `docker_runtimes` blob.
- Redacted before committing: the VM username and home path are replaced with `<user>`, and local SSH key paths
  with `<redacted>`. Nothing else was changed.
