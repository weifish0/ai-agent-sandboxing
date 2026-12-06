# Smoke test for logs 14 and 15 (correctness only, not results)

REPS=1 on `sandbox-lab`, 2026-12-06 15:01:53–15:06:32 UTC, code = main `04faaa5` + the same as-run patch as the
timing runs (sha256 `9e903e8319b1e18913cf186012c2a1fdbc023581f0d8aeb9fe49018fe469fb47`). That patch is stored
split by file, not in this directory: `results/raw/residual-20261206T1507Z/code.patch` (`benchmarks/`,
`results/analysis/ablation.py`, `results/ablation.json`) and `results/raw/h1-snapshot-20261206T1529Z/code.patch`
(`environments/firecracker/`).

- `log14/`: `run_container_bench.py --reps 1 --suites residual` on runc-tmpfs, kata-clh-tmpfs,
  kata-clh-fs-always-tmpfs, kata-dragonball-tmpfs and runsc. Used to check the mini root setup, `/tmp` fstype,
  chroot, CPU pinning and tier-2 PASS counts.
- `log15/`: `fc_bench.py --reps 1 --suites snapshot`. Used to check snapshot create and restore.

Do not use these numbers as results. The timing runs are `results/raw/residual-20261206T1507Z/` (log 14) and
`results/raw/h1-snapshot-20261206T1529Z/` (log 15).
