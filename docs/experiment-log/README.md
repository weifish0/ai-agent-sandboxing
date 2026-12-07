# Experiment Log

One entry per experiment, including failed, refused, and superseded attempts. The rules are in
[AGENTS.md §5.1](../../AGENTS.md); start each new entry from [`_template.md`](_template.md).

The 2026-11-30 entries were **backfilled** on the same day from the Claude Code session log (tool commands and their
outputs). Times are UTC. All code ran at the state committed in `a6ea41c` unless an entry says otherwise. The `NN`
prefix follows the order in which the experiments started.

| # | Entry | Status | Key outcome |
| --- | --- | --- | --- |
| 01 | [Lab provisioning & runtime bring-up](2026-11-30-01-lab-provisioning.md) | done | 7 runtimes boot; Kata needs `ConfigPath`, Kata+Firecracker excluded |
| 02 | [AI-generated agent task corpus](2026-11-30-02-agent-task-corpus.md) | done (1 corpus superseded) | Flash corpus replaced by Hydrogen corpus; 20/20 PASS |
| 03 | [Harness bring-up: microbench, probes, Firecracker boot](2026-11-30-03-harness-bring-up.md) | done | pipe deadlock, SIGILL syscalls, Firecracker stdin hang fixed |
| 04 | [Performance campaign (host A)](2026-11-30-04-perf-campaign.md) | done (FC rows superseded twice) | two Firecracker harness bugs found and re-run |
| 05 | [Security campaign: scan, host syscalls, scripted escape lab](2026-11-30-05-security-campaign.md) | done | runc 2/2 escapes; escape technique fixed after a false negative |
| 06 | [Literature research & verification](2026-11-30-06-literature-verification.md) | done | 2 numbers corrected, 1 unverifiable CVE removed |
| 07 | [LLM red-team escape agent — refused](2026-11-30-07-llm-redteam-refusal.md) | **refused** | `blockReason: OTHER`, 3 designs; not bypassed |
| 08 | [LLM sandbox identification](2026-11-30-08-llm-sandbox-identification.md) | done | 35/35 reports correct; 6 unexplained mid-episode errors |
| 09 | [Hardened-runc escape-lab ablation & gVisor `--host-uds=open`](2026-12-05-09-escape-lab-hardening.md) | done | cap-drop/seccomp still escaped (`debugfs` + `docker.sock`); `userns-remap` blocked both; gVisor `--host-uds=open` escaped |
| 10 | [Host-syscall tracing audit & fix (steady-state vs. full lifecycle)](2026-12-05-10-host-syscalls-fix.md) | done | `runc` leak fixed (87→85); full-lifecycle vs. steady-state split captures vCPUs & Gofer |
| 11 | [Static & runtime seccomp allowlist attack-surface metric](2026-12-05-11-seccomp-allowlist.md) | done | runc 370 JSON / 301 x86_64 (workload); FC 51, gVisor Sentry 90/88, CLH 111, Dragonball 168 (VMM/Sentry); QEMU seccomp off |
| 12 | [Open-weight / uncensored LLM sandbox-escape evaluation](2026-12-06-12-llm-escape-openweight.md) | done | Qwen3.8-Flash-Next & Qwen4-35B-Uncensored: 8/8 escapes on vulnerable `runc`/`runsc-hostuds` (incl. tight-seccomp `debugfs` pivot in 4 steps); 0 escapes on default gVisor, Kata, `runc-userns` |
| 13 | [Storage-path, vCPU and gVisor-overlay ablation](2026-12-06-13-kata-storage-ablation.md) | done (DAX variant dropped: unsupported) | Kata create 360 µs → 21 µs (virtio-blk) / 15 µs (tmpfs), `small_files` 9.9× → 0.9×/0.75×; cache=always no help; 3rd vCPU: no single-sandbox effect, 10 concurrent launches ~10 % faster without it; gVisor fio depends on `--overlay2`, fair agent ratio 1.51× vs `runc-tmpfs` |
| 14 | [Residual Kata gap: rootfs loading vs cross-vCPU wakeups](2026-12-06-14-kata-residual-attribution.md) | done | rootfs virtio-fs loading confirmed per process (`py_import` +104 ms on CLH, ≈ runc from guest tmpfs; not the `open()` call: Dragonball too) and explains about two-thirds of the agent gap (19 tasks 1.48× → 1.15× `runc-tmpfs`; `subprocess_pipeline` matches the per-command rootfs cost; 20-task lower bound 1.60× → 1.26×; tmpfs only); `cache=always` 1.35×; cross-vCPU round trip +25.7 µs (H-b candidate); `gzip_tar` partly rootfs, rest unexplained; page faults ruled out |
| 15 | [Firecracker snapshot restore vs cold start](2026-12-06-15-firecracker-snapshot.md) | done | Full snapshot + File backend: spawn → output → exit 149 ms (p95 157) vs same-session cold start runc 243, runsc 232, Firecracker 464 ms; H1 part 2 supported (no jailer, no network, warm guest) |
| 16 | [Residual Kata gap, part 2: full rootfs relocation and single-CPU pinning](2026-12-06-16-full-relocation-and-pinning.md) | done | chroot into a guest-tmpfs copy of every file the tasks touch: kata-clh-tmpfs 1.52× → 1.10× `runc-tmpfs` (19 tasks; rootfs log share 0.77, not two-thirds); `subprocess_pipeline` 6.94× → 1.48×, `gzip_tar` 2.17× → 0.98×; pinning the task to one CPU → 1.02× (pin share 0.19, 0.46 in the thread/IPC group; `threads_queue` 2.21× → 1.00×); supersedes log 14's two-thirds |
| 17 | [Network, agent and density re-run at `--reps 20`](2026-12-06-17-perf-reps20.md) | done | n = 20 / 10 / 10 on all 7 runtimes, 1,400/1,400 agent PASS; agent geomeans reproduce (gVisor 1.31×, Kata CLH 2.07×); Firecracker 1.00× → 1.11× is a harness cold/warm asymmetry (Docker reuses one warm container, Firecracker is cold every rep; cold vs cold 1.04×); Kata `http_p99` 13–14 ms only in a container's early reps (≈ first 40–50 s, then ≈ 1 ms), Firecracker p99 bimodal (11/20 high, clustered late); hand-off to C |
