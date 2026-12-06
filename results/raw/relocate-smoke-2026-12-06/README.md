# Smoke test for log 16 (correctness only, not results)

REPS=1 on `sandbox-lab`, 2026-12-06 19:23:50–19:25:45 UTC, code = `d397704` + the same as-run patch as the timing run
(`results/raw/relocate-20261206T1926Z/code.patch`, sha256 `66a2c2513e457dab8c81a35feb9cf6aa3db482772d6d6caa682eafc1e246df55`).
Command: `run_container_bench.py --reps 1 --suites relocate --runtimes runc-tmpfs,kata-clh-tmpfs`.

Used to check the go/no-go criteria fixed before the run: 19 tasks PASS in A/B1/B2/B2p on both runtimes
(`env_and_proc` fails in B2/B2p by design: no `/proc` in the chroot), `mknod` ok, B2p affinity `[0]`, chroot `sh` works.
Do not use these numbers as results; the timing run is `results/raw/relocate-20261206T1926Z/`.
