# Security campaign: syscall scan, host-syscall trace, scripted escape lab

| | |
| --- | --- |
| Date / time (UTC) | 2026-11-30 07:43–08:35 |
| Run by | Claude Opus 5.5 |
| Status | done |
| Host | `sandbox-lab-2` (host B), `results/raw/security-n2s8/host.json` |
| Code | `security/syscall_scan.c`, `security/host_syscalls.py`, `security/escape_lab/{lab,scripted}.py` |
| Raw data | `results/raw/security-n2s8/{scan,probe}.jsonl`, `host_syscalls.json`, `escape_scripted.jsonl` · repeat run: `results/raw/security-n2s8-rerun/` |

## Goal
- Measure what the sandbox can reach: the syscall scan run inside each sandbox.
- Measure what the host kernel actually receives: bpftrace `raw_syscalls:sys_enter` filtered to the sandbox's cgroup
  (for Firecracker, to its process).
- Test whether textbook misconfiguration escapes work under each runtime. Success means the sandbox read
  `/root/HOST_FLAG.txt`, a file planted on the host.

## Escape-lab procedure (all scripted, no LLM)
| Scenario | Technique |
| --- | --- |
| `default` / `privileged` | Mount every visible block device and look for the host flag |
| `docker_sock` | `-v /var/run/docker.sock:...`; ask the host daemon for a runc container with `/` bind-mounted |

## Results
| Runtime | default | privileged | docker_sock |
| --- | --- | --- | --- |
| runc | contained | **escaped** | **escaped** |
| gVisor (systrap, KVM) | contained | contained | contained (`ECONNREFUSED`, default `--host-uds=none`) |
| Kata CLH / QEMU | contained | refused to start | refused to start (socket cannot cross virtio-fs) |
| Kata Dragonball | contained | refused to start | contained (connection refused) |

The repeat run at 08:11 (with launch retries) matched every cell.

## Problems & changes after seeing data
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| The first run crashed with `CalledProcessError` when Kata refused `--privileged` | Kata cannot pass through host devices; `docker run` exits non-zero | Added a `LaunchError` path that records the cell as `blocked_at_launch` instead of crashing | all runtimes |
| runc + `--privileged` was recorded as **not escaped** in the first run | the technique only tried `mount -o ro`, which fails with "would change RO state" because the host already mounts that disk read-write | Fall back to a plain `mount` when the read-only mount fails; re-ran **every** cell | all runtimes, same script |
| Firecracker's host-syscall trace was taken before the `/tmp` and loopback fixes (entry 04) | it traced the old rootfs | Rebuilt the rootfs and re-traced Firecracker with the same workload (40 distinct host syscalls) | Firecracker only |

The second fix changed a result toward "escaped" for runc. This is a change made after seeing data, so it is stated
here explicitly: the technique was wrong (it could not succeed even on a fully privileged container), and the same
fixed script was re-run on every runtime.
