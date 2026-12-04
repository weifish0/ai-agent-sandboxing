# Static seccomp allowlist attack-surface metric

| | |
| --- | --- |
| Date / time (UTC) | 2026-12-04 19:49–19:58 |
| Run by | Gemini 4 Neon via Antigravity (thought level high), delegated by Claude Code |
| Status | done (gVisor pending runtime measurement on `sandbox-lab-2`) |
| Host | Local workstation (static upstream source parse; runtime versions pinned to `results/raw/security-n2s8/host.json`) |
| Code | branch `sec/seccomp-allowlist`, `security/seccomp_allowlist.py` |
| Raw data | `results/raw/seccomp-allowlist/seccomp_allowlist.json` |

## Goal
Implement the first fix of `todo.md` P1 ("Better attack-surface metric"): measure the **static seccomp allowlist size**
per runtime from pinned upstream sources matching `results/raw/security-n2s8/host.json`, complementing the
workload-dependent dynamic trace in `security/host_syscalls.py`.

**Threat-model distinction (must never be conflated):**
- **`runc` (Docker default seccomp profile):** the untrusted workload calls the host kernel directly; the allowlist bounds
  what the **workload itself** can invoke.
- **gVisor Sentry, Firecracker VMM, Cloud Hypervisor VMM, Kata + QEMU:** the untrusted workload never calls the host
  kernel directly (it talks to Sentry or to a guest Linux kernel). Any host seccomp filter bounds what a **compromised
  sandbox component** could invoke after a first-stage Sentry or guest-to-hypervisor escape—a different threat step.

## Procedure
1. Resolved exact git tags and peeled commit SHAs over HTTPS with `git ls-remote --tags` matching the versions in
   `results/raw/security-n2s8/host.json` (`docker 29.10.1`, `firecracker v1.18.0`, `cloud-hypervisor v54.1`,
   `runsc release-20261123.2`, `kata 4.4.0` / `qemu 11.1.3`).
2. Implemented `security/seccomp_allowlist.py` (Python 3 stdlib only), which downloads pinned upstream files over HTTPS
   into a fresh temporary cache directory **outside** the repository, never executes downloaded files, parses the
   seccomp definitions, and emits deterministic JSON with no embedded timestamps.
3. Ran in Python isolated mode (`-I`) twice and verified byte-for-byte reproducibility:
   ```sh
   python3 -I security/seccomp_allowlist.py
   TMP_OUT=$(mktemp /tmp/seccomp_verify.XXXXXX.json)
   python3 -I security/seccomp_allowlist.py --out "$TMP_OUT"
   cmp -s results/raw/seccomp-allowlist/seccomp_allowlist.json "$TMP_OUT"
   shasum -a 256 results/raw/seccomp-allowlist/seccomp_allowlist.json "$TMP_OUT"
   ```
   Both runs produced identical SHA-256: `53eb5a0cc533b8d60cbe3856d8f6cf107d599df7910887c5beea1c30a8b7a612`.

## Sources pinned
| Runtime | Upstream repo & tag | Commit SHA | Pinned file(s) parsed |
| --- | --- | --- | --- |
| `runc` (Docker 29.10.1) | `moby/moby` `docker-v29.10.1` | `54cd494d0b39abfc7a958fcc876f706271f8b909` | `vendor/github.com/moby/profiles/seccomp/default.json`, `daemon/pkg/oci/caps/defaults.go` |
| `firecracker` v1.18.0 | `firecracker-microvm/firecracker` `v1.18.0` | `eaf83bb718a559d324613d566eaf776b31a62340` | `resources/seccomp/x86_64-unknown-linux-musl.json` |
| `kata-clh` (CLH v54.1) | `cloud-hypervisor/cloud-hypervisor` `v54.1` | `74aeae19cb1ee2c44d33796b0e4e95e1a68e94dd` | `vmm/src/seccomp_filters.rs` (+ Kata `configuration-clh-runtime-rs.toml.in` verifying `disable_seccomp = false`) |
| `gvisor` `release-20261123.2` | `google/gvisor` `release-20261123.2` | `de7dc4736c29acb9c3ed24e1a87103993da34954` | Not parsed from Go source (pending runtime measurement) |
| `kata-qemu` (Kata 4.4.0 / QEMU 11.1.3) | `kata-containers/kata-containers` `4.4.0` (shim commit) | `3fa2b14eec026be731b345ca955eed4cdc74db26` (tag `4.4.0`: `f9cbda4d...`) | `src/runtime-rs/config/configuration-qemu-runtime-rs.toml.in`, `src/runtime-rs/Makefile`, `src/runtime-rs/crates/hypervisor/src/qemu/cmdline_generator.rs`, `docs/how-to/how-to-use-seccomp-with-runtime-rs.md` |

## Results
Raw output: `results/raw/seccomp-allowlist/seccomp_allowlist.json` (all counts for `x86_64`, host kernel `7.0.0-1018-gcp`).

