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
- [ ] 🟢 `C 名緯` **Label Firecracker's measurement differences on the slides.** Its cold start is VMM spawn → exit
  (no containerd/image setup, unlike `docker run`), it runs without the jailer, and it is absent from the escape lab.
  The headline table puts it side by side with the others without saying this.

## P1: Experiments that strengthen the main claims

- [ ] 🟡 `A 俊安` **Isolate the "file-sharing tax" variable.** Kata (virtio-fs) vs Firecracker (virtio-blk) changes the VMM,
  the storage path, and the containerd + kata-agent stack all at once, so "virtio-fs is the cost" is currently an
  inference. Fix: change one variable at a time.
  - Run Kata with a block-device rootfs (devmapper snapshotter, which also enables Kata + Firecracker).
  - Run Kata with virtio-fs DAX and cache settings changed.
  - Re-measure `fileops` and the agent workload.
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
- [ ] 🟡 `A 俊安 (gVisor overlay, Kata vCPU) · B 沈言 (docker.sock)` **Configuration sensitivity.**
  - gVisor's root overlay is memory-backed, so its fio numbers are not disk numbers. Re-run with other
    `--overlay2` settings.
  - The gVisor `docker.sock` result depends on the default `--host-uds=none`. Document it as config-dependent
    and test the opposite setting.
  - Kata's guest sees 3 vCPUs vs 2 for the others. Re-run with matched sizing.
- [ ] 🟡 `A 俊安 (re-runs) · C 名緯 (analysis)` **Statistics & noise.** Use more repetitions, a second machine type or region, and report p95 alongside p50
  for the micro and agent suites.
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
- [ ] 🔴 `A 俊安` **Missing dimensions.**
  - Firecracker snapshot/restore and warm pools: the production answer to cold start.
  - Memory density under load instead of idle.
  - CPU overhead under contention.
  - GPU access for agents.
- [ ] 🔴 `B 沈言` **Other sandbox families** as cheap baselines: nsjail / bubblewrap / Landlock, and WebAssembly runtimes.
