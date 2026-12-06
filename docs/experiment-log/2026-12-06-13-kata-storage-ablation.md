# Storage-path and vCPU ablation: is the Kata slowdown really virtio-fs?

| | |
| --- | --- |
| Date / time (UTC) | 2026-12-06 09:27–09:37 (config discovery, `sandbox-lab-2`) · 09:41–09:52 (smoke test, `sandbox-lab-2`) · 10:06–11:30 (timing run, `sandbox-lab`) |
| Run by | Workstream A owner with Claude Code (Claude Opus 5.5, auto mode); the VM steps were done by Claude subagents |
| Status | done |
| Host | discovery and smoke test: `sandbox-lab-2`; timing run: `sandbox-lab` (GCE `n2-standard-8`, nested virt), `results/raw/perf-ablation-20261206T1006Z/host.json` |
| Code | branch `bench/kata-storage-ablation`, commit `5c3e4cf` (recorded in `host.json`) |
| Raw data | `results/raw/ablation-discovery-2026-12-06/discovery.md` (config discovery, verbatim; VM username and local key path redacted) · smoke test: `results/raw/ablation-smoke-2026-12-06/` · timing run: `results/raw/perf-ablation-20261206T1006Z/` · tables: `results/ABLATION.md`, `results/ablation.json` |

## Goal

Headline takeaway 2 says that microVMs pay a *file-sharing tax*, not a VM tax. That claim rests on comparing Kata
(virtio-fs) with raw Firecracker (virtio-blk), but that comparison changes the VMM, the storage path and the
containerd + kata-agent stack all at once. This run keeps the Kata + Cloud Hypervisor stack fixed and changes only
the storage behind the directories the workloads write to (`/work` for the micro suites, `/tmp` for the 20 agent
programs). It also fixes two fairness issues listed in `todo.md`: Kata's guest sees 3 vCPUs, and the gVisor
overlay configuration.

Hypothesis: if virtio-fs is the cost, `kata-clh-blkvol` and `kata-clh-tmpfs` should fall to Firecracker's level on
`fileops` create (≈ 68 µs) and on `small_files` (≈ 1.3× runc), while `kata-clh-fs-always` should recover only part
of the gap.

## Procedure

### 1. Config discovery (`sandbox-lab-2`, no timing)

A subagent read the Kata 4.4 runtime-rs CLH config and tried each candidate setting. Every `daemon.json` change was
reverted afterwards (backup plus `cmp` check). Verbatim output is in `results/raw/ablation-discovery-2026-12-06/discovery.md`.

Versions: Kata shim (Rust) 4.4.0, commit `3fa2b14e`; runsc `release-20261123.2`; Docker 29.10.1; host kernel
`7.0.0-1018-gcp`; guest kernel 6.18.62.

| Candidate | Setting tried | Started? | Evidence | Outcome |
| --- | --- | --- | --- | --- |
| `ConfigPath` location | toml copy in the runtime-rs dir, and in `/etc/kata-containers/` | yes, both | `uname -r` = 6.18.62 | variants live in the runtime-rs dir |
| virtio-fs cache | `virtio_fs_cache = "always"` (default `"auto"`) | yes | host `virtiofsd` command line changes from `--cache auto` to `--cache always`; guest mount options are identical | **kept**: `kata-clh-fs-always` |
| DAX | `always` + `virtio_fs_cache_size = 1024` | yes | shim parses 1024, but guest dmesg says `virtio_fs_setup_dax: No cache capability` and the mount has no `dax`; QEMU behaves the same | **dropped**: in runtime-rs 4.4 DAX is silently ignored, so the variant would equal `fs-always` |
| vCPU parity | `default_vcpus = 0` | yes | guest `nproc` = 3 | no effect |
| | `static_sandbox_resource_mgmt = false` (with or without `default_vcpus = 0`) | yes | `nproc` = 3; guest memory jumps to 4035 MB | rejected |
| | `overhead_vcpus = 0` (default 0.2) | yes | `nproc` = 2, memory unchanged | **kept**: `kata-clh-2vcpu`. The third vCPU came from rounding 2 + 0.2 up |
| Block volume | `--mount type=bind,source=/dev/loopN,target=/work` | no (exit 125) | kata-agent: `failed to mount /dev/vdb ... EINVAL` | rejected |
| | `--device /dev/loopN` | yes | guest gets `vdb`, but nothing is mounted and mounting it needs extra capabilities | rejected |
| | Kata direct-assigned volume: `mountInfo.json` written by hand (no `kata-ctl` in the 4.4 tarball) | yes | in the guest, `/work` is `/dev/vdb ext4`; default capabilities (`CapEff a80425fb`) | **kept**: `kata-clh-blkvol` |
| gVisor overlay | `runsc help` | — | `--overlay2` **default is `root:self`**, not `root:memory`; inside runsc, `/tmp` is a tmpfs | variants `runsc-overlay-memory` and `runsc-overlay-none` (`none`: `/` is served over 9p by the gofer) |
| devmapper rootfs | `ctr plugins ls` | — | `devmapper` plugin is `skip` (not configured); no `nerdctl` | **not pursued**: the direct volume already isolates virtio-blk under the same VMM |