| Runtime | Threat step (what is bounded) | Static allowlist (x86_64) | Argument-restricted | Notes / breakdown |
| --- | --- | --- | --- | --- |
| `runc` (Docker 29.10.1) | **Workload → host kernel** (direct) | **370** with default caps (369 unconditional + 1 `chroot` via `CAP_SYS_CHROOT`); **+45** only with non-default caps (415 across all allow rules) | 3 in default set (`clone`, `personality`, `socket`) | 369 unconditional = 366 always + 3 `minKernel >= 4.8` (`process_vm_readv`, `process_vm_writev`, `ptrace`); `clone3` returns `ENOSYS` without `CAP_SYS_ADMIN`; 14 default caps verified from `daemon/pkg/oci/caps/defaults.go`. JSON list includes x86/x32 sub-arch compat names. |
| `firecracker` v1.18.0 | **Compromised VMM → host kernel** | **51** union (`vmm`: 51, `api`: 32, `vcpu`: 27) | **14** always arg-restricted across threads (**15** in ≥1 thread: `madvise` is unrestricted in `vmm`, restricted in `api`/`vcpu`) | `api` and `vcpu` are strict subsets of `vmm`. `ioctl` accounts for 24 filter entries in `vmm`, 1 in `api`, 19 in `vcpu`. |
| `kata-clh` (CLH v54.1) | **Compromised VMM → host kernel** | **111** union (`vmm`: 111, `migration`: 62, `vcpu`: 52, `migration_tcp_worker`: 41, `http_api`: 37, `main`: 36, `serial_manager`: 30, `migrate_send_postcopy`: 28, `signal_handler`: 27, `pty_foreground`: 24, `event_monitor`: 20) | `vmm`: 3 (`ioctl`, `socket`, `umask`); `vcpu`: 3 (`fallocate`, `ioctl`, `prctl`); `migration`: 0 | Includes `common_thread_rules()` (8) + `get_seccomp_rules()` fallback `openat`/`prctl`. Excludes non-x86_64 (`faccessat`, `ppoll`, `unlinkat`) and optional `dhat-heap`; optional `dbus_api` (33) adds 0 to union. Covers `vmm/src/seccomp_filters.rs` only (`virtio-devices/src/seccomp_filters.rs` and separate `virtiofsd` excluded). |
| `gvisor` `release-20261123.2` | **Compromised Sentry → host kernel** | **pending runtime measurement** | — | Not counted from Go source and not estimated. Workstream B will record exact counts on `sandbox-lab-2` from `runsc` debug log `"Installing seccomp filters for N syscalls"` (both `systrap` and `kvm`). |
| `kata-qemu` (4.4.0 / QEMU 11.1.3) | **Compromised VMM → host kernel** | **seccomp disabled by default** (no count) | — | `configuration-qemu-runtime-rs.toml.in` uses `@DEFSECCOMPSANDBOXPARAM@`, which `src/runtime-rs/Makefile` sets to `""`; `cmdline_generator.rs` omits `-sandbox` when empty. Enabled by default only on NVIDIA Kata handlers. |

## Problems & changes after seeing data
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| `profiles/seccomp/default.json` returned HTTP 404 on `moby/moby` at `docker-v29.10.1` | Docker 29 extracted seccomp profiles to `github.com/moby/profiles/seccomp` (`v0.3.0`) and vendored it; `oci/caps/defaults.go` also moved under `daemon/pkg/` | Located and pinned `vendor/github.com/moby/profiles/seccomp/default.json` (verified identical syscall set to `default_linux.go`) and `daemon/pkg/oci/caps/defaults.go` at the exact tag commit `54cd494d...` | `runc` |
| Kata `host.json` records shim commit `3fa2b14e...`, while git tag `4.4.0` points to `f9cbda4d...` | Tag `4.4.0` added one workflow-only PR (`#14440`) after the shim commit (`#14434`); verified via GitHub compare API that only `.github/workflows/release-{amd64,arm64}.yaml` changed | Pinned Kata files to `3fa2b14e...` (exact shim commit in `host.json`) and recorded `tag_commit_sha: f9cbda4d...` alongside it | `kata-qemu`, `kata-clh` |
| Cloud Hypervisor `vmm/src/seccomp_filters.rs` contains `#[cfg(...)]` arch/feature guards and adds `openat`/`prctl` fallbacks inside `get_seccomp_rules()` | Plain regex over `libc::SYS_*` would miscount `aarch64`/`riscv64`-only syscalls (`faccessat`, `ppoll`, `unlinkat`), optional `dhat-heap`, and per-thread fallback rules | Implemented a small structured parser for `#[cfg(...)]` predicates, `common_thread_rules()`, and `get_seccomp_rules()` fallbacks | `kata-clh` |

## Decision / follow-ups
- **Workstream B (lab VM):** Run `runsc` with `--debug` on `sandbox-lab-2` for both `systrap` and `kvm` platforms and capture the `"Installing seccomp filters for N syscalls"` log line to populate the `gvisor` entry (replacing the unverified "~53" docs claim currently on the slides).
- **Notable findings for Workstream C integration:**
  1. Docker 29.10.1's default profile lists **370** allowed syscall names on x86_64 with default caps (vs. "~350" on the slides), and restricts `socket` via 30 `arg0` address-family rules (alongside arg-restricted `clone` and `personality`).
  2. Firecracker v1.18.0 allows **51** distinct syscalls statically (up from the NSDI 2020 paper's 24 cited in `docs/research/literature-review.md`), with 24 `ioctl` rules in `vmm` and 19 in `vcpu`.
  3. Cloud Hypervisor v54.1 allows **111** distinct syscalls in its VMM crate (over 2× Firecracker), and Kata 4.4.0 + QEMU 11.1.3 runs with QEMU `-sandbox` seccomp **off** by default.
  4. The second `todo.md` P1 fix (kernel coverage via `kcov` / `ftrace`) remains future lab work.
