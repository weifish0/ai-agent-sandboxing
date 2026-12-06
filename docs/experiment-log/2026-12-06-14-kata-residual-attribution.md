# Residual Kata gap: rootfs loading vs cross-vCPU wakeups

| | |
| --- | --- |
| Date / time (UTC) | 2026-12-06 15:00:37 (pre-checks) · 15:01:53–15:06:32 (smoke test) · 15:07:36–15:29:53 (timing run), all on `sandbox-lab` |
| Run by | Workstream A owner with Claude Code (Claude Opus 5.5, auto mode); the VM steps were done by Claude subagents |
| Status | done |
| Host | `sandbox-lab` (GCE `n2-standard-8`, nested virt, kernel `7.0.0-1018-gcp`, Kata 4.4.0, runsc `release-20261123.2`, Firecracker v1.18.0), `results/raw/residual-20261206T1507Z/host.json` |
| Code | `main` `04faaa5` + the as-run patch (`host.json` records `04faaa5`). That patch (sha256 `9e903e8319b1e18913cf186012c2a1fdbc023581f0d8aeb9fe49018fe469fb47`) is stored split by file: `results/raw/residual-20261206T1507Z/code.patch` holds its `benchmarks/`, `results/analysis/ablation.py` and `results/ablation.json` hunks, and Log 15's `results/raw/h1-snapshot-20261206T1529Z/code.patch` holds its `environments/firecracker/` hunks. See "Data traceability" |
| Raw data | timing run: `results/raw/residual-20261206T1507Z/` (`residual.jsonl`, `residual_agent.jsonl`, `residual_setup.jsonl`, `terminal.txt`) · tables: `results/raw/residual-20261206T1507Z/summary/ABLATION.md` and `summary/ablation.json` · smoke test: `results/raw/residual-smoke-2026-12-06/log14/` |

## Goal

Log 13 moved `/work` and `/tmp` off virtio-fs, and Kata was still 1.57× `runc-tmpfs` on the agent workload. That log
did not attribute the remainder. The remainder is also the core of literature hypothesis **H6**
(`docs/research/literature-review.md` §11): wall-clock gaps should concentrate in startup, Python import metadata I/O
and subprocess calls. This run tests three hypotheses inside one warm sandbox per runtime:

- **H-a (rootfs loading):** the extra time comes from loading the interpreter, the standard library, shared libraries
  and tools from the rootfs, which is still on virtio-fs in every Kata variant.
- **H-b (cross-vCPU wakeups):** waking a thread or process on another vCPU costs an IPI or halt VM exit, which slows
  thread and IPC tasks.
- **H-c (unexplained):** whatever is left after H-a and H-b, reported as is.

### Evidence before the run (Log 13 and `perf-n2s8` data)

- **Page faults (nested EPT) are not the cause.** `sysbench mmap_touch_1MiB` is 228–231 µs on every Kata·CLH variant
  and 264–265 µs on runc (`results/ablation.json`, `sysbench_ns.mmap_touch_1MiB_ns`). Kata is faster, not slower.
- **The `open()` call alone is not the cause.** In `perf-n2s8` (`results/summary.json`), Kata·Dragonball `open_close`
  costs 1.05 µs (runc 1.30 µs, kata-clh 126.9 µs). Dragonball still has the same fixed cost as CLH on short tasks:
  `env_and_proc` takes 0.068 s on Dragonball, 0.067 s on CLH and 0.028 s on runc, and `subprocess_pipeline` takes
  1.29 s on Dragonball vs 0.36 s on runc. So H-a is stated broadly as "loading files from the virtio-fs rootfs", not
  as "the cost of `open()`".
- **Wakeups are a candidate.** Unpinned `pipe_pingpong` is 32.1 µs on kata-clh vs 9.3 µs on runc (3.45×,
  `results/ablation.json`).

Expected outcome if H-a holds: Kata's probes are slow only when they load from `/`. When the same binaries come from a
guest-tmpfs copy, Kata should be close to runc, and the same swap should change nothing on runc.

**Outcome in short:** H-a holds. Rootfs loading over virtio-fs explains about two-thirds of the Log 13 remainder on
kata-clh: 1.48× → 1.15× `runc-tmpfs` on the 19 tasks other than `subprocess_pipeline`, and that 20th task has a
per-command gap that matches tier 1's rootfs cost. The 20-task view (1.60× → 1.26×) is a lower bound, because tier 2
B leaves some rootfs reads in place (Method). Cross-vCPU wakeups (H-b) are the candidate for the thread/IPC leftovers.