### 2. Variants

Defined in `benchmarks/run_container_bench.py` (`VARIANTS`) and `environments/ablation-variants.sh`. Each one
changes a single setting:

| Runtime label | Baseline | One change |
| --- | --- | --- |
| `runc-tmpfs` / `kata-clh-tmpfs` | runc / kata-clh | `--tmpfs /work`, `--tmpfs /tmp` (identical flags on both) |
| `runc-hostvol` / `kata-clh-blkvol` | runc / kata-clh | `-v /var/lib/sandbench/dv/{work,tmp}`. For Kata, `environments/kata/direct-volume.sh` turns these into virtio-blk ext4 disks; runc gets plain host directories |
| `kata-clh-fs-always` | kata-clh | `virtio_fs_cache = "always"` |
| `kata-clh-2vcpu` | kata-clh | `overhead_vcpus = 0` |
| `runsc-overlay-memory` / `runsc-overlay-none` | runsc (`root:self`) | `--overlay2=root:memory` / `--overlay2=none` |

### 3. Smoke test (`sandbox-lab-2`, REPS=1, 2026-12-06 09:41–09:52 UTC)

Correctness only. These numbers are not results. The terminal log, harness output and raw REPS=1 JSONL are in
`results/raw/ablation-smoke-2026-12-06/` (VM username and local key path redacted; see its README).

```bash
sudo bash environments/ablation-variants.sh          # each toml diff is exactly one line
sudo bash environments/kata/direct-volume.sh setup
sudo python3 benchmarks/run_container_bench.py --out results/raw/smoke-ablation --reps 1 --suites micro,agent \
  --runtimes runc,runc-tmpfs,runc-hostvol,kata-clh,kata-clh-tmpfs,kata-clh-fs-always,kata-clh-blkvol,kata-clh-2vcpu,runsc,runsc-overlay-memory,runsc-overlay-none
sudo python3 benchmarks/run_container_bench.py --out results/raw/smoke-ablation --reps 1 --suites coldstart --runtimes kata-clh,kata-clh-2vcpu
```

Guest-side checks, using the same `docker run` args the harness builds:

| Variant | nproc | /work | /tmp | / |
| --- | --- | --- | --- | --- |
| runc | 8 | overlay | overlay | overlay |
| runc-tmpfs | 8 | tmpfs | tmpfs | overlay |
| runc-hostvol | 8 | host ext4 dir | host ext4 dir | overlay |
| kata-clh / kata-clh-fs-always | 3 | virtiofs | virtiofs | virtiofs |
| kata-clh-tmpfs | 3 | tmpfs | tmpfs | virtiofs |
| kata-clh-blkvol | 3 | `/dev/vdc` ext4 | `/dev/vdb` ext4 | virtiofs |
| kata-clh-2vcpu | **2** | virtiofs | virtiofs | virtiofs |
| runsc / runsc-overlay-memory | 2 | overlay | tmpfs | overlay |
| runsc-overlay-none | 2 | 9p | tmpfs | 9p |

