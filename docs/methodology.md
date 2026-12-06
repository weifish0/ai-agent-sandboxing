# Methodology & Reproduction

## Testbed

- Two identical Google Compute Engine `n2-standard-8` VMs (Intel Ice Lake, 8 vCPU, 32 GiB, pd-ssd 100 GB,
  Ubuntu 24.04, kernel 7.0 GCP) in `asia-east1-b`, created by `environments/gcp/create-vm.sh` with
  `--enable-nested-virtualization` so `/dev/kvm` exists inside the VM.
- **Host A** ran only the performance suites; **Host B** ran the security suites and the LLM experiments, so
  security tooling (bpftrace, concurrent sandboxes, API calls) never perturbs timing data.
- `environments/setup-host.sh` installs and registers every runtime; it was run unmodified on both hosts.

## Runtimes under test

| Name in results | What it is | Kernel the workload talks to |
| --- | --- | --- |
| `runc` | Docker 29 default OCI runtime | host kernel (namespaces, cgroups, Docker seccomp profile) |
| `runsc` | gVisor, `systrap` platform (default) | gVisor Sentry (Go user-space kernel) |
| `runsc-kvm` | gVisor, `kvm` platform | gVisor Sentry, syscalls trapped via VT-x |
| `kata-clh` | Kata Containers 4.4 runtime-rs + Cloud Hypervisor, virtio-fs | guest Linux 6.18 |
| `kata-qemu` | Kata + QEMU 11, virtio-fs | guest Linux 6.18 |
| `kata-dragonball` | Kata + built-in Dragonball VMM | guest Linux 6.18 |
| `firecracker` | Raw Firecracker 1.18 (no Kata), virtio-blk rootfs + scratch disk | guest Linux 6.1 |

Kata + Firecracker is not included: it requires a devmapper snapshotter for block-device rootfs. Raw Firecracker
measures the VMM itself.

## Fairness controls

- **Same userland everywhere**: the `sandbench` image (`benchmarks/image/Dockerfile`) is what every container runtime
  runs, and the Firecracker rootfs is exported from the same image (`environments/firecracker/build-rootfs.sh`).
- **Same resource envelope**: `--cpus 2 --memory 2g`; Firecracker gets 2 vCPU / 2048 MiB. Kata's static sizing adds
  `overhead_vcpus = 0.2` to the 2 requested vCPUs and rounds up, so the guest sees 3 vCPUs (Log 13: with
  `overhead_vcpus = 0` it sees 2).
- **Interleaving**: cold-start repetitions shuffle runtime order every round.
- **Repetitions**: cold start 20×, exec 30×, micro/I/O/network 5×, agent workload 2× (20 tasks each), density 2× (10 sandboxes).

## Metrics

| Suite | Definition |
| --- | --- |
| Cold start | wall time of `docker run --rm` (create → run → destroy); Firecracker: spawn → VMM exit, plus spawn → first user-space line |
| Exec | `docker exec <warm sandbox> true` |
| sysbench | `benchmarks/microbench/sysbench.c`: getpid, open+close, stat, 4 KiB read, pipe ping-pong, fork+wait, 1 MiB mmap+touch |
| fileops | create / stat / read / delete 5000 × 512 B files |
| fio | 512 MiB seq write (fsync at end), seq read after `drop_caches`, 10 s 4 KiB random read, psync engine |
| pip | fresh venv + offline install of 6 wheels |
| net | iperf3 5 s to host; 300 HTTP GETs of a 1 KiB JSON from a host server (p50/p99) |
| agent | 20 Gemini-generated programs, wall time and PASS |
| density | host `MemAvailable` drop per sandbox after launching 10 idle sandboxes concurrently |
| syscall scan | every syscall 0–459 (60 unsafe numbers skipped) invoked with invalid arguments; classify ENOSYS / EPERM / reachable |
| host syscalls | bpftrace `raw_syscalls:sys_enter` filtered to the sandbox's cgroup (Firecracker: its process), during the agent workload |
| escape lab | scripted textbook techniques under `default`, `--privileged`, `docker.sock` bind-mount; success = host flag read |

## Data corrections (transparent)

- `results/raw/perf-n2s8/superseded/` holds Firecracker records produced by two harness bugs (no loopback in the
  guest; `/tmp` on tmpfs instead of disk). They are excluded from analysis; the suites were re-run after the fix.
- `results/raw/security-n2s8-rerun/` repeats the scripted escape baseline with launch retries added; every cell
  matched the original run, confirming Kata's launch refusals are deterministic rather than transient.
- LLM identification episodes whose sandbox failed to launch (transient Kata-QEMU QMP timeouts) were re-run with
  `agent/auditor.py --only-missing`; analysis keeps the successful attempt per episode and reports all attempts.

## Known limitations

1. **Nested virtualization.** All VM-based runtimes (and gVisor-KVM) run inside a GCE VM; every VM exit is handled by
   two hypervisors. This inflates microVM boot, page-fault and I/O costs relative to bare metal.
2. **Page cache.** `drop_caches` inside a microVM guest cannot drop the host cache behind virtio-fs/virtio-blk, and
   gVisor's default root overlay (`--overlay2=root:self`) keeps writes in an upper layer backed by a file next to the
   rootfs, so its sequential-write numbers are not disk numbers. With `--overlay2=none` gVisor's seq write equals
   runc's (`results/ABLATION.md`, experiment log 13). Inside runsc `/tmp` is a tmpfs, while runc's `/tmp` is on
   overlay2; `runc-tmpfs` is the matched baseline for workloads that write `/tmp`.
3. **Firecracker without jailer.** The benchmark launches Firecracker directly (its built-in seccomp filters are on by
   default); production deployments add the jailer (chroot, namespaces, cgroups).
4. **LLM experiments** are limited by provider safety filtering (see `docs/ai-usage.md`).

## Reproduce

```bash
# local
PROJECT=<gcp-project> ./environments/gcp/create-vm.sh
gcloud compute ssh sandbox-lab -- 'git clone https://github.com/weifish0/ai-agent-sandboxing && cd ai-agent-sandboxing && sudo ./environments/setup-host.sh'
# on the VM
sudo ./run-experiments.sh perf
sudo GEMINI_API_KEY=... ./run-experiments.sh security
# anywhere
python3 results/analysis/analyze.py results/raw/<perf-run> results/raw/<security-run>
python3 slides/build_data.py && open slides/index.html
```
