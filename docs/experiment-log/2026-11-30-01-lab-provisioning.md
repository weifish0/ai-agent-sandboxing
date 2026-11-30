# Lab provisioning & runtime bring-up

| | |
| --- | --- |
| Date / time (UTC) | 2026-11-30 06:49–07:43 |
| Run by | Claude Opus 5.5 (Claude Code), with a human approving GCP login and credits |
| Status | done |
| Host | GCE `n2-standard-8`, `asia-east1-b`, nested virtualization: `sandbox-lab` (host A) and `sandbox-lab-2` (host B) |
| Code | `environments/gcp/create-vm.sh`, `environments/setup-host.sh` (final state in `a6ea41c`) |
| Raw data | `results/raw/perf-n2s8/host.json`, `results/raw/security-n2s8/host.json` |

## Goal
Get one reproducible host on which every runtime under test boots from the same Docker CLI.

## Procedure
- `gcloud` used a dedicated configuration (`sandbox-lab`), so the user's default account and project were never touched.
- `PROJECT=... ./environments/gcp/create-vm.sh` created `sandbox-lab` at 06:51.
- `sudo ./environments/setup-host.sh` installed Docker 29.10.1, gVisor release-20261123.2, Kata 4.4.0 (runtime-rs),
  Cloud Hypervisor v54.1, QEMU 11.1.3, and Firecracker v1.18.0.
- Smoke test: `docker run --rm --runtime <rt> alpine:3.20 uname -r` for every runtime.
- Host B was created at 07:32 from the same scripts, unmodified, so security tooling never shares a host with timing runs.

## Results
| Runtime | First smoke test | Final |
| --- | --- | --- |
| runc | `7.0.0-1018-gcp` | ok |
| runsc / runsc-kvm | `4.19.0-gvisor` | ok |
| kata-clh / kata-qemu | shim wrapper not found (exit 127) | ok after fix: guest `6.18.62`; DMI shows Cloud Hypervisor or QEMU |
| kata-dragonball | `invalid KATA_CONF_FILE` | ok after fix |
| kata-fc | `/opt/kata/bin/firecracker` missing; needs a devmapper snapshotter | **excluded** |

Kata reliability check with the final flags (`--cpus 2 --memory 2g`): 5/5 launches for each of clh, qemu, and
dragonball. In every case the guest sees `nproc=3`.

## Problems & changes after seeing data
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| Kata shims rejected `KATA_CONF_FILE` wrapper scripts: "only shipped Kata configuration files are accepted" | runtime-rs only loads its shipped config paths | Select the hypervisor with the Docker `daemon.json` runtime option `ConfigPath` | all Kata runtimes |
| `docker run --runtime kata-clh --cpus 2` (without `--memory`) failed to start the sandbox | Kata static sandbox sizing | Every runtime uses `--cpus 2 --memory 2g` | all runtimes |
| Kata guest sees 3 vCPUs, not 2 | `default_vcpus = 1` is added on top of the container limit (Kata's documented model) | Kept, and documented in `docs/methodology.md`; listed as a fairness issue in `todo.md` | Kata only |

## Decision / follow-ups
- Kata + Firecracker is excluded; raw Firecracker is benchmarked by its own harness instead (entry 03).
- At 08:42 both VMs were **stopped (not deleted)**. Their disks still incur charges until they are deleted.
