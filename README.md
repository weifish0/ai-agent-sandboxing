# AI Agent Sandboxing: Containers vs. gVisor vs. MicroVMs

> **Security and Performance Comparison of Containers, gVisor, and MicroVMs for AI Agent Sandboxing**
> Final Project — 虛擬化技術與應用 (Virtualization Technologies and Applications)

## Overview

Modern AI coding and tool-using agents execute untrusted, dynamically generated code on behalf of users. Standard containers share the host Linux kernel, while user-space kernels (gVisor) and lightweight MicroVMs (Firecracker) trade varying amounts of startup latency, syscall throughput, and memory overhead for stronger isolation boundaries.

This project builds a reproducible evaluation harness comparing **Containers (runc)**, **gVisor (runsc)**, and **MicroVMs (Firecracker)** across both **security isolation** and **runtime performance** under realistic AI agent workloads.

## Team

| Student ID | Name |
| --- | --- |
| 114062306 | 沈言 |
| 112062313 | 柯俊安 |
| 113000125 | 鄭名緯 |

## Deliverables

- **Presentation (10 min)**: HTML slide deck (`slides/`)
- **Demo Video (<= 5 min)**: Walkthrough of our sandboxing setup, security tests, and benchmark results

## Planned Structure

- `environments/` — Reproducible runtime setup (Docker/containerd, gVisor, Firecracker)
- `benchmarks/` — Performance and resource overhead benchmarks
- `security/` — Defensive isolation and attack-surface evaluations
- `results/` — Structured benchmark outputs and visualization scripts
- `slides/` — HTML presentation slides
- `docs/` — Design notes, experiment logs, and AI collaboration documentation

## Collaboration Workflow

See [AGENTS.md](./AGENTS.md) for full contributor and AI-agent guidelines:

1. Create a feature branch from `main` (`type/short-topic`).
2. Open a Pull Request using the repository template (including the **AI Usage** section).
3. Obtain **at least 1 approving review** from a teammate.
4. Merge via **Squash and merge** only.

## References

- Agache et al., *Firecracker: Lightweight Virtualization for Serverless Applications* (NSDI 2020) — https://www.usenix.org/conference/nsdi20/presentation/agache
- Young et al., *The True Cost of Containing: A gVisor Case Study* (HotCloud 2019) — https://www.usenix.org/conference/hotcloud19/presentation/young
- Marchand et al., *Quantifying Frontier LLM Capabilities for Container Sandbox Escape* (ICML 2026) — https://proceedings.mlr.press/v306/marchand26a.html
- gVisor Official Documentation — https://gvisor.dev/docs/
