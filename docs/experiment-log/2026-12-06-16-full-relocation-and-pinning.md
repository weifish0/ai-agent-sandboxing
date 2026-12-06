# Residual Kata gap, part 2: full rootfs relocation and single-CPU pinning

| | |
| --- | --- |
| Date / time (UTC) | 2026-12-06 19:22 (pre-checks) · 19:23:50–19:25:45 (smoke test) · 19:26:21–19:43:56 (timing run), all on `sandbox-lab` (2026-12-07 03:22–03:44 local) |
| Run by | Workstream A owner with Claude Code (Claude Opus 5.5, auto mode), resumed by a scheduled one-shot task. The code was written by a Claude subagent and reviewed in the main session |
| Status | done |
| Host | `sandbox-lab` (GCE `n2-standard-8`, nested virt, kernel `7.0.0-1018-gcp`, Kata 4.4.0, cloud-hypervisor v54.1), `results/raw/relocate-20261206T1926Z/host.json` |
| Code | branch `bench/kata-residual-attribution` at `d397704` + the as-run patch `results/raw/relocate-20261206T1926Z/code.patch` (sha256 `66a2c2513e457dab8c81a35feb9cf6aa3db482772d6d6caa682eafc1e246df55`; `host.json` records `d397704`). The committed code differs from the patch only after the run, in input validation (`--root` is normalised with `os.path.normpath`) and in the analysis (`relocate.py`, see Problems & changes) |
| Raw data | timing run: `results/raw/relocate-20261206T1926Z/` (`relocate_agent.jsonl`, `relocate_check.jsonl`, `relocate_setup.jsonl`, `terminal.txt`) · tables: `results/raw/relocate-20261206T1926Z/summary/RELOCATE.md` and `summary/relocate.json` · smoke test: `results/raw/relocate-smoke-2026-12-06/` |

## Goal

Close the two open ends of [Log 14](2026-12-06-14-kata-residual-attribution.md):

1. **Full relocation.** Log 14's tier 2 B moved the Python interpreter, its libraries and the shell tools to guest
   tmpfs without a chroot. Three things still came from the virtio-fs rootfs: `/bin/sh` (`shell=True` ignores `PATH`),
   the ELF interpreter the kernel loads for every exec'd tool, and `/etc` lookups (`tarfile`'s `pwd` / `grp`). So
   "about two-thirds" was a lower bound. How much of Kata's agent gap does the rootfs explain once **every** file a
   task touches comes from tmpfs?
2. **Cross-vCPU wakeups (H-b).** Log 14 measured +25.7 µs per cross-vCPU pipe round trip in Kata (none on the same
   vCPU) but did not measure how much of the agent gap it explains. If H-b is real, pinning a whole task to one CPU
   should remove Kata's extra cost on the thread and IPC tasks.

Expected: the rootfs share rises above two-thirds; pinning shrinks the gap on the thread/IPC group and not on the rest.

## Procedure

### 1. Method

One warm container per runtime (`runc-tmpfs`, `kata-clh-tmpfs`, the same variants as Log 14). The probe
(`benchmarks/workloads/residual_probe.py`, piped into `docker exec -i <cid> python3 -`) builds its **own mini root
`/tmp/mini2`** on the guest tmpfs: everything in Log 14's `/tmp/mini` (python3.12 + stdlib, `sh`, `dash`, `wc`,
`sort`, `true`, `echo`, every shared library, `ld.so.cache`, the C.utf8 locale) plus the `python3` link, a copy of the
whole `/etc`, `/tmp` and `/dev/shm` (mode 1777), and the character devices `null`, `zero`, `random`, `urandom` made
with `mknod`. Log 14's `/tmp/mini` and its suite are unchanged (`--root` defaults to `/tmp/mini`; only `/tmp/mini2`
gets the extras). The mini root is identical on both runtimes: 48,665,675 bytes, 1,141 files, 352 links.

New mode `--mode tier2x` runs the 20 agent tasks under four conditions. All four start through a `preexec_fn`, so the
launch path (fork + exec) is identical and only the root and the CPU mask differ:

| Condition | `preexec_fn` | Command | Files come from |
| --- | --- | --- | --- |
| A | `chroot("/")`, `chdir("/tmp")` | `/usr/local/bin/python3 /tmp/<task>.py` | rootfs (virtio-fs in Kata) |
| B1 | `chdir("/tmp")` | Log 14's tier 2 B (mini loader `--library-path`, `PYTHONHOME`, `LD_LIBRARY_PATH`, `LOCPATH`), files from `/tmp/mini2` | mostly tmpfs, with Log 14's three leaks |
| B2 | `chroot("/tmp/mini2")`, `chdir("/tmp")` | same argv as A | all tmpfs |
| B2p | as B2, then `sched_setaffinity(0, {0})` | same argv as A | all tmpfs, one CPU |