## Procedure

### 1. Method

`benchmarks/workloads/residual_probe.py` (standard library only) is piped into `docker exec -i <cid> python3 -`, so the
`sandbench` image is not rebuilt. Each runtime gets one warm container. The probe first builds a **mini root** in
`/tmp/mini`, which is a guest tmpfs in every `*-tmpfs` variant and in runsc. It holds `python3.12` with its whole
standard library (including `lib-dynload` and `__pycache__`), `sh`, `dash`, `wc`, `sort`, `true` and `echo`, every
shared library that `ldd` reports for them plus `ld-linux`, and `/etc/ld.so.cache`. The mini root is identical on all
five runtimes: 48,155,176 bytes, 1,020 files, 20 libraries (`residual_setup.jsonl`).

**Tier 1: mechanism probes (chroot, one variable).** Both conditions run the same code,
`subprocess.run(cmd, preexec_fn=enter(root))`, where `enter` does `os.chroot(root)` and then `os.chdir("/")`:

- A: `root = "/"` (the rootfs)
- B: `root = "/tmp/mini"` (the guest-tmpfs copy)

A and B alternate, and the order flips every iteration. `preexec_fn` turns off Python's vfork / `posix_spawn` fast
path, so absolute times are inflated. The analysis uses only A−B differences, never the absolute values.

| Metric | What runs | Runs per rep and condition |
| --- | --- | --- |
| `py_bare_ms` | `python3 -I -S -c pass` (interpreter exec only) | 30 |
| `py_start_ms` | `python3 -c pass` | 30 |
| `py_import_ms` | `python3 -c "import json,re,sqlite3,hashlib,tarfile,gzip,asyncio,threading,multiprocessing,csv,pickle,unittest"` | 20 |
| `sh_mode0..3_ms` | the 4 shell shapes of `subprocess_pipeline` (`echo \| wc -w`, `echo \| wc -c`, `{ echo …; } \| sort`, `{ echo …; } \| sort -u \| wc -l`), fixed payloads, output checked | 25 each |
| `exec_true_ms` | `/bin/true` | 200 |
| `open_close_us` | open/close of `/usr/local/lib/python3.12/os.py` (A) and its mini-root copy (B), inside the probe process, no chroot | 20 blocks × 100 |
| `pingpong_{same,cross}_cpu_us` | pipe ping-pong, 20,000 round trips. Both processes pinned with `sched_setaffinity` to CPU 0 (same) or CPU 0 and CPU 1 (cross); a 1-byte ready barrier before timing; `sched_getaffinity` recorded | 1 each |

**Tier 2: the 20 real agent tasks.** Each task runs as a child `python3 <task file>`, as `run_task.py` does, with no
chroot, so `/proc` and `/dev/shm` behave normally. A and B alternate per task.

- A: the rootfs `python3`.
- B: `/tmp/mini/.../ld-linux-x86-64.so.2 --library-path <mini lib dirs> /tmp/mini/usr/local/bin/python3.12` with
  `PYTHONHOME=/tmp/mini/usr/local`, `PATH` pointing at the mini `usr/bin`, and `LD_LIBRARY_PATH` set. The Python
  interpreter, its standard library and its shared libraries therefore load from guest tmpfs.
- **What B does not relocate** (found by an external review after the run; see Problems & changes):
  - `subprocess_pipeline` keeps loading from the rootfs. Its `subprocess.run(..., shell=True)` always execs
    `/bin/sh` from the rootfs (`shell=True` ignores `PATH`), and the task passes its own `env` dict with only `PATH`
    and `LC_ALL`, which drops `LD_LIBRARY_PATH`. So `sh` itself, and the dynamic loader, `/etc/ld.so.cache` and libc
    of `sh`, `wc` and `sort`, all come from the virtio-fs rootfs. Only the `wc` and `sort` binaries come from the mini
    root (through the inherited `PATH`).
  - `/etc` lookups read the rootfs, for example `tarfile`'s `pwd` / `grp` lookups of `/etc/passwd` and `/etc/group`
    in `gzip_tar`.
  - So the tier-2 H-a is a **lower bound**. B avoids chroot on purpose, to keep `/proc` and `/dev/shm` working for
    the tasks; these leaks are the price.
