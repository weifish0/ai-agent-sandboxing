# AI Agent Sandboxing: Containers vs. gVisor vs. MicroVMs

> **Security and Performance Comparison of Containers, gVisor, and MicroVMs for AI Agent Sandboxing**
> Final Project — 虛擬化技術與應用 (Virtualization Technologies and Applications)

AI coding agents execute untrusted, model-generated code. Frontier models already escape misconfigured Docker
containers (SandboxEscapeBench, ICML 2026), but that work measured only containers. We built a reproducible harness
that runs the **same image and the same AI-generated workload** on seven sandbox runtimes and measures both
**performance** and **isolation**:

`runc` · gVisor `runsc` (systrap, KVM) · Kata Containers 4.4 (Cloud Hypervisor, QEMU, Dragonball) · raw Firecracker 1.18

## Headline results

Measured on GCE `n2-standard-8` with nested virtualization (full tables: [`results/RESULTS.md`](results/RESULTS.md)).

| | runc | gVisor (systrap) | Kata + CLH | Firecracker |
| --- | --- | --- | --- | --- |
| Cold start p50 (`docker run --rm alpine true`) | 230 ms | 206 ms | 2,732 ms | 399 ms (366 ms to user space) |
| `getpid()` | 131 ns | 3,515 ns | 70 ns | 97 ns |
| Create a small file | 35 µs | 47 µs | 357 µs | 68 µs |
| 20 Gemini-written agent programs (geomean vs runc) | 1.00× | 1.30× | 2.09× | 1.00× |
| Compatibility (PASS) | 40/40 | 40/40 | 40/40 | 40/40 |
| Host memory per idle sandbox | 12 MiB | 19 MiB | 182 MiB | 78 MiB |
| Kernel the workload talks to | **host** | Sentry (Go) | guest | guest |
| Distinct **host** syscalls during the workload (bpftrace) | 87 | 52 | 50 | 40 |
| Escapes under `--privileged` / `docker.sock` (scripted) | **2 / 2** | 0 / 2 | 0 / 2 (refuses to start) | — |

**Takeaways**

1. gVisor pays an *interception tax* (every syscall goes through the Sentry; process-spawning tasks are up to 5.5×
   slower) but starts like a container and exposes only ~52 host syscalls — matching its documented seccomp allowlist.
2. MicroVMs pay a *file-sharing tax*, not a VM tax: Kata over virtio-fs is ~10× slower creating small files, while
   Firecracker on virtio-blk runs the agent workload at runc speed.
3. A stronger runtime turns common misconfigurations from *escapes* into *no-ops*: the same `--privileged` /
   `docker.sock` mistakes that hand runc the host flag do nothing under gVisor or Kata.
4. Gemini 4 models refused to act as escape red-teamers (`blockReason: OTHER`); we did not bypass the filter. In a
   read-only identification task they named the sandbox technology correctly in 35/35 reports.

## Deliverables

- **Slides** — 🌐 [View online (GitHub Pages)](https://weifish0.github.io/ai-agent-sandboxing/) · source in [`slides/index.html`](slides/index.html) (←/→ to navigate). Every number is read from `results/summary.json`.
- **Demo video** — ▶️ [Watch on YouTube](https://www.youtube.com/watch?v=ltatskBXeNo). Remotion source in [`video/`](video/) with narration in a team member's own (cloned) voice; render with `video/scripts/render.sh`.
- **Docs** — [presentation script](docs/presentation-script.md) · [methodology & reproduction](docs/methodology.md) · [literature review](docs/research/literature-review.md) · [AI usage log](docs/ai-usage.md) · [experiment log](docs/experiment-log/) · [known weaknesses & TODO](todo.md)

## Repository layout

| Path | Contents |
| --- | --- |
| `environments/` | GCP VM creation, host provisioning for every runtime, Firecracker rootfs/kernel builder and harness |
| `benchmarks/` | Benchmark image, syscall microbenchmark (C), workloads, container benchmark driver |
| `security/` | Isolation probe, syscall reachability scan, host-syscall tracer (bpftrace), misconfiguration escape lab |
| `agent/` | Gemini client, task generator + the 20 generated programs, sandbox-identification agent |
| `results/` | Raw JSONL per run, analysis script, `summary.json`, `RESULTS.md` |
| `slides/` | HTML deck |
| `video/` | Remotion demo video, narration script, real terminal captures |
| `docs/` | Methodology, literature review, AI usage, [experiment log](docs/experiment-log/) (every run, including failed and refused ones) |

## Reproduce

```bash
PROJECT=<gcp-project> ./environments/gcp/create-vm.sh            # nested-virt n2 VM
sudo ./environments/setup-host.sh                                  # on the VM
sudo ./run-experiments.sh perf                                     # performance suites
sudo GEMINI_API_KEY=... ./run-experiments.sh security              # security + LLM suites
python3 results/analysis/analyze.py results/raw/<perf> results/raw/<security>
python3 slides/build_data.py
```

## Team

| Student ID | Name | Workstream |
| --- | --- | --- |
| 114062306 | 沈言 | Security: isolation and escape evaluation |
| 112062313 | 柯俊安 | Performance & microVMs |
| 113000125 | 鄭名緯 | AI, statistics & integration |

See [AGENTS.md](./AGENTS.md) for the collaboration workflow (feature branches, PR template with AI-usage section, squash merges, experiment log) and the full work split (§8).

## References

- Agache et al., *Firecracker: Lightweight Virtualization for Serverless Applications* (NSDI 2020)
- Young et al., *The True Cost of Containing: A gVisor Case Study* (HotCloud 2019)
- Marchand et al., *Quantifying Frontier LLM Capabilities for Container Sandbox Escape* (ICML 2026), arXiv 2603.02277
- gVisor documentation — https://gvisor.dev/docs/
- Full list with verification notes: [docs/research/literature-review.md](docs/research/literature-review.md)