- The task file is written to `/tmp/<task>.py` and `/tmp/mini2/tmp/<task>.py` (same tmpfs).
- The condition order rotates by `(task index + rep) % 4`, so each condition comes first equally often.
- The chroot has **no `/proc` and no `/sys`**. Mounting them would need `CAP_SYS_ADMIN` (and, for runc, an AppArmor
  change), which would change the container configuration. Consequences, all decided before the run:
  - `env_and_proc` reads `/proc` and is **excluded** from every geomean (it fails in B2/B2p as expected).
  - Without `/sys`, glibc takes `os.cpu_count()` from the affinity mask: B2p reports 1 CPU. No included task sizes
    anything by `cpu_count` (`multiprocessing_primes` uses a fixed `workers=4`), and `checks` records the values.
- **Groups fixed before the run:** `ipc` = `threads_queue`, `multiprocessing_primes`, `socket_echo`, `http_localhost`,
  `asyncio_tasks`; `other` = the remaining 14 tasks.
- Per container, `checks` records for A, B2 and B2p: `sys.prefix`, `os.cpu_count()`, the affinity mask, whether
  `/proc`, `/etc/passwd`, `/bin/sh` exist, whether `/dev/null` is a character device, and a `sh -c "echo a b | wc -w"`
  run inside B2.

**Analysis** (`results/analysis/relocate.py`, imports the helpers of `ablation.py`; `ablation.py` and Log 13/14
outputs are unchanged): per (runtime, condition, task) median over reps of passing runs; per-condition geomean of
Kata / `runc-tmpfs` over the 19 tasks and per group; log shares `rootfs = (ln gA − ln gB2) / ln gA`,
`pin = (ln gB2 − ln gB2p) / ln gA`, each share computed on the tasks that have a ratio in every condition it uses;
DiD per task as in `ablation.py` (Log 14): `median_rep(Kata_A − Kata_B2) − median_rep(runc_A − runc_B2)` and
`median_rep(Kata_B2 − Kata_B2p) − median_rep(runc_B2 − runc_B2p)`. Each difference is paired within one container
(same rep); the two runtimes ran in different containers one after the other, so rep k of runc and rep k of Kata are
not paired. A sensitivity view repeats the geomeans and shares without `subprocess_pipeline`
(`--sensitivity-exclude`). Negative values are reported as measured.

### 2. VM preparation and smoke test (REPS=1)

- `sandbox-lab` started at 19:21 UTC; `who` empty, no containers. The old clone was moved to
  `~/ai-agent-sandboxing.bak-20261206T1923Z`, the branch was cloned fresh at `d397704`, and the as-run patch applied
  (`sha256sum` matched the local file).
- No variant registration was needed: both labels map to the base runtimes `runc` and `kata-clh` plus the tmpfs flags
  in `run_container_bench.py`. `sandbench:latest` unchanged (image `724d44977cd6`).
- Smoke: `sudo python3 benchmarks/run_container_bench.py --out ~/smoke-log16 --reps 1 --suites relocate --runtimes runc-tmpfs,kata-clh-tmpfs`
  (1 min 55 s, `RC=0`). Evidence in `results/raw/relocate-smoke-2026-12-06/`. Every pre-set criterion held:
  - A and B1: 20/20 PASS on both runtimes; B2 and B2p: 19/20, the one failure being `env_and_proc`
    (`No such file or directory: '/proc/cpuinfo'`), as expected.
  - `subprocess_pipeline` and `gzip_tar` PASS under B2.
  - `mknod`: `ok` for all four devices on both runtimes; `etc_skipped` empty.
  - B2p affinity `[0]` on both runtimes; `B2_sh` prints `2`.
  - `missing: libtk8.6.so, libtcl8.6.so` again (only `_tkinter` links them; no task imports it).
- No harness change after the smoke test.

### 3. Timing run (2026-12-06 19:26:21–19:43:56 UTC)

```bash
RUN=relocate-20261206T1926Z
sudo python3 benchmarks/run_container_bench.py --out results/raw/$RUN --reps 10 --suites relocate \
  --runtimes runc-tmpfs,kata-clh-tmpfs
# locally, after copying the directory back:
python results/analysis/relocate.py --out results/raw/$RUN/summary --exclude-task env_and_proc \
  --group ipc=threads_queue,multiprocessing_primes,socket_echo,http_localhost,asyncio_tasks \n  --sensitivity-exclude subprocess_pipeline results/raw/$RUN
```