- `virtiofsd` runs with `--cache always` for fs-always and `--cache auto` for the baseline.
- Files written in blkvol landed on the ext4 image, not in the host directory.
- All 11 runtimes passed the agent suite 20/20, and every suite wrote data. Both invocations exited 0.

Indicative REPS=1 signal:

| Runtime | fileops create (µs) | `small_files` vs runc |
| --- | --- | --- |
| kata-clh | 371 | 11.0× |
| kata-clh-fs-always | 400 | 11.1× |
| kata-clh-blkvol | 62 | 1.7× |
| kata-clh-tmpfs | 49 | 1.0× |
| kata-clh-2vcpu | 391 | — |

Odd number to re-check at full REPS: kata-clh-tmpfs seq write was 205 MiB/s, against 5,885 on runc-tmpfs.

Harness fixes made after the smoke test (none changes what is measured; they apply to every runtime):

- A second invocation into the same `--out` directory overwrote `host.json`. It now writes `host-<suites>-<ts>.json` next to the first one.
- `docker_runtimes` in `host.json` was 67 kB because it included the `status` blob, which is now dropped.
- `ablation-variants.sh --remove` now deletes its backup, and `direct-volume.sh teardown` empties the host directories that `runc-hostvol` writes to.

### 4. Timing run (`sandbox-lab`, 2026-12-06 10:06:15–11:29:59 UTC)

Run by a Claude subagent after a team-chat notice. Pre-checks: nobody logged in (`who` empty), no containers, load
0.08. The repo was cloned fresh on the VM at `5c3e4cf`; the `sandbench` image and the Firecracker rootfs were already
present.

```bash
RUN=perf-ablation-20261206T1006Z; OUT=results/raw/$RUN
sudo bash environments/ablation-variants.sh
sudo bash environments/kata/direct-volume.sh setup
sudo python3 benchmarks/run_container_bench.py --out $OUT --reps 10 --suites micro,agent \
  --runtimes runc,runc-tmpfs,runc-hostvol,kata-clh,kata-clh-tmpfs,kata-clh-fs-always,kata-clh-blkvol,kata-clh-2vcpu,runsc,runsc-overlay-memory,runsc-overlay-none
sudo python3 environments/firecracker/fc_bench.py --out $OUT --reps 10 --suites micro,agent </dev/null
sudo python3 benchmarks/run_container_bench.py --out $OUT --reps 5 --suites coldstart,density --runtimes runc,kata-clh,kata-clh-2vcpu
python3 results/analysis/ablation.py $OUT     # run locally after copying the directory back
sudo bash environments/kata/direct-volume.sh teardown
sudo bash environments/ablation-variants.sh --remove
```

- No errors, tracebacks or re-runs.
- Row counts per runtime (12 runtimes):
  - sysbench, fileops and pip: 10 each; fio: 30.
  - agent: 100 (20 tasks × 5 reps; the harness uses `reps // 2`).
  - coldstart: 20 per probe for the three coldstart runtimes. The harness uses `reps × 4` for coldstart and
    `reps // 2` for density, as in `perf-n2s8`, so density has n = 2.
- Agent PASS: 100/100 on every runtime.
- Cleanup: Docker runtimes are back to the original 7, `losetup -a` shows no sandbench images, `who` was empty, and
  `sandbox-lab` was stopped.

**Anchors vs `perf-n2s8`** (the previous campaign, same machine type):

| Metric | Runtime | `perf-n2s8` | this run |
| --- | --- | --- | --- |
| fileops create (µs) | runc | 35.4 | 35.3 |
| | kata-clh | 356.6 | 360.2 |
| | runsc | 46.7 | 47.1 |
| | firecracker | 67.5 | 67.6 |
| agent geomean vs runc | kata-clh | 2.09× | 2.12× |
| | runsc | 1.30× | 1.33× |
| | firecracker | 1.00× | **1.12×** |

