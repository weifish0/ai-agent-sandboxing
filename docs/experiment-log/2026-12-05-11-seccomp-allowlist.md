# Static seccomp allowlist attack-surface metric

| | |
| --- | --- |
| Date / time (UTC) | 2026-12-04 19:49–19:58 (static parse) · 2026-12-04 20:01–20:09 (live VM BPF measurement) |
| Run by | Gemini 4 Neon via Antigravity (high reasoning) |
| Status | done |
| Host | Local workstation (static parse) + `sandbox-lab-2` (`7.0.0-1018-gcp`, live BPF dump) |
| Code | branch `sec/seccomp-allowlist`, `security/seccomp_allowlist.py`, `security/measure_gvisor_seccomp.py` |
| Raw data | `results/raw/seccomp-allowlist/{seccomp_allowlist.json,gvisor_runtime_seccomp.json}` |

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
| `gvisor` `release-20261123.2` | **Compromised Sentry/Gofer → host kernel** | **Measured live via kernel BPF** (see below): `runsc` Sentry **90** (42 uncond + 48 arg-restricted), Gofer **49** (union **96**); `runsc-kvm` Sentry **88** (42 uncond + 46 arg-restricted), Gofer **49** (union **94**) | **48** (`runsc`) / **46** (`runsc-kvm`) in Sentry; **16** in Gofer | Not counted from Go source. `runsc` debug logs showed precompiled BPF loaded with `HostFS=readwrite` (`directfs` enabled by default), so exact counts were dumped directly from the live kernel BPF via `PTRACE_SECCOMP_GET_FILTER` on `sandbox-lab-2`. |
| `kata-qemu` (4.4.0 / QEMU 11.1.3) | **Compromised VMM → host kernel** | **seccomp disabled by default** (no count) | — | `configuration-qemu-runtime-rs.toml.in` uses `@DEFSECCOMPSANDBOXPARAM@`, which `src/runtime-rs/Makefile` sets to `""`; `cmdline_generator.rs` omits `-sandbox` when empty. Enabled by default only on NVIDIA Kata handlers. |

## Problems & changes after seeing data
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| `profiles/seccomp/default.json` returned HTTP 404 on `moby/moby` at `docker-v29.10.1` | Docker 29 extracted seccomp profiles to `github.com/moby/profiles/seccomp` (`v0.3.0`) and vendored it; `oci/caps/defaults.go` also moved under `daemon/pkg/` | Located and pinned `vendor/github.com/moby/profiles/seccomp/default.json` (verified identical syscall set to `default_linux.go`) and `daemon/pkg/oci/caps/defaults.go` at the exact tag commit `54cd494d...` | `runc` |
| Kata `host.json` records shim commit `3fa2b14e...`, while git tag `4.4.0` points to `f9cbda4d...` | Tag `4.4.0` added one workflow-only PR (`#14440`) after the shim commit (`#14434`); verified via GitHub compare API that only `.github/workflows/release-{amd64,arm64}.yaml` changed | Pinned Kata files to `3fa2b14e...` (exact shim commit in `host.json`) and recorded `tag_commit_sha: f9cbda4d...` alongside it | `kata-qemu`, `kata-clh` |
| Cloud Hypervisor `vmm/src/seccomp_filters.rs` contains `#[cfg(...)]` arch/feature guards and adds `openat`/`prctl` fallbacks inside `get_seccomp_rules()` | Plain regex over `libc::SYS_*` would miscount `aarch64`/`riscv64`-only syscalls (`faccessat`, `ppoll`, `unlinkat`), optional `dhat-heap`, and per-thread fallback rules | Implemented a small structured parser for `#[cfg(...)]` predicates, `common_thread_rules()`, and `get_seccomp_rules()` fallbacks | `kata-clh` |

## Runtime BPF verification & gVisor measurement (`sandbox-lab-2`)
When `runsc --debug` was run on `sandbox-lab-2`, gVisor `release-20261123.2` loaded a **precompiled** seccomp program (`filter.go:69 Loaded precompiled seccomp instructions for options ... HostFS=readwrite`) rather than printing `"Installing seccomp filters for N syscalls"`. To obtain exact, assumption-free counts, `security/measure_gvisor_seccomp.py` attached to live sandbox processes via `ptrace(PTRACE_SECCOMP_GET_FILTER)` and evaluated every installed cBPF filter across all 373 x86_64 syscalls in `/usr/include/x86_64-linux-gnu/asm/unistd_64.h` (forward-DAG traversal handling `seccomp_data.args` branches).

