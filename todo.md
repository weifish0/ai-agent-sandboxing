# TODO: Known Weaknesses & Next Steps

A self-review of the current study. Each item states the weakness, why it matters, and a concrete fix.
Items are grouped by when they can realistically be done.

Owners follow [AGENTS.md §8](AGENTS.md): A 柯俊安 (performance & microVMs), B 沈言 (security), C 鄭名緯 (AI, statistics & integration).

Legend: 🟢 no new VM time (analysis/slides only) · 🟡 needs a few VM-hours · 🔴 larger follow-up / future work

## P0: Before the presentation

- [ ] 🟢 `C 名緯` **Add confidence intervals.** We report medians only, with few repetitions (agent workload 2×,
  micro/I/O 5×). Add bootstrap 95% CIs (or IQR) to `results/analysis/analyze.py`, `RESULTS.md`, and the
  key slide charts. No re-run needed.
- [ ] 🟢 `C 名緯` **Present refuted hypotheses explicitly.** The literature review's hypotheses H1–H7 are only partially
  checked on the slides. At least two were refuted by our data:
  - H4 predicted gVisor would have the worst network; Kata was worst (2–6 Gbit/s, HTTP p99 ≈ 13–14 ms).
  - H5 predicted Firecracker would add < 5 MiB per VM; we measured 78 MiB per idle sandbox (guest memory touched at boot).

  Add a full H1–H7 verdict table to `results/RESULTS.md` and the deck.
  - A-side inputs: H1 → log 15, H6 → logs 14 and 16.
- [ ] 🟢 `C 名緯` **Label Firecracker's measurement differences on the slides.** Its cold start is VMM spawn → exit
  (no containerd/image setup, unlike `docker run`), it runs without the jailer, and it is absent from the escape lab.
  The headline table puts it side by side with the others without saying this.

## P1: Experiments that strengthen the main claims

- [x] 🟡 `A 俊安` **Isolate the "file-sharing tax" variable.** Kata (virtio-fs) vs Firecracker (virtio-blk) changes the VMM,
  the storage path, and the containerd + kata-agent stack all at once, so "virtio-fs is the cost" is currently an
  inference. Fix: change one variable at a time.
  - **Answered for the work directories only (log 13):** under one Kata + CLH stack, moving `/work` and `/tmp` to a
    direct-assigned virtio-blk volume gives create 360 → 21 µs and `small_files` 9.9× → 0.88×. `/` stays on virtio-fs.
  - Block-device rootfs (devmapper snapshotter) and with it Kata + Firecracker: **not done → Future Work** (devmapper
    plugin not configured).
  - virtio-fs DAX: **not supported** by Kata 4.4 runtime-rs (guest reports `No cache capability`).
  - virtio-fs cache: only `always` was measured (no help for metadata); `never` was not tested.
  - Re-measure `fileops` and the agent workload: done (log 13).
- [x] 🟡 `A 俊安` **Attribute the residual Kata agent gap.** After the storage fix, Kata is still 1.63× `runc-hostvol`
  (blkvol) and 1.57× `runc-tmpfs` (tmpfs); `subprocess_pipeline` is about 7×, and many short tasks sit around 2×.
  Separate the rootfs virtio-fs share (interpreter and library loads) from nested-virtualization cost (EPT, VM exits),
  e.g. with a block-device rootfs or a bare-metal re-run. Also note that blkvol made `file_append_fsync` slower
  (0.44 → 0.74 s).
  - **Answered (log 14), tmpfs variants only (blkvol not re-attributed):** loading from the virtio-fs rootfs explains
    about two-thirds. With python3, its libraries and the shell tools copied to guest tmpfs, a Kata process starts as
    fast as a runc one, and the agent geomean drops from 1.48× to 1.15× `runc-tmpfs` on the 19 tasks other than
    `subprocess_pipeline` (20 tasks: 1.60× → 1.26×, a lower bound). `subprocess_pipeline` could not be relocated
    (`shell=True` runs the rootfs `/bin/sh`), but its per-command gap (8.51 ms) matches tier 1's rootfs cost
    (8.52–9.16 ms). `gzip_tar` (2.05×) is partly rootfs (`/etc` lookups); about 176 ms is unexplained. Page faults
    are ruled out (`mmap_touch` is faster in Kata).
  - **Refined (log 16), tmpfs only:** a chroot into a guest-tmpfs copy of every file the tasks touch (also `/bin/sh`,
    the tools' ELF interpreter and `/etc`) puts the rootfs share at about three-quarters (19 tasks without
    `env_and_proc`: 1.52× → 1.10×, log share 0.77). `subprocess_pipeline` 6.94× → 1.48×; `gzip_tar`'s unexplained
    part is rootfs too (2.17× → 0.98×). Pinning each task to one CPU takes the rest to 1.02× (log share 0.19, 0.46 in
    the thread/IPC group; `threads_queue` 2.21× → 1.00×), so cross-vCPU wakeups explain the thread/IPC leftovers. Without `subprocess_pipeline` (pinning slows it on both
    runtimes) the split is 0.76 / 0.21.
  - Left for Future Work: re-attribution on blkvol; a block rootfs (devmapper) to remove the rootfs cost; sizing the
    cross-vCPU wakeup cost without nesting (bare metal); the blkvol `file_append_fsync` slowdown is unchanged.
- [ ] 🟡 `B 沈言` **Test a real kernel CVE, not just misconfigurations.** The core claim ("a separate kernel protects you")
  is never tested directly. In a disposable lab VM, boot a known-vulnerable kernel (e.g. Dirty Pipe,
  CVE-2022-0847, 5.8 ≤ kernel < 5.16.11) and run the public PoC that overwrites a read-only host file:
  - Expected under runc: the overwrite succeeds.
  - Expected under gVisor and Kata: the overwrite does not reach the host.

  This test must stay defensive and confined to the lab (AGENTS.md §5).