All are within the ±20 % stop threshold. Firecracker's agent geomean moved the most (+12 %). The variant comparisons
below use only same-run numbers, so this drift does not affect them. The headline "Firecracker 1.00×" (from
`perf-n2s8`, shown by the data-driven slides) stays, and A's Q&A notes that this re-run measured 1.12×.

The smoke test's odd `kata-clh-tmpfs` seq write (205 MiB/s) did not recur: 5,095 MiB/s vs 5,785 on `runc-tmpfs`.

## Results

Full tables: `results/ABLATION.md`. Medians, n = 10 per micro cell; [p25–p75] where it matters.

**1. The Kata file-metadata slowdown is virtio-fs.** With the VMM, guest kernel and kata-agent unchanged, moving
`/work` and `/tmp` off virtio-fs removes the gap entirely:

| Runtime | fileops create µs [p25–p75] | stat µs | `small_files` vs runc | pip install s |
| --- | --- | --- | --- | --- |
| runc (overlay2) | 35.3 | 4.4 | 1.00× | 4.14 |
| kata-clh (virtio-fs, cache=auto) | 360.2 [344–371] | 53.6 | 9.90× | 7.16 |
| kata-clh-fs-always | 355.1 [351–374] | 51.4 | 10.18× | 6.63 |
| kata-clh-blkvol (virtio-blk ext4) | **21.4** [21.1–21.9] | 3.2 | **0.88×** | 4.75 |
| kata-clh-tmpfs (guest tmpfs) | **15.0** [14.9–15.1] | 3.2 | **0.75×** | 4.68 |
| firecracker (virtio-blk ext4) | 67.6 | 3.5 | 1.36× | 4.86 |

- The hypothesis held: blkvol and tmpfs fell to (in fact below) Firecracker's level. The IQRs do not overlap.
- blkvol and tmpfs even beat runc's create (35.3 µs), because runc writes through overlay2. The matched runc
  variants are 27.0 µs (`runc-hostvol`) and 17.4 µs (`runc-tmpfs`).
- `virtio_fs_cache = "always"` does not help metadata: create, stat and `small_files` are unchanged. It saves about
  0.5 s of pip install and lowers the agent geomean from 2.12× to 1.85×, so it helps read-heavy work a little.
- `sysbench open_close` stays at about 125 µs on every Kata variant. That is expected: it opens `/etc/hostname`,
  which is still a virtio-fs bind mount (see the table below).

**2. Part of the agent gap remains after the storage fix, and this run does not attribute it.** The agent geomean
falls from 2.12× to 1.61× (blkvol) and 1.38× (tmpfs). Against the runc variant with the same storage, Kata is still
1.63× (blkvol vs `runc-hostvol`) and 1.57× (tmpfs vs `runc-tmpfs`). Per task (ratios of the medians in
`results/ablation.json`, `agent.<runtime>.per_task_s`, given as blkvol / `runc-hostvol` and tmpfs / `runc-tmpfs`):

- `subprocess_pipeline` stands out: 7.52× and 7.19×.
- Many tasks sit around 2×, including tasks that start no extra process: `env_and_proc` 2.51× / 2.26×,
  `threads_queue` 2.15× / 1.76×, `gzip_tar` 2.03× / 2.23×. `multiprocessing_primes`, which does start workers, is
  2.04× / 2.39×, no higher than these.
- The long, compute-bound tasks (`json_transform`, `regex_logs`, `csv_stats`, `text_index`, `matrix_pure`) are at
  1.05–1.10×.
- Each task's `wall_s` includes starting the child `python3` (`benchmarks/workloads/run_task.py`). In Kata that
  interpreter loads the standard library from the rootfs, which is still on virtio-fs. A fixed per-program cost like
  this weighs most on short tasks such as `env_and_proc` (0.027 s on `runc-hostvol`), but it does not by itself
  explain 2× on 0.25–0.41 s tasks such as `gzip_tar` and `threads_queue`.