- Every B batch checks itself. `sys.prefix` is `/tmp/mini/usr/local` on every record (`prefix_B`). In a short import
  check run by the B interpreter, the only file mapped from outside the mini root is
  `/usr/lib/x86_64-linux-gnu/gconv/gconv-modules.cache` (`outside_maps_B`). This check does not see the files that
  the tasks' child processes or `/etc` lookups read.

**Attribution: double differences inside one session.** Log 13's data is not reused for subtraction.

- H-a per probe or task: (Kata_A − Kata_B) − (runc_A − runc_B), with `runc-tmpfs` as the base.
- Non-rootfs part (tier 1): Kata_B − runc_B.
- H-b: (cross − same) of each runtime minus that of `runc-tmpfs`.
- Tier 2: the per-task geomean of Kata / `runc-tmpfs`, computed separately for A and for B from per-condition
  medians. The two numbers answer "how much is left once rootfs loading is removed". Log share =
  (ln gA − ln gB) / ln gA. Only passing runs count.
- Tier 2, added after the external review (analysis only): the same geomeans without `subprocess_pipeline` (the task
  B cannot relocate), and that task's B gap per command, (Kata_B − runc_B) / 200, set against tier 1's rootfs H-a for
  the same shell shapes. The per-task tier-2 H-a is now paired like tier 1: the median over reps of
  (Kata_A − Kata_B) − (runc_A − runc_B).
- Negative components are reported as measured. They are not clamped and not used to correct other numbers (marked †
  in `summary/ABLATION.md`).

### 2. Variants

Two new labels in `VARIANTS` (`benchmarks/run_container_bench.py`). Both reuse runtimes that
`environments/ablation-variants.sh` already registers, plus the same `--tmpfs /work`, `--tmpfs /tmp` flags as
`kata-clh-tmpfs` and `runc-tmpfs`:

| Runtime label | Baseline | Why |
| --- | --- | --- |
| `runc-tmpfs` | runc | base for every double difference |
| `kata-clh-tmpfs` | kata-clh | the Log 13 variant that is 1.57× `runc-tmpfs` |
| `kata-clh-fs-always-tmpfs` | `kata-clh-fs-always` | can `virtio_fs_cache = "always"` cache the rootfs loading away? |
| `kata-dragonball-tmpfs` | `kata-dragonball` | second VMM whose built-in virtio-fs has a cheap `open`: separates the `open()` cost from other loading cost |
| `runsc` | runsc | its `/tmp` is already a tmpfs; a second non-Kata control |

### 3. VM preparation and smoke test (`sandbox-lab`, REPS=1, 15:01:53–15:06:32 UTC)

- Pre-checks at 15:00:37: `who` empty, no containers, load 0.11.
- The repo was cloned fresh on the VM at `04faaa5`, with the as-run patch on top (see Data traceability). The old
  clone was moved aside.
- `sudo bash environments/ablation-variants.sh` registered the variants.
- The Firecracker rootfs was rebuilt with `build-rootfs.sh` for Log 15's `fc-init` change. This touches Firecracker
  only; the backup `/srv/fc/rootfs.ext4.pre-log15` was left on the VM. The `sandbench:latest` image was not rebuilt
  (image ID unchanged, `sha256:724d4497…b083f1`).
- Smoke-test evidence: `results/raw/residual-smoke-2026-12-06/log14/` (correctness only, not results). Every runtime:
  - entered the mini root by chroot and ran `python3` and the 4 shell shapes in it: 0 failures on all 5 runtimes;
  - passed tier 2 B 20/20 (and A 20/20);
  - had `/tmp` on tmpfs;
  - accepted the CPU pins: `sched_getaffinity` reads back `[0]` / `[1]` in every runtime.
- The smoke test checked only that B ran the mini interpreter (`prefix_B`, `outside_maps_B`). It did not check what
  the tasks' child processes load, so it did not catch the `subprocess_pipeline` leak described in the Method.
- Smoke findings, none of which needed a change:
  - setup reports `missing: libtk8.6.so, libtcl8.6.so`. Only `_tkinter` links them, they are absent from the image
    as well, and no task imports `tkinter`.
  - runsc accepts the pins, but same-CPU and cross-CPU ping-pong are both about 37 µs (37.3 / 39.9 µs in the smoke
    test). The Sentry does not map guest pins to host CPUs, so H-b cannot be measured on runsc.
  - In tier 2 B, `outside_maps_B` lists only `gconv-modules.cache`.
- No harness fixes after the smoke test.

