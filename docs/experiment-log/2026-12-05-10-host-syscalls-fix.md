# Host-syscall tracing audit & fix (steady-state exec vs. full lifecycle)

| | |
| --- | --- |
| Date / time (UTC) | 2026-12-04 20:09–20:16 |
| Run by | Gemini 4 Neon via Antigravity (high reasoning), continuing Workstream B (沈言) |
| Status | done |
| Host | `sandbox-lab-2` (`n2-standard-8`, Ubuntu 24.04.5 LTS, kernel `7.0.0-1018-gcp`, `bpftrace v0.20.2`), `results/raw/host-syscalls-2026-12-05/host.json` |
| Code | branch `fix/host-syscalls`, `security/host_syscalls.py` |
| Raw data | `results/raw/host-syscalls-2026-12-05/{host_syscalls_fixed.json,host.json}` |

## Goal
Audit and fix three measurement issues identified in PR #1 review of `security/host_syscalls.py` (entry 05 / `results/raw/security-n2s8/host_syscalls.json`):
1. **`runc` control-plane leak:** v1 filtered `comm != "runc:[2:INIT]" && comm != "runc"`, which still allowed `runc:[0:PARENT]` and `runc:[1:CHILD]` to leak `setns` and `unshare` into `runc`'s workload syscall count (87).
2. **Missing Kata vCPU threads and gVisor Gofer in `per_comm_distinct`:** Investigate whether those threads live in a different cgroup or were missed due to when `bpftrace` attached.
3. **Apples-to-oranges lifecycle window:** v1 traced Docker runtimes during post-boot `docker exec` (steady state), whereas Firecracker was traced across its full VM lifecycle (boot → workload → exit).

## Procedure
1. Audited live `/sys/fs/cgroup` membership and `/proc/<tid>/syscall` for all six Docker runtimes on `sandbox-lab-2`:
   - Confirmed `runsc-gofer` (`comm=exe`), `gvisor_sentry`, `runsc-fd-parkin`, `cloud-hypervisor` (`vcpu0..2`), `qemu-system-x86` (`CPU 0..2/KVM`), `virtiofsd`, and `containerd-shim-kata-v2` **all live inside `docker-<cid>.scope`** (not a separate cgroup).
   - Confirmed via `/proc/<tid>/syscall` that `kata-clh` (`vcpu0..2`) and `kata-qemu` (`CPU 0..2/KVM`) are **already parked inside syscall 16 (`ioctl`, i.e., `KVM_RUN`)** before `bpftrace` attaches in post-boot `docker exec` mode. With KVM in-kernel IRQ chip (`kernel_irqchip=on`) + `vhost-user`, guest execution rarely exits `KVM_RUN` back to userspace, so `sys_enter` recorded 0 calls for those vCPU threads in steady state.
   - Confirmed `runsc-gofer` (`exe`) makes 0 syscalls during steady-state `docker exec` of the workload because gVisor `release-20261123.2` enables `directfs` + memory overlay (`lisafs:self`) by default, so Sentry handles filesystem operations directly.
2. Updated `security/host_syscalls.py` to:
   - Exclude all `runc*` launcher helpers via `strncmp(comm, "runc", 4) != 0`.
   - Record `pre_entered_vcpu_syscalls` from `/proc/<tid>/syscall` in steady-state mode.
   - Add `full_lifecycle` mode using `docker create` + `BPFTRACE_MAX_STRLEN=128` + `str(curtask->cgroups->dfl_cgrp->kn->name) == "docker-<cid>.scope"` before `docker start -a`, capturing boot + workload + exit apples-to-apples with Firecracker.
   - Annotate `exe` as `exe (runsc-gofer)` for `runsc*` runtimes.
3. Ran both modes across all 7 runtimes with the exact same 20-task agent + `sysbench 0.2` workload:
   ```sh
   sudo python3 security/host_syscalls.py --out results/raw/host-syscalls-2026-12-05 --mode both
   ```

## Results
Raw records: `results/raw/host-syscalls-2026-12-05/host_syscalls_fixed.json`.