- **virtio-blk is not free for every kind of I/O.** `file_append_fsync` got slower with blkvol: 0.44 s on `kata-clh`,
  0.74 s on `kata-clh-blkvol`. That is 2.20× `runc-hostvol`, against 1.27× for tmpfs vs `runc-tmpfs`. Each `fsync`
  goes through virtio-blk to the loop-backed ext4 image on the host.

This run does not separate the causes of the remainder. [Log 14](2026-12-06-14-kata-residual-attribution.md) does:
loading files from the virtio-fs rootfs explains about two-thirds of it (measured on the tmpfs variant), and
cross-vCPU wakeups are the candidate for the thread/IPC tasks; page faults are ruled out.

**3. The third Kata vCPU does not change single-sandbox performance, but concurrent launches are faster without
it.** `kata-clh-2vcpu` (guest `nproc` 2) vs `kata-clh`:

- fileops create: 351.9 µs, vs 360.2
- agent geomean: 2.08×, vs 2.12×
- cold start p50: 2,748 ms vs 2,738 ms (alpine `true`); 2,820 ms vs 2,830 ms (`python_print`)
- host memory per idle sandbox: 184.4 MiB on both
- launching 10 sandboxes at once (density suite): 5.76 s vs 6.43 s, about 10 % faster. n = 2 per runtime, and the
  two reps agree closely (5.771 / 5.754 s vs 6.446 / 6.421 s). This fits the host overcommit: 10 guests ask for 20
  vCPUs instead of 30 on an 8-vCPU host.

Its seq-read median (2,166 MiB/s, vs 3,005) is noise. Kata's seq read is bimodal: the baseline's IQR is
1,344–3,112 MiB/s.

**4. gVisor's overlay mode changes fio, not the agent workload.**

| Runtime | seq write MiB/s | fileops create µs | agent geomean |
| --- | --- | --- | --- |
| runsc (`root:self`, default) | 3,618 | 47.1 | 1.33× |
| runsc-overlay-memory | 6,024 | 45.8 | 1.32× |
| runsc-overlay-none (gofer rootfs) | 273 | 85.9 | 1.32× |
| runc | 277 | 35.3 | 1.00× |

- The headline gVisor seq write (3,346 MiB/s in `perf-n2s8`) comes from the default `root:self` overlay. Its upper
  layer is backed by a host file, not by the disk path that runc's fio measures. With `--overlay2=none`, gVisor's
  seq write equals runc's.
- The agent geomean does not move, because the agent programs write `/tmp`, which is a tmpfs in runsc in every
  overlay mode.

**5. The gVisor agent headline is flattered by `/tmp` on tmpfs.** `runc-tmpfs` gives runc the same `/tmp` and runs
at 0.88× (`small_files` 0.63×). Against that fair baseline, gVisor is 1.51× (per-task geomean of runsc / runc-tmpfs),
not 1.33×. Its largest per-task gaps are `subprocess_pipeline` (6.3×), `socket_echo` (2.3×) and `small_files`
(2.2×).

## Problems & changes after seeing data

| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| The plan's DAX variant does not enable DAX | runtime-rs 4.4 does not pass a cache window to CLH or QEMU | DAX variant dropped; negative result recorded above | Kata only (DAX is a Kata feature) |
| The plan said to set `default_vcpus`; it has no effect | the extra vCPU comes from `overhead_vcpus = 0.2` being rounded up | used `overhead_vcpus = 0` instead | Kata only |
| `docs/methodology.md` and `todo.md` say gVisor's root overlay is memory-backed | the runsc default is `root:self` (a file next to the rootfs on the host) | memory-backed overlay tested as its own variant; methodology wording to be corrected | gVisor |
| Inside runsc, `/tmp` is a tmpfs, while in runc `/tmp` lives on the overlay2 disk | runsc default mount | the 20 agent programs write to `/tmp`, so the headline gVisor agent number had this advantage. `runc-tmpfs` is the fair runc counterpart | runc + gVisor, via the tmpfs variant |
| `sysbench` `open_close` and `stat` use `/etc/hostname` | Docker bind-mounts that file from the host, so it stays shared even when `/work` and `/tmp` move | read `open_close` as a virtio-fs metadata probe; tmpfs and blkvol are not expected to change it | all runtimes |
| Firecracker agent geomean is 1.12×, against 1.00× in `perf-n2s8` | session-to-session drift; still inside the ±20 % threshold | none: variants are compared within this run only. Recommend quoting Firecracker as 1.0–1.1× | Firecracker |
| `kata-clh-2vcpu` seq read median 28 % below baseline | Kata's virtio-fs seq read is bimodal (baseline IQR 1,344–3,112) | not reported as an effect | Kata |
| Two external AI code reviews (Gemini 4 Neon) of the first two commits found: `launch_all_s` and the `python_print` probe were collected but not summarized; Result 2 claimed "not file I/O" and missed the blkvol `file_append_fsync` regression; Result 3 claimed the third vCPU "changes nothing measurable"; "Kata adds its default 1 vCPU" was still in methodology / `analyze.py` / `RESULTS.md`; the presentation script quoted Firecracker two different ways; `discovery.md` still had a local key path; pip `4.69` vs `4.68` | conclusions written before every collected metric was summarized; review of the raw data confirmed each point | `ablation.py` now reports both metrics; Results 2 and 3 and the Decision rewritten from `ablation.json`; vCPU wording fixed; script quotes 1.00× with the 1.12× re-run in Q&A; path redacted; `suite_density` refuses BLKVOL variants. No data re-collected | analysis and docs only; the new metrics are reported for every runtime that has them |

## Decision / follow-ups

- **Keep headline takeaway 2, now as a measured claim.** Under one VMM, virtio-blk or guest tmpfs brings Kata's
  file-metadata cost from ~10× runc down to runc's level. Tuning virtio-fs (`cache = always`) does not, and DAX is
  not available in Kata 4.4 runtime-rs.
- **Add a nuance.** Fixing storage removes about half of Kata's agent slowdown (2.12× → 1.38–1.61×). The rest is not
  attributed here (see Log 14): `subprocess_pipeline` stands out at about 7×, and many short tasks sit around 2× (Result 2).
- **Caveat on virtio-blk.** It fixes metadata-heavy work, not every kind of I/O: `file_append_fsync` is slower on
  blkvol (0.74 s, 2.20× `runc-hostvol`) than on the virtio-fs baseline (0.44 s).
- **The vCPU fairness concern is closed for single-sandbox numbers.** The third vCPU changes none of them. Launching 10
  sandboxes at once is about 10 % faster without it (6.43 → 5.76 s, n = 2), consistent with host vCPU overcommit.
- **The gVisor numbers need two corrections:**
  - The fio result is overlay-configuration dependent. The default is `root:self`, not memory, and `--overlay2=none`
    gives disk speed.
  - The fair agent comparison is 1.51× vs `runc-tmpfs`, not 1.33× vs runc.
- Integration (C): see the PR description for the slide and voiceover lines that change. `docs/presentation-script.md`
  (A's segment and Q&A) and `docs/methodology.md` are updated in the same PR.
- Not done:
  - devmapper rootfs, and with it Kata + Firecracker (plugin not configured; the direct volume answers the storage
    question only for `/work` and `/tmp`, while `/` stays on virtio-fs). Future Work
  - DAX (unsupported)
  - `virtio_fs_cache = "never"`: only `always` was measured against the `auto` baseline
  - vCPU parity was checked on `kata-clh` only; `kata-qemu` and `kata-dragonball` were not re-run, nor were the
    `exec` and `network` suites
  - attributing the residual agent gap: done in [Log 14](2026-12-06-14-kata-residual-attribution.md)
  - the discovery step has no `host.json`; its versions are written at the top of `discovery.md` and in §1 above
  - bare metal (Future Work)
