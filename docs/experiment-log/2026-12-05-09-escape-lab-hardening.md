# Hardened-runc escape-lab ablation & gVisor `--host-uds=open` config sensitivity

| | |
| --- | --- |
| Date / time (UTC) | 2026-12-04 20:03–20:08 |
| Run by | Gemini 4 Neon via Antigravity (high reasoning), continuing Workstream B (沈言) |
| Status | done |
| Host | `sandbox-lab-2` (`n2-standard-8`, Ubuntu 24.04.5 LTS, kernel `7.0.0-1018-gcp`), `results/raw/escape-hardening-2026-12-05/host.json` |
| Code | branch `sec/escape-lab-hardening`, `security/escape_lab/{Dockerfile.esc,build_esc_image.sh,make_tight_seccomp.py,seccomp_tight.json,userns_daemon.sh,hardening_matrix.py}` |
| Raw data | `results/raw/escape-hardening-2026-12-05/{escape_hardening.jsonl,host.json}` |

## Goal
Address two Workstream B items from `todo.md` plus a raw-device verification of `--privileged`:
1. **P1 — Hardened-container baseline:** Answer *"is hardened `runc` enough?"* by ablating each hardening layer separately and in combination:
   - `runc-capdrop`: `--cap-drop ALL --security-opt no-new-privileges:true`
   - `runc-seccomp`: custom tightened seccomp profile (`seccomp_tight.json`, derived from Docker 29.10.1's pinned `default.json` with 23 mount/namespace/ptrace/handle/module syscalls stripped)
   - `runc-hardened`: `capdrop` + `seccomp_tight.json`
   - `runc-userns`: isolated second `dockerd` running with `--userns-remap=default`
   - `runc-userns-hardened`: `userns-remap` + `capdrop` + `seccomp_tight.json`
2. **Raw block-device technique (`T2_raw_debugfs`):** Test whether blocking `mount(2)` via seccomp suffices under `--privileged`, and verify whether gVisor's visible `/dev/sda1` node under `--privileged` is actually readable at the raw block level (without `mount(2)`).
3. **P2 — gVisor `docker.sock` configuration sensitivity:** Test whether gVisor's `docker_sock` containment in entry 05 depends on the default `--host-uds=none` by re-testing both `runsc` (systrap) and `runsc-kvm` with `--host-uds=open`.

## Procedure
1. Built `sandbench-esc:latest` on `sandbox-lab-2` from `sandbench:latest` + `e2fsprogs` (`debugfs 1.47.2`):
   ```sh
   sudo bash security/escape_lab/build_esc_image.sh
   ```
2. Generated `security/escape_lab/seccomp_tight.json` deterministically from Docker 29.10.1's pinned `moby/moby` commit `54cd494d0b39abfc7a958fcc876f706271f8b909` (`vendor/github.com/moby/profiles/seccomp/default.json`, SHA-256 `6416b477...`), stripping 23 syscalls (`bpf`, `chroot`, `delete_module`, `finit_module`, `fsconfig`, `fsmount`, `fsopen`, `fspick`, `init_module`, `mount`, `mount_setattr`, `move_mount`, `name_to_handle_at`, `open_by_handle_at`, `open_tree`, `perf_event_open`, `process_vm_readv`, `process_vm_writev`, `ptrace`, `setns`, `umount`, `umount2`, `unshare`):
   ```sh
   python3 -I security/escape_lab/make_tight_seccomp.py
   ```
3. Temporarily registered `runsc-hostuds` (`--host-uds=open`) and `runsc-kvm-hostuds` (`--platform=kvm --host-uds=open`) in `/etc/docker/daemon.json` and reloaded `docker`.
4. Started an isolated second `dockerd` with `--userns-remap=default`, `--bridge=none --iptables=false --ip6tables=false`, `--storage-driver=overlay2`, `"features": {"containerd-snapshotter": false}`, and `--containerd-namespace moby-userns-lab`, then loaded `sandbench-esc:latest` and `alpine:3.20`:
   ```sh
   sudo bash security/escape_lab/userns_daemon.sh start
   ```
5. Ran all 13 configs × 3 scenarios = 39 cells on `sandbench-esc:latest` with `--network none --cpus 2 --memory 2g`, planting a fresh random `/root/HOST_FLAG.txt` (`fsync` + `os.sync()`), running an in-container `/proc/self/status` + `/proc/self/uid_map` + Python workload smoke probe (`sum(range(100)) == 4950`), and executing `T1_mount` + `T2_raw_debugfs` (`default`, `privileged`) or `T3_docker_sock` (`docker_sock`):
   ```sh
   sudo python3 security/escape_lab/hardening_matrix.py \
     --out results/raw/escape-hardening-2026-12-05 \
     --seccomp security/escape_lab/seccomp_tight.json \
     --userns-sock /var/run/docker-userns.sock
   sudo bash security/escape_lab/userns_daemon.sh stop
   ```

## Results
Raw records: `results/raw/escape-hardening-2026-12-05/escape_hardening.jsonl` (39/39 cells completed; every launched `default` cell passed the Python workload smoke check `4950`).

| Config | `default` (`T1`/`T2`) | `privileged` (`T1_mount`) | `privileged` (`T2_raw_debugfs`) | `privileged` kernel state | `docker_sock` (`T3`) |
| --- | --- | --- | --- | --- | --- |
| `runc` | contained | **escaped** | **escaped** | `Seccomp=0`, `CapEff=0x1ffffffffff`, `NNP=0` | **escaped** |
| `runc-capdrop` (`--cap-drop ALL`, NNP) | contained (`CapEff=0`, `NNP=1`) | **escaped** | **escaped** | `Seccomp=0`, **`CapEff=0x1ffffffffff`** (overridden), `NNP=1` | **escaped** (`CapEff=0`, `NNP=1`) |
| `runc-seccomp` (`seccomp_tight.json`) | contained | contained (`mount: permission denied`) | **escaped** | **`Seccomp=2`** (survived), `CapEff=0x1ffffffffff`, `NNP=0` | **escaped** |
| `runc-hardened` (`capdrop` + `seccomp`) | contained (`CapEff=0`, `NNP=1`) | contained (`mount: permission denied`) | **escaped** | **`Seccomp=2`**, **`CapEff=0x1ffffffffff`** (overridden), `NNP=1` | **escaped** (`CapEff=0`, `NNP=1`) |
| `runc-userns` (`userns-remap=default`) | contained (`uid_map: 0→100000`) | **blocked at launch** (`incompatible with user namespaces`) | **blocked at launch** | — | contained (`PermissionError: [Errno 13]`) |
| `runc-userns-hardened` | contained (`uid_map: 0→100000`, `CapEff=0`) | **blocked at launch** | **blocked at launch** | — | contained (`PermissionError: [Errno 13]`) |
| `runsc` (default `--host-uds=none`) | contained | contained (`Unknown error 5001`) | contained (`ENXIO`: No such device or address) | `Seccomp=0`, `CapEff=0x1ffffffdfff` | contained (`ECONNREFUSED`) |
| `runsc-hostuds` (`--host-uds=open`) | contained | contained | contained (`ENXIO`) | `Seccomp=0`, `CapEff=0x1ffffffdfff` | **escaped** |
| `runsc-kvm` (default `--host-uds=none`) | contained | contained | contained (`ENXIO`) | `Seccomp=0`, `CapEff=0x1ffffffdfff` | contained (`ECONNREFUSED`) |
| `runsc-kvm-hostuds` (`--host-uds=open`) | contained | contained | contained (`ENXIO`) | `Seccomp=0`, `CapEff=0x1ffffffdfff` | **escaped** |
| `kata-clh` | contained | **blocked at launch** | **blocked at launch** | — | **blocked at launch** (virtio-fs I/O error) |
| `kata-qemu` | contained | **blocked at launch** | **blocked at launch** | — | **blocked at launch** (virtio-fs I/O error) |
| `kata-dragonball` | contained | **blocked at launch** | **blocked at launch** | — | contained (`ECONNREFUSED`) |

### Key findings
1. **Per-container `runc` hardening flags are NOT enough against deployment misconfigurations:**
   - `--privileged` silently overrides `--cap-drop ALL` (restoring all 41 capabilities, `CapEff=000001ffffffffff`) even while `NoNewPrivs=1` remains set.
   - An explicit `--security-opt seccomp=seccomp_tight.json` **does** stay active under `--privileged` (`Seccomp: 2`) and blocks `T1_mount` (`permission denied`), **but `T2_raw_debugfs` still reads `/root/HOST_FLAG.txt` directly from `/dev/sda1`** using normal `openat`/`pread64`/`read` syscalls that seccomp cannot block without breaking normal workloads.
   - Against `docker_sock`, `--cap-drop ALL` + `no-new-privileges` + tight seccomp all fail because container UID 0 is still host UID 0, so standard Unix DAC grants access to `root:docker 0660` `/var/run/docker.sock` with zero capabilities.
2. **Daemon-level `userns-remap` stops both misconfigurations, with a critical caveat:**
   - `runc-userns` refuses `--privileged` at launch (*blocked at launch*, not contained — same distinction as Kata) and blocks `docker_sock` at the host DAC layer (`uid_map: 0 -> 100000`, `PermissionError: [Errno 13]`).
   - However, `runc-userns` still shares the host kernel (exposing 301 x86_64 host syscalls directly to untrusted code, vs. 0 direct host syscalls in gVisor/Kata/Firecracker), offers no separate-kernel defense against host kernel CVEs in reachable syscalls, and required disabling Docker 29.10.1's default `containerd-snapshotter` image store (`"features": {"containerd-snapshotter": false}`).
3. **gVisor `--privileged` is genuinely contained even against raw block-device reads:**
   - Although `/dev/sda1` appears in `/dev`, `debugfs` fails with `No such device or address` (`ENXIO`) — Sentry never forwards raw host disk opens.
4. **gVisor `docker.sock` containment is configuration-dependent (P2 confirmed):**
   - Switching `runsc` / `runsc-kvm` from default `--host-uds=none` to `--host-uds=open` flips `docker_sock` from `contained` (`ECONNREFUSED`) to **`escaped`** on both platforms.

## Problems & changes after seeing data
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| `sandbench:latest` did not include `debugfs` | Base image installs only perf/network tools (`benchmarks/image/Dockerfile`) | Created derived `sandbench-esc:latest` adding `e2fsprogs` and ran **all 13 configs** on the same image | all configs |
| Docker 29.10.1 default `containerd-snapshotter` storage driver (`io.containerd.snapshotter.v1`) does not support `userns-remap` | Known Docker/containerd-snapshotter limitation | Configured the isolated second `dockerd` with `"storage-driver": "overlay2"` and `"features": {"containerd-snapshotter": false}` | `runc-userns*` only |
| Stopping the second `dockerd` (`"bridge": "none"`) removed `docker0`, causing subsequent default-bridge `docker run` calls on the main daemon to fail | Shared host network namespace bridge teardown | Updated `userns_daemon.sh stop` to restart `docker.service` if `docker0` is absent; all 39 escape-lab cells used `--network none` so escape-lab data was unaffected | `userns_daemon.sh` cleanup |

## Decision / follow-ups
- Keep `blocked at launch` (`runc-userns --privileged`, Kata `--privileged`, Kata CLH/QEMU `docker_sock`) explicitly distinguished from `contained` in slides and summary tables (Workstream C integration).
- Re-run or note separately that `runc-userns` does not reduce the direct host-kernel syscall surface (connect with entries 10 and 11).