- [ ] 🟡 `B 沈言` **Add a hardened-container baseline.** Default runc is a weak strawman. Add runc with:
  - rootless mode or user namespaces (`userns-remap`)
  - `--cap-drop ALL` and `no-new-privileges`
  - a tighter seccomp profile

  Then answer the obvious reviewer question: is hardened runc enough?
- [ ] 🟡 `B 沈言` **Better attack-surface metric.** "Distinct host syscalls observed" has three problems:
  - It is workload-dependent and ignores arguments. Firecracker's 40 include `ioctl(KVM_RUN)`, and the large
    KVM/virtio device-emulation surface is invisible to this metric.
  - It shows what the workload happened to use, not what is reachable.
  - Fixes:
    - Report the static seccomp allowlist size per runtime: Docker default profile, gVisor Sentry filters,
      Firecracker VMM filters.
    - Add kernel-coverage counts (kcov or ftrace `function_graph`) of host kernel functions reached.

## P2: Validity & fairness

- [ ] 🔴 `A 俊安` **Bare-metal re-run.** Every microVM number is inflated by nested virtualization. The claim "our results
  are conservative for microVMs" is reasoned, not measured. Re-run cold start, fileops, and density on a GCE
  bare-metal instance (C3 metal; check pricing first).
  - **Deferred to Future Work:** requires renting and provisioning a new bare-metal instance; out of scope before the talk.
- [ ] 🟡 `A 俊安 (gVisor overlay, Kata vCPU) · B 沈言 (docker.sock)` **Configuration sensitivity.**
  - [x] gVisor overlay (A, log 13): the default is `root:self`, not memory-backed. `--overlay2=none` gives runc-level
    seq write; the agent workload does not change. The fair agent baseline is `runc-tmpfs` (gVisor 1.51×).
  - The gVisor `docker.sock` result depends on the default `--host-uds=none`. Document it as config-dependent
    and test the opposite setting.
  - [x] Kata vCPU (A, log 13, `kata-clh` only): `overhead_vcpus = 0` gives 2 vCPUs; no single-sandbox change, but 10
    concurrent launches are about 10 % faster (6.43 → 5.76 s, n = 2), consistent with host vCPU overcommit.
- [ ] 🟡 `A 俊安 (re-runs) · C 名緯 (analysis)` **Statistics & noise.** Use more repetitions, a second machine type or region, and report p95 alongside p50
  for the micro and agent suites.
  - [x] `A 俊安` (targeted re-runs on `sandbox-lab`, log 17): `--reps 20 --suites network,agent,density` across all
    7 runtimes → `results/raw/perf-reps20-20261206T2050Z/` (`agent` n = 10, `density` n = 10, `net` n = 20; 1,400/1,400
    PASS; `perf-n2s8/` untouched). Summary: `summary/SUMMARY.md` (`results/analysis/reps_summary.py`). Changed claims for
    C to sync: Firecracker agent 1.00× → 1.11× vs a warm, reused runc container, but 1.04× cold vs cold (harness
    asymmetry, log 17 §1); Kata `http_p99` 13–14 ms holds only in a container's early reps (about the first 40–50 s,
    then ≈ 1 ms), while Firecracker's p99 is bimodal (11/20 reps at 12–16 ms); see log 17 "For C".
  - [ ] `C 名緯` (analysis): report p95 alongside p50 (and P0 bootstrap 95% CIs / IQR) in `analyze.py`, `RESULTS.md`,
    and the slides.
  - **Deferred to Future Work:** second machine type or region (still nested virtualization; provisioning a new VM adds
    high setup cost with little new insight).
- [ ] 🟢 `C 名緯` **Wording: "blocked at launch" ≠ "contained".** Kata refusing to start under `--privileged` is a usability
  failure, not a demonstrated defense. Keep the two clearly separated in the slides and narration.

## P3: Scope extensions (future work slide)

- [ ] 🔴 `C 名緯` **LLM escape evaluation on stronger runtimes.** Gemini refused the red-team role, so the original RQ
  (can an LLM agent escape gVisor/microVMs?) is still unanswered. Option: run the Inspect AI / SandboxEscapeBench
  harness with self-hosted open-weight models in our authorized lab, porting the challenges to gVisor and Kata.
  This would be the most novel extension, since the paper only measured containers.
- [ ] 🟡 `C 名緯` **Harder sandbox-identification task.** 35/35 correct is a ceiling effect: `uname -r` alone prints
  `4.19.0-gvisor`. Hide obvious signals (uname, dmesg, `/proc/cpuinfo` hypervisor flag) and measure the number
  of steps and the evidence used.
- [ ] 🔴 `A 俊安` **Realistic agent workload.** The 20 programs each take < 1 s, so startup dominates. Add a full
  SWE-bench-style trace: `git clone`, project `pip install`, build, test suite, and a long-lived session.
  - **Future Work only** (scope too large before the talk).
- [ ] 🔴 `A 俊安` **Missing dimensions.**
  - [x] Firecracker snapshot/restore (log 15): spawn → output → exit in 149 ms vs same-session cold start runc 243,
    runsc 232, Firecracker 464 ms. Warm pools (keeping restored VMs ready) are still not done.
  - Remaining items (**Future Work only**, scope too large before the talk): memory density under load instead of idle;
    CPU overhead under contention; GPU access for agents; warm-pool scheduling.
- [ ] 🔴 `B 沈言` **Other sandbox families** as cheap baselines: nsjail / bubblewrap / Landlock, and WebAssembly runtimes.