### 4. Timing run (`sandbox-lab`, 2026-12-06 15:07:36–15:29:53 UTC)

```bash
RUN=residual-20261206T1507Z; OUT=results/raw/$RUN
sudo python3 benchmarks/run_container_bench.py --out $OUT --reps 10 --suites residual \
  --runtimes runc-tmpfs,kata-clh-tmpfs,kata-clh-fs-always-tmpfs,kata-dragonball-tmpfs,runsc
# locally, after copying the directory back (current analysis command, see below):
python results/analysis/ablation.py --out $OUT/summary --exclude-task subprocess_pipeline \
  --per-command subprocess_pipeline=200 $OUT
```

- `terminal.txt` ends with `RC=0`. No errors and no re-runs.
- Row counts: tier 1, 10 reps per runtime, 0 failures. Tier 2, 5 reps (`reps // 2`, as in Log 13's agent suite) ×
  20 tasks × 2 conditions. PASS is 100/100 in A and in B on all 5 runtimes.
- Every tier-1 row records `/` = `virtiofs` and `/tmp` = `tmpfs` for the three Kata variants (guest `nproc` 3),
  `overlay` / `tmpfs` for runc (`nproc` 8) and runsc (`nproc` 2).
- The `uptime` lines in `terminal.txt` show 1 logged-in session at 15:07 and 2 at 15:29. The operator reports these
  were its own SSH sessions; `who` was empty at the 15:00:37 pre-check and before the VM was stopped.
- At first, `ablation.py` (as run, `python results/analysis/ablation.py $OUT`) wrote to `results/ablation.json` and
  `results/ABLATION.md`; its output was moved to `results/raw/residual-20261206T1507Z/summary/`, and the top-level
  files were regenerated from Log 13's directory. `results/ABLATION.md` stays the Log 13 table.
  `results/ablation.json` gains only the two sysbench keys this PR adds (`pipe_pingpong_ns`, `mmap_touch_1MiB_ns`).
- After the external review, `ablation.py` gained `--out`, `--exclude-task` and `--per-command`, and `summary/` was
  regenerated with the command above. Every number in this log comes from that regenerated `summary/ablation.json`
  and `summary/ABLATION.md` or from the raw JSONL.
- Cleanup: `ablation-variants.sh --remove`, Docker runtimes back to the original 7, `/var/tmp/fcsnap` deleted (Log 15),
  `who` empty, VM stopped at 15:33 UTC.

**Anchors:**

| Check | Expected | This run |
| --- | --- | --- |
| tier 2 A geomean, kata-clh-tmpfs / `runc-tmpfs` | Log 13: 1.57× (±20 %) | 1.60× |
| tier 2 A geomean, runsc / `runc-tmpfs` | Log 13: 1.51× | 1.56× |
| tier 1 `open_close` A, kata-clh-tmpfs | sysbench ≈ 125 µs | 126.4 µs |
| tier 1 `open_close` A, kata-dragonball-tmpfs | sysbench ≈ 1 µs | 1.50 µs |
| negative control: runc A−B | ≈ 0 | −0.13 to −0.02 ms on the process probes except `py_import` (+1.18 ms, 1.3 % of 88 ms); `open_close` +0.61 µs |

### 5. Data traceability

- The VM ran `main` `04faaa5` plus one as-run patch for logs 14 and 15 (sha256
  `9e903e8319b1e18913cf186012c2a1fdbc023581f0d8aeb9fe49018fe469fb47`). It was first stored whole in all three raw
  directories of the session. It is now split by file at its `diff --git` boundaries:
  - `results/raw/residual-20261206T1507Z/code.patch`: the `benchmarks/`, `results/analysis/ablation.py` and
    `results/ablation.json` hunks (this log);
  - `results/raw/h1-snapshot-20261206T1529Z/code.patch`: the `environments/firecracker/` hunks (Log 15).
  - The two files together hold every hunk of the original, unchanged; the copy in
    `results/raw/residual-smoke-2026-12-06/` was removed.
- The code committed in this PR differs from the as-run patch only in failure handling and analysis, not in what was
  measured:
  - `residual_probe.py`: `tail` is kept whenever a task fails, also when it printed `PASS` but exited non-zero;
  - `fc_bench.py` (Log 15): `ok` requires `FC_CMD_END` and a clean exit, `console_tail` is kept on timeouts and on
    errors before the API socket exists, and temporary files are cleaned up on spawn failure;
  - `ablation.py`: full precision until output, failed tier-2 runs excluded, sums only over tasks valid on both
    sides, paired tier-2 DiD, a complete `negative` list, `--out`, `--exclude-task` and `--per-command`;
  - new `results/analysis/snapshot_summary.py` (Log 15).
- In this run every tier-2 run passed and no snapshot restore failed, so the failure-handling changes do not affect
  any recorded row.

## Results

Full tables: `results/raw/residual-20261206T1507Z/summary/ABLATION.md`. Medians over 10 reps (tier 1) or 5 reps
(tier 2).

**1. H-a is confirmed per process: on the rootfs Kata is slow, on guest tmpfs it starts as fast as runc.**

| Tier 1, ms | runc-tmpfs A / B | kata-clh-tmpfs A / B | H-a, kata-clh-tmpfs | B − B of runc |
| --- | --- | --- | --- | --- |
| `py_bare` | 9.49 / 9.62 | 25.41 / 10.57 | 14.97 | 0.95 |
| `py_start` | 11.73 / 11.81 | 30.18 / 12.48 | **17.66** | 0.68 |
| `py_import` | 88.12 / 86.77 | 196.69 / 90.35 | **103.78** | 3.59 |
| `sh` modes 0–3 | 2.25–2.50 / 2.33–2.56 | 11.89–12.64 / 3.35–3.60 | **8.52–9.16** | 1.01–1.09 |
| `exec_true` | 1.45 / 1.46 | 5.88 / 2.12 | 3.73 | 0.66 |

- Loading from the virtio-fs rootfs adds 17.7 ms to a bare `python3` start, 103.8 ms to the 12-module import, about
  9 ms to each shell pipeline and 3.7 ms to `/bin/true`.
- From guest tmpfs (B), Kata is within about 1 ms of runc on every process probe. The largest gap is `py_import`,
  +3.6 ms (4 %).
- Controls: runc's A−B is about 0 (anchor table), so the copy and the chroot add nothing by themselves. runsc's H-a
  is ≤ 0.72 ms on every process probe except `py_import` (6.1 ms, about 5 % of its 129 ms), so the method does not
  manufacture an H-a on a runtime without virtio-fs.

**2. The cost is not the `open()` call alone.** On `kata-dragonball-tmpfs`, `open_close` on the rootfs costs 1.50 µs
(1.20 µs on tmpfs; H-a −0.29 µs), against 126.4 µs on `kata-clh-tmpfs`. Yet Dragonball's rootfs H-a is still
**117.6 ms** on `py_import` (more than CLH's 103.8 ms) and 13.6 ms on `py_start`. Its shell pipelines are cheaper:
2.7–3.6 ms vs 8.5–9.2 ms on CLH. So most of the rootfs cost lies in other virtio-fs traffic (lookups, attribute checks,
data reads) rather than in `open()` itself. This run does not attribute the mechanism inside FUSE further.

**3. `virtio_fs_cache = "always"` reduces the rootfs cost but does not remove it.** `kata-clh-fs-always-tmpfs` H-a:
`py_start` 6.6 ms (vs 17.7), `py_import` 55.7 ms (vs 103.8), shell pipelines 3.0–3.3 ms (vs 8.5–9.2). Its tier-2 A
geomean is 1.35×, against 1.60× for the default cache. `cache=always` lets the guest keep cached data and attributes
without revalidating them with the host. That gives up host→guest coherence of the shared directory, which is fine
for a read-only image rootfs but is a consideration for writable shared mounts (not tested here).

**4. At the agent level, rootfs loading explains about two-thirds of Kata's remaining gap.**

| Tier 2, all 20 tasks | sum A s | sum B s | geomean A vs `runc-tmpfs` | geomean B vs `runc-tmpfs` | log share | PASS A / B |
| --- | --- | --- | --- | --- | --- | --- |
| runc-tmpfs | 12.36 | 12.24 | 1.00× | 1.00× | — | 100/100 · 100/100 |
| kata-clh-tmpfs | 16.29 | 15.12 | **1.60×** | **1.26×** | 0.52 | 100/100 · 100/100 |
| kata-clh-fs-always-tmpfs | 14.65 | 14.22 | 1.35× | 1.21× | 0.37 | 100/100 · 100/100 |
| kata-dragonball-tmpfs | 15.55 | 14.15 | 1.59× | 1.22× | 0.57 | 100/100 · 100/100 |
| runsc | 16.56 | 16.45 | 1.56× | 1.58× | −0.02 † | 100/100 · 100/100 |

| Tier 2, 19 tasks (without `subprocess_pipeline`) | geomean A | geomean B | log share |
| --- | --- | --- | --- |
| kata-clh-tmpfs | **1.48×** | **1.15×** | **0.64** |
| kata-clh-fs-always-tmpfs | 1.29× | 1.15× | 0.46 |
| kata-dragonball-tmpfs | 1.51× | 1.17× | 0.62 |
| runsc | 1.45× | 1.47× | −0.03 † |

| `subprocess_pipeline`, ms per command | tier 2 B gap: (Kata_B − runc_B) / 200 | tier 1 rootfs H-a, sh modes 0–3 |
| --- | --- | --- |
| kata-clh-tmpfs | **8.51** | 8.52–9.16 |
| kata-clh-fs-always-tmpfs | 3.72 | 3.03–3.33 |
| kata-dragonball-tmpfs | 3.00 | 2.71–3.62 |
| runsc | 8.13 | 0.10–0.59 |

- **All 20 tasks (lower bound):** in log terms, B takes away (ln 1.604 − ln 1.255) / ln 1.604 = 0.52 of kata-clh's
  gap, about half. This understates H-a, because B leaves `subprocess_pipeline` and the `/etc` lookups on the rootfs
  (Method).
- **The 19 other tasks:** 1.48× → 1.15×, a log share of **0.64**, about two-thirds (still slightly low, since
  `/etc` lookups stay on the rootfs). Dragonball gives 0.62 and fs-always 0.46 (its A gap is already smaller). runsc
  does not move (1.45× → 1.47×; 20 tasks 1.56× → 1.58×), as expected without virtio-fs.
- **`subprocess_pipeline` is rootfs loading too.** Its B ratio is 6.36× (7.13× in A), but B did not move it off the
  rootfs. Its B gap per command, 8.51 ms on kata-clh, matches tier 1's rootfs H-a for the same four shell shapes
  (8.52–9.16 ms), where `sh`, its libraries and `ld.so.cache` were all in the mini root, and is far above tier 1's
  on-tmpfs difference (1.01–1.09 ms). The other two Kata variants match as well: 3.72 ms vs 3.03–3.33 ms
  (fs-always) and 3.00 ms vs 2.71–3.62 ms (Dragonball). runsc's 8.13 ms per command is not rootfs cost: its tier-1
  H-a is 0.10–0.59 ms, and its tier-1 on-tmpfs difference to runc is 12.0–14.7 ms per pipeline, which is gVisor's
  own process cost.
- So the headline is "about two-thirds": the 19-task measurement plus the per-command match for the 20th task.
- `ABLATION.md` also lists a Σ-seconds share, now from paired per-rep differences: Σ H-a / Σ gap = 1.00 / 3.93 s =
  0.25 for kata-clh (fs-always 0.30 / 2.29 s = 0.13, Dragonball 1.07 / 3.19 s = 0.34). It is not used for the
  conclusion. Long tasks dominate the sum, and `threads_queue`'s paired H-a is strongly negative on every runtime
  (−134 ms kata-clh, −115 ms fs-always, −149 ms Dragonball, −244 ms runsc), which marks that task as noise rather
  than signal.
- **Per task (B ratio, kata-clh-tmpfs / `runc-tmpfs`):** 15 of 20 tasks sit at 0.89–1.14×. That includes
  `env_and_proc` (2.53× in A → 1.13× in B), `unit_tests` (2.11× → 1.05×) and `pickle_cache` (2.04× → 1.14×). The
  CPU-bound tasks (`json_transform`, `regex_logs`, `csv_stats`, `text_index`, `matrix_pure`) are at 1.05–1.10× in A and
  1.03–1.05× in B. Five tasks are left over:
  - `subprocess_pipeline` 6.36×: rootfs loading that B could not relocate (above).
  - `gzip_tar` **2.05×** (B medians 0.484 s vs 0.236 s). **Partly rootfs.** `cache=always` lowers its B median by
    72 ms (0.484 → 0.412 s) with no overlap across reps (kata-clh B 0.460–0.574 s, fs-always B 0.380–0.418 s). Apart
    from `subprocess_pipeline`, no other task's B median drops by more than 4.9 ms. `tarfile` looks up
    `/etc/passwd` and `/etc/group` (`pwd` / `grp`) for the archive members, and B leaves `/etc` on the rootfs. The
    remaining ≈ 176 ms (fs-always B 0.412 s − runc B 0.236 s) is not explained by this run (H-c).
  - `threads_queue` 2.32×, `socket_echo` 1.41×, `multiprocessing_primes` 1.23×: not explained by rootfs loading;
    thread and IPC wakeups are the H-b candidates (Result 5). `threads_queue` is noisy: runc alone ranges
    0.27–0.55 s across reps, and its A and B medians differ (0.461 vs 0.363 s).

**5. H-b: a cross-vCPU round trip costs about 26 µs more in Kata. Same-CPU wakeups cost nothing extra.**

| Pinned pipe ping-pong, µs per round trip | same CPU | cross CPU | (cross − same) − runc's |
| --- | --- | --- | --- |
| runc-tmpfs | 4.25 | 10.13 | — |
| kata-clh-tmpfs | 3.77 | 35.42 | **25.73** |
| kata-clh-fs-always-tmpfs | 3.76 | 35.29 | 25.68 |
| kata-dragonball-tmpfs | 3.72 | 35.58 | 25.96 |
| runsc | 36.55 | 35.64 | (pins not honored) |

- On one vCPU, Kata is no slower than runc (3.77 vs 4.25 µs). Across vCPUs, each round trip costs 35.4 µs vs 10.1 µs,
  about +25.7 µs, the same on all three Kata variants, so it does not depend on the VMM or the storage path.
- Log 13's unpinned `pipe_pingpong` (kata-clh 32.1 µs, runc 9.3 µs) is close to the pinned cross-CPU numbers. This
  suggests the guest scheduler usually places the two ends on different vCPUs.
- This fits the thread and IPC leftovers in Result 4, but tier 2 does not measure how much of those tasks' time is
  wakeups. **H-b is a supported candidate, not a proven share.**
- runsc honors `sched_setaffinity` as far as `sched_getaffinity` shows, but same ≈ cross (36.6 / 35.6 µs). The
  Sentry does not map guest pins to host CPUs, so runsc has no H-b reading.
- Not tested: host `halt_poll_ns` and guest `idle=poll`, which target this wakeup path (Future Work).

**H6 input for C (verdict table, `todo.md` P0):** supported for Kata. Kata's gap concentrates in process startup and
imports (rootfs loading via virtio-fs), in subprocess calls (the same loading, once per exec) and in thread/IPC
wakeups across vCPUs. CPU-bound tasks are at 1.05–1.10× `runc-tmpfs` in tier 2 A (1.03–1.05× in B), inside H6's
10–15 %. Scope: the 20 tasks are pure Python; H6's NumPy tasks are not among them, and Firecracker is not in this run.

## Problems & changes after seeing data

| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| Smoke test: setup lists `libtk8.6.so`, `libtcl8.6.so` as missing | only `_tkinter` links them; they are absent from the image too, and no task imports `tkinter` | none; recorded in every `residual_setup.jsonl` row | all runtimes (same image) |
| Smoke test: runsc same-CPU ≈ cross-CPU ping-pong (~37 µs) although the pins read back correctly | the Sentry schedules its own threads; guest pins do not reach host CPUs | none; runsc reported without an H-b value | runsc |
| Smoke test: tier 2 B maps one file from outside the mini root | glibc loads `gconv-modules.cache` from its built-in system path | none; listed in every record (`outside_maps_B`); it adds to the lower-bound caveat | all runtimes |
| Tier 2 Σ-seconds H-a share (paired: 1.00 / 3.93 s = 0.25) disagrees with the geomean view (0.52, or 0.64 on 19 tasks) | the sum is dominated by long tasks and by `threads_queue`, whose paired H-a is strongly negative on every runtime | the geomean is used for the conclusion; both are reported | analysis only |
| Negative components (†): `open_close` non-rootfs (−0.5 to −0.6 µs), Dragonball `open_close` H-a (−0.29 µs), runsc pinned ping-pong vs base (−6.00 µs), tier 2 `threads_queue` on every runtime, fs-always `json_transform` / `text_index`, a few runsc tasks and runsc's tier-2 aggregates | noise around zero, or no H-b reading (runsc) | reported as measured, not clamped; all listed in `ablation.json` `residual.negative` | analysis only |
| External code review of the first commit (two Gemini 4 Neon reviews, after the run): (1) tier 2 B does not relocate `subprocess_pipeline` (`shell=True` → rootfs `/bin/sh`; the task's `env` drops `LD_LIBRARY_PATH`) or `/etc` lookups, so the first version's claim that just the dynamic loader stayed on the rootfs was wrong; (2) `gzip_tar` shows a rootfs component (−72 ms with `cache=always`, no rep overlap; `tarfile` `pwd` / `grp` lookups); (3) double rounding in `ablation.py` turned 1.26× into 1.25×; (4) failed tier-2 runs were not filtered out and sums could mix task sets; (5) tier 2 DiD was unpaired while tier 1 was paired | (1)–(2): B runs without chroot, and the B self-check only covered the interpreter itself; (3)–(5): analysis bugs | Method and Result 4 rewritten (lower bound on 20 tasks, 19-task view, per-command match, `gzip_tar` partly rootfs). `ablation.py`: full precision until output, `ok`-only runs, sums only over tasks valid on both sides, paired tier-2 DiD, complete `negative` list, `--out` / `--exclude-task` / `--per-command`. `summary/` regenerated; changed numbers: kata-clh B 1.25× → 1.26×, Σ H-a 1.04 → 1.00 s (paired), Σ share 0.27 → 0.25. Harness: `tail` kept on any failure. No VM re-run needed: every change is analysis or failure handling, and every run in this data set passed | every runtime (same analysis) |

After the timing run, no harness or parameter change touched the collected data. The analysis changes in the last row
were made after the external review and were applied identically to every runtime.

## Decision / follow-ups

> **Superseded in part by [Log 16](2026-12-07-16-full-relocation-and-pinning.md):** with a chroot that also moves `/bin/sh`, the tools' ELF interpreter and `/etc` to guest tmpfs, the rootfs explains about three-quarters of the gap (19 tasks without `env_and_proc`: 1.52× → 1.10×, log share 0.77); `gzip_tar`'s unexplained part is rootfs too; pinning each task to one CPU takes the rest to 1.02× (cross-vCPU wakeups, log share 0.19).

- **Attribution of the Log 13 remainder (`todo.md` P1):**
  - Rootfs loading over virtio-fs (H-a) is confirmed per process: on guest tmpfs a Kata process starts as fast as a
    runc one.
  - At the agent level it explains **about two-thirds** of Kata's remaining gap: 1.48× → 1.15× `runc-tmpfs` on the
    19 tasks other than `subprocess_pipeline`, and `subprocess_pipeline`'s per-command B gap (8.51 ms) matches tier 1's rootfs
    cost (8.52–9.16 ms). The 20-task view, 1.60× → 1.26× (log share 0.52), is a lower bound.
  - `gzip_tar` (2.05×) is partly rootfs (`/etc` lookups; −72 ms with `cache=always`); about 176 ms is unexplained (H-c).
  - Cross-vCPU wakeups (H-b, +25.7 µs per round trip) are the candidate for the thread/IPC leftovers
    (`threads_queue`, `socket_echo`, `multiprocessing_primes`).
  - Page faults under nested virtualization are ruled out as the cause (`mmap_touch` is faster in Kata).
- **Practical recipe for Kata today:** keep work directories off virtio-fs (Log 13) and set
  `virtio_fs_cache = "always"` for the read-only image rootfs. That gives 1.35× `runc-tmpfs` on the agent tasks.
  A block-device rootfs (devmapper snapshotter) would likely remove most of the rest of H-a, but it was not tested
  (plugin not configured; Future Work).
- Not done:
  - the blkvol variant (1.63× `runc-hostvol` in Log 13) was not re-attributed; this run covers the tmpfs variants only
  - H6's NumPy tasks: they are not among the 20 agent tasks
  - a tier-2 variant that also relocates `/bin/sh` and `/etc` (optional follow-up). Tier 2 B avoids chroot to keep
    `/proc` and `/dev/shm` working, at the cost of the leaks in the Method; relocating `/bin/sh` without chroot would
    change the task or the image, so tier 1's chroot shell probes stand in for it
  - devmapper / block rootfs
  - quantifying H-b inside the thread/IPC tasks; `halt_poll_ns` / `idle=poll` (they change the whole host or burn CPU)
  - finding the cause of the unexplained ≈ 176 ms of `gzip_tar`
  - the mechanism inside virtio-fs / FUSE (no `perf kvm stat`: perf is not installed on the host)
  - `kata-qemu`; bare metal (Future Work)