| Runtime | v1 (`security-n2s8`, steady exec) | v2 `steady_state_exec` (distinct / total) | v2 `full_lifecycle` (distinct / total) | Key threads captured in `full_lifecycle` |
| --- | --- | --- | --- | --- |
| `runc` | 87 (leaked `setns`, `unshare`) | **85** / 763,877 | **85** / 731,645 | `python3` (79), `sh` (36), `sort` (23), `sysbench` (23), `wc` (19) |
| `runsc` (systrap) | 52 | **53** / 1,129,579 (`gvisor_sentry` only) | **113** / 1,148,414 | `gvisor_sentry` (91), `exe (runsc-gofer)` (61), `runsc` (61), `runsc-fd-parkin` (6) |
| `runsc-kvm` | 45 | **46** / 433,346 (`gvisor_sentry` only) | **108** / 446,878 | `gvisor_sentry` (84), `exe (runsc-gofer)` (61), `runsc` (59), `runsc-fd-parkin` (6) |
| `kata-clh` | 50 | **50** / 1,245,789 (`vcpu0..2` pre-entered in `ioctl`) | **119** / 1,284,626 | `tokio-rt-worker` (63), `virtiofsd` (61), `vmm` (46), `vring_worker` (38), `cloud-hyperviso` (31), `vcpu0..2` (14/11/12) |
| `kata-qemu` | 54 | **54** / 1,215,662 (`CPU 0..2/KVM` pre-entered in `ioctl`) | **126** / 1,281,537 | `tokio-rt-worker` (62), `virtiofsd` (61), `qemu-system-x86` (54), `vring_worker` (36), `CPU 0..2/KVM` (19/9/10) |
| `kata-dragonball` | 43 | **43** / 1,522,171 (`db_vcpu1`: 1) | **80** / 1,609,787 | `vmm_master` (62), `tokio-rt-worker` (47), `db_vcpu0..2` (13/12/19), `blk_iothread_q0` (15) |
| `firecracker` | 40 (already full lifecycle) | — (no `docker exec`) | **40** / 26,358 | `firecracker` (37), `fc_vcpu 0` (15), `fc_vcpu 1` (15) |

### Key takeaways
1. **Exact `runc` fix:** Removing `runc:[0:PARENT]` and `runc:[1:CHILD]` removed exactly `setns` and `unshare` (87 → **85** in both steady-state and full-lifecycle modes).
2. **Steady-state vs. full-lifecycle explains the ranking reversal:**
   - Across the **full lifecycle** (`boot + workload + exit`), containerd-managed sandboxes (`runsc` 113, `runsc-kvm` 108, `kata-clh` 119, `kata-qemu` 126) invoke **more** distinct host syscalls than `runc` (85) because runtime startup, `runsc-gofer` / `virtiofsd` setup, and `containerd-shim-kata-v2` run *before* seccomp filters lock down the steady-state sandbox. Only built-in `kata-dragonball` (80, no separate `virtiofsd`) and raw `firecracker` (40, no containerd/shim/virtiofsd) stay below `runc` across the full lifecycle.
   - In **steady state** (after seccomp is installed, while untrusted code executes), dynamic traces stay low (`runsc` 53, `runsc-kvm` 46, `kata-clh` 50, `kata-qemu` 54, `kata-dragonball` 43) — and are best interpreted alongside the static/runtime seccomp allowlist sizes in entry 11.

## Problems & changes after seeing data
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| `bpftrace` `str()` defaults to 64-byte max length, which would truncate 77-byte `docker-<64-hex>.scope` cgroup names | `BPFTRACE_MAX_STRLEN` default is 64 | Set `BPFTRACE_MAX_STRLEN=128` in `trace()` environment before running `full_lifecycle` | all Docker runtimes |

## Decision / follow-ups
- Keep `results/raw/security-n2s8/host_syscalls.json` intact (never delete evidence, AGENTS.md §5.1). Workstream C can integrate `results/raw/host-syscalls-2026-12-05/host_syscalls_fixed.json` alongside entry 11's seccomp allowlist counts, explicitly labeling `steady_state_exec` vs. `full_lifecycle`.