Raw output: `results/raw/seccomp-allowlist/gvisor_runtime_seccomp.json`.

| Runtime / component | Threat step | Filter stack (insns) | Allowed x86_64 syscalls | Unconditional | Arg-restricted | Denied action | Cross-check vs. static parse |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `runsc` Sentry (`systrap`) | Compromised Sentry → host | 1 (`[602]`) | **90** | 42 | **48** | `KILL_PROCESS` | Replaces unverified `"~53"` slide figure; includes `directfs` (`HostFS=readwrite`) syscalls |
| `runsc` Gofer (`systrap`) | Compromised Gofer → host | 1 (`[200]`) | **49** | 33 | **16** | `KILL_PROCESS` | Sentry ∪ Gofer union = **96** |
| `runsc-kvm` Sentry (`kvm`) | Compromised Sentry → host | 2 (`[10, 477]`) | **88** | 42 | **46** | `KILL_PROCESS` | 10-insn filter is KVM `mmap` rule; Sentry ∪ Gofer union = **94** |
| `runsc-kvm` Gofer (`kvm`) | Compromised Gofer → host | 1 (`[200]`) | **49** | 33 | **16** | `KILL_PROCESS` | Identical to systrap Gofer |
| `runc` workload (validation) | **Workload → host** | 1 (`[1315]`) | **301** | 298 | **3** | `ERRNO` | Matches 370 JSON names minus 69 x86/x32/non-x86_64 compat names absent from `unistd_64.h`; exact match on 3 arg-restricted (`clone`, `personality`, `socket`) |
| `kata-clh` VMM (validation) | Compromised VMM → host | per-thread (1–2) | `vmm` **111**, `vcpu0..2` **52**, `http-server` **37**, `main` **36**, `signal` **27** | 108 (`vmm`) / 49 (`vcpu`) | 3 (`vmm`) / 3 (`vcpu`) | — | **Exact 100% match** with static Rust source parse across every thread! |
| `kata-dragonball` VMM | Compromised VMM/shim → host | 1 (`[845]`) | **168** | 168 | **0** | `TRAP` | Single unified filter on built-in VMM + shim process |
| `kata-qemu` VMM (validation) | Compromised VMM → host | 0 (`Seccomp: 0`) | **seccomp disabled** | — | — | — | Confirmed live: QEMU runs without `-sandbox` seccomp |

## Decision / follow-ups
- **Resolved gVisor pending measurement:** Live kernel BPF dumps show gVisor `release-20261123.2` Sentry allows **90** x86_64 syscalls (`systrap`) / **88** (`kvm`) — higher than the `"~53"` claim on the slides because `directfs` (`HostFS=readwrite`) is enabled by default — while restricting over half of them by argument (`48/90` and `46/88`) and failing closed with `KILL_PROCESS`.
- **Notable findings for Workstream C integration:**
  1. Docker 29.10.1's default profile lists **370** allowed syscall names in JSON (**301** actual x86_64 syscall numbers in `unistd_64.h`, vs. "~350" on the slides), and restricts `socket` via 30 `arg0` address-family rules (alongside arg-restricted `clone` and `personality`).
  2. Firecracker v1.18.0 allows **51** distinct syscalls statically (up from the NSDI 2020 paper's 24 cited in `docs/research/literature-review.md`), with 24 `ioctl` rules in `vmm` and 19 in `vcpu`.
  3. Cloud Hypervisor v54.1 allows **111** distinct syscalls in its VMM thread (verified live 111/111), Kata Dragonball allows **168** (0 arg-restricted, `TRAP`), and Kata 4.4.0 + QEMU 11.1.3 runs with QEMU `-sandbox` seccomp **off** by default (verified live `Seccomp: 0`).
  4. The second `todo.md` P1 fix (kernel coverage via `kcov` / `ftrace`) remains future lab work.