- 17 min 35 s, `terminal.txt` ends with `RC=0`. 1,600 task rows = 2 runtimes × 10 reps × 20 tasks × 4 conditions,
  20 `relocate_check` rows.
- PASS: A 200/200 and B1 200/200 on both runtimes; B2 and B2p 190/200, all 10 failures per cell are `env_and_proc`.
- The run was started detached on the VM; the local session polled the row count over SSH once a minute (an `sshd`
  login per minute during the run, equal for both runtimes).
- Cleanup: data copied back, `who` empty, VM stopped at 19:46 UTC. The VM leftovers of Logs 13–16 (old clones, smoke
  directories, home-directory scripts, `/srv/fc/rootfs.ext4.pre-log15`) were archived with sha256 checks to a local,
  untracked backup and then deleted from the VM.

**Anchors:**

| Check | Expected | This run |
| --- | --- | --- |
| A geomean, kata-clh-tmpfs / `runc-tmpfs`, 20 tasks | Log 14: 1.60× (±20 %) | 1.54× |
| same, 19 tasks without `env_and_proc` | Log 14 data: 1.57× | 1.52× |
| B1 geomean, 20 tasks (Log 14's B method) | Log 14: 1.26× | 1.25× |
| `runc-tmpfs` Σ median (A − B2), 19 tasks | ≈ 0 | 63 ms of ~12 s (0.5 %); 34 ms of it is `threads_queue` |

## Results

All numbers from `summary/relocate.json` / `summary/RELOCATE.md` (19 tasks, `env_and_proc` excluded).

### 1. Geomean, kata-clh-tmpfs / `runc-tmpfs`

| Group | n | A (rootfs) | B1 (Log 14 B) | B2 (all tmpfs) | B2p (all tmpfs, 1 CPU) | rootfs share | pin share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| all | 19 | 1.52× | 1.25× | **1.10×** | **1.02×** | **0.77** | **0.19** |
| ipc | 5 | 1.75× | 1.31× | 1.30× | 1.01× | 0.53 | 0.46 |
| other | 14 | 1.44× | 1.23× | 1.04× | 1.02× | 0.90 | 0.04 |

- **The rootfs explains about three-quarters of the gap (log share 0.77), not two-thirds.** With every file from guest
  tmpfs, Kata is 1.10× `runc-tmpfs`. Log 14's B method gives 0.46 on this same task set; the difference is exactly the
  leaked files.
- **Pinning removes almost all of the rest (pin share 0.19), and only where H-b predicts it:** 0.46 in the `ipc` group,
  0.04 in `other`. With both removed Kata is 1.02×.
- Sum of task medians (s, 19 tasks): runc 12.06 / 12.00 / 11.95 / 12.06 for A / B1 / B2 / B2p; Kata 15.64 / 14.68 /
  12.98 / 12.52. Σ DiD: rootfs 2,510 ms, pinning 605 ms (555 ms of it in `ipc`).

### 2. The tasks Log 14 could not explain

| Task | A | B1 | B2 | B2p | DiD rootfs ms | DiD pin ms |
| --- | --- | --- | --- | --- | --- | --- |
| `subprocess_pipeline` | 6.94× | 6.54× | **1.48×** | 1.18× | 1,596 | 36 |
| `gzip_tar` | 2.17× | 2.00× | **0.98×** | 0.97× | 273 | 1 |
| `threads_queue` | 2.05× | 1.96× | 2.21× | **1.00×** | −7 † | 469 |
| `socket_echo` | 2.03× | 1.44× | 1.35× | **0.99×** | 27 | 16 |
| `http_localhost` | 1.20× | 1.10× | 1.09× | **1.00×** | 78 | 66 |

- `subprocess_pipeline`: B1 barely helps (6.54×) because `/bin/sh` and the tools' ELF interpreter stay on the rootfs;
  in the chroot it drops to 1.48×. This confirms Log 14's per-command argument directly.
- `gzip_tar`: the ~176 ms that Log 14 left unexplained is rootfs too. In the chroot (`/etc/passwd`, `/etc/group` on
  tmpfs) Kata is at parity.
- `threads_queue`: no rootfs effect (it starts no processes), and pinning takes it from 2.21× to 1.00×. Pinned, both
  runtimes take 0.128 s (unpinned B2: runc 0.385 s, Kata 0.852 s): its worker threads hand off the GIL across CPUs,
  which is the cross-vCPU wakeup Log 14 measured.
- `socket_echo` and `multiprocessing_primes` get slower in absolute terms when pinned, on both runtimes
  (`socket_echo` runc 0.039 → 0.138 s), but the Kata/runc ratio goes to 1. Pinning is a diagnostic, not a fix.
- `subprocess_pipeline` slows down most when pinned: runc 284 → 535 ms (1.88×), Kata 419 → 633 ms (1.51×). Kata's
  absolute extra time only falls from 135 to 98 ms, so most of its 1.48× → 1.18× comes from the larger runc
  denominator, not from a removed Kata cost. It also supplies almost all of the `other` group's pin share of 0.04
  (the other 13 `other` tasks: 1.01× in both B2 and B2p).
- **Sensitivity without `subprocess_pipeline`** (18 tasks): A 1.40×, B2 1.08×, B2p 1.01×; rootfs share 0.76, pin
  share 0.21. The three-quarters / one-fifth split does not depend on that task.
- Every per-task row is in `summary/RELOCATE.md`. The `other` tasks sit at 0.88–1.05× in B2 (`small_files` 0.88×,
  `git_like_objects` 0.97×), except `subprocess_pipeline`.

### 3. What this means

Kata's remaining agent-workload gap after the storage fix (1.5× `runc-tmpfs` here) decomposes into:

- about three-quarters: loading interpreters, libraries, tools and `/etc` files from the virtio-fs rootfs, on every
  process start;
- about one-fifth: cross-vCPU wakeups (thread hand-offs, IPC), concentrated in the five `ipc` tasks (pin share 0.46
  there; 0.19 over all 19 tasks, 0.21 over the 18 without `subprocess_pipeline`);
- a remainder of about 2 % (1.02×), plus `subprocess_pipeline`'s 1.18× pinned, which still pays a per-exec cost.

So the VM itself (nested EPT, VM exits on ordinary compute) is not what makes these tasks slow; page faults were
already ruled out in Log 14. A block-device rootfs (devmapper) should remove the first part; the second is a property
of how a nested guest's vCPUs wake each other and would need a bare-metal run to size.

## Problems & changes after seeing data

| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| Before the run, in review: a shared setup would have put `/etc` and device nodes into Log 14's `/tmp/mini` as well, changing future tier 1 runs | setup was shared between suites | tier2x builds its own `/tmp/mini2` (`--root`); `/tmp/mini` is unchanged | probe (before any VM run) |
| Before the run, in review: A ran `python3` and B2 `python3.12` | different `argv[0]` / `sys.executable` | the `python3` link is copied into `/tmp/mini2`; A, B2, B2p all run `/usr/local/bin/python3` | probe (before any VM run) |
| `env_and_proc` fails in B2/B2p | no `/proc` in the chroot (pre-registered) | excluded from geomeans, as planned | analysis |
| External code review after the commit (two Gemini 4 Neon reviews): (1) the DiD paired runc rep k with Kata rep k although the runtimes ran in different containers; (2) the log did not say that pinning slows `subprocess_pipeline` on both runtimes, inflating its ratio drop; (3) shares could mix task sets when a task fails in one condition; (4) appended runs in one output directory overwrote each other; (5) only rep 0 of `relocate_check` was inspected and setup errors did not reach `RELOCATE.md`; (6) `--root /tmp/mini/` bypassed the guard; (7) the file names used the local date | (1), (3)–(5): analysis bugs; (2): missing disclosure; (6): no path normalisation; (7): naming | `relocate.py`: within-container DiD (as `ablation.py`), shares on task intersections, list-based run storage, all-rep check comparison, setup errors in the report, `--sensitivity-exclude`. Probe: `os.path.normpath` on `--root`. Log: `subprocess_pipeline` disclosure and the 18-task sensitivity added; files renamed to the UTC date (2026-12-06). Changed numbers: Σ DiD rootfs 2,488 → 2,510 ms, pin 645 → 605 ms (`ipc` 620 → 555); `threads_queue` −30 / 535 → −7 / 469 ms; `subprocess_pipeline` rootfs 1,607 → 1,596 ms. Geomeans and shares unchanged. All 10 reps' checks are identical. No VM re-run | analysis and docs (every runtime) |

No change after seeing timing data.

## Decision / follow-ups

- Log 14's "about two-thirds" is superseded by **about three-quarters** (0.77) for the rootfs, plus **about
  one-fifth** (0.19) for cross-vCPU wakeups. The presentation script (Slide 9 narration and A's Q&A) is updated.
- Not done:
  - runsc: Log 14 already showed no rootfs effect there, and its Sentry ignores guest pins, so B2p would mean nothing.
  - blkvol variants: tmpfs only, as in Log 14.
  - `env_and_proc` under B2 (would need `/proc` in the chroot, i.e. `CAP_SYS_ADMIN`).
  - The size of H-b without nesting (bare metal) and with other guest settings (e.g. `halt_poll`, idle polling).
- Future Work: devmapper block rootfs for Kata; bare-metal re-run.
