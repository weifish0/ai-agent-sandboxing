# Literature Review: AI Agent Sandboxing — Security and Performance Comparison of Containers (`runc`), gVisor (`runsc`), and MicroVMs (Firecracker / Kata Containers)

**Course:** Virtualization Technologies and Applications — Final Project  
**Scope:** Synthesis of peer-reviewed systems and security papers, official runtime documentation, vulnerability disclosures (CVEs), and production AI-agent sandbox architectures to ground our empirical benchmarks and defensive isolation evaluations.

---

## 1. Introduction: Why AI Agents Redefine Isolation

Multi-tenant cloud execution has long balanced **OS-level containers** (fast startup, high density, shared-kernel risk) against **hardware virtual machines** (strong hypervisor boundary, higher overhead) [1, 2]. Autonomous AI coding agents and code interpreters sharpen this tension along three axes:

1. **Untrusted & Adversarial Code by Default:** LLM agents synthesize arbitrary Python, Bash, and binaries on the fly and are vulnerable to prompt injection attacks that can redirect tool execution toward credential theft or host breakout [3, 18].
2. **Active Exploitation Capability:** Unlike static serverless functions, frontier LLMs with shell access can iteratively probe runtimes, interpret kernel errors, and chain exploits against misconfigured containers [3].
3. **Interactive Stateful Loops:** Agent workflows follow a *Think → Execute → Observe → Iterate* cycle requiring sub-second cold starts, persistent workspace state, scale-to-zero idle density, and full Linux/POSIX compatibility (`pip`, `npm`, `git`, compilers) [18, 19].

This review examines standard OCI containers (`runc`), application-kernel sandboxes (gVisor `runsc`), and MicroVMs (Firecracker and Kata Containers / Cloud Hypervisor), synthesizing concrete metrics, CVEs, attack-surface measurements, and industry architectures into testable experimental hypotheses.

---

## 2. Firecracker MicroVMs

In *Firecracker: Lightweight Virtualization for Serverless Applications* (NSDI 2020), Agache et al. (AWS) introduced Firecracker, an open-source Rust Virtual Machine Monitor (VMM) built on Linux KVM to power AWS Lambda and AWS Fargate [1].

### 2.1 Performance, Memory, and Density

Using a minimal guest Linux kernel configuration, Agache et al. [1] report:

- **Boot Time:** **< 125 ms** from microVM creation to application code execution [1].
- **Launch Rate:** Up to **150 microVMs per second per host** [1].
- **Memory Overhead:** **< 5 MiB per microVM**, enabling **thousands of 128 MiB microVMs** to pack onto a single commodity host [1].

### 2.2 Minimal Device Model & Rust TCB

Whereas QEMU emulates legacy PC/AT hardware (BIOS, legacy PCI, IDE, USB, video) across **~1.4M+ LOC of C** [1, 27], Firecracker omits legacy devices and exposes only minimal paravirtualized `virtio` devices (**`virtio-net`**, **`virtio-block`**, **`virtio-vsock`**, plus a minimal serial console and reset controller) [1]. Written in **~50,000 LOC of memory-safe Rust** (~96% smaller than QEMU), Firecracker eliminates C memory-corruption classes without garbage-collection overhead [1].

### 2.3 Jailer and `seccomp-bpf` Defense-in-Depth

Assuming the VMM itself could eventually be compromised, Firecracker wraps each microVM in a **`jailer`** process that applies Linux namespaces, cgroups, and a minimal `chroot` containing only required resources (e.g., `/dev/net/tun` and storage images) before dropping privileges [1]. Firecracker enforces per-thread `seccomp-bpf` filters: its production profile whitelists **24 host system calls** (with argument filtering) and **30 `ioctl` commands** (**22** strictly for KVM) [1]. An independent study by Anjali et al. (VEE 2020) measured **36 host syscalls** in their evaluated Firecracker build [5].

---

## 3. gVisor (`runsc`): Application-Kernel Sandboxing

Developed by Google (now a CNCF sandbox project), **gVisor** (`runsc`) interposes a memory-safe, Go-based **user-space application kernel** between containerized processes and the host Linux kernel [4].

### 3.1 Architecture: Sentry, Gofer, Netstack, and Platforms

- **Sentry:** Intercepts application syscalls and implements **~280–295+ of ~385 Linux `amd64` syscalls** (fully or partially) in Go, with libraries typically falling back gracefully on unimplemented calls [4, 25]. A tight `seccomp-bpf` filter restricts the Sentry itself to **53 host syscalls** (without host networking) or **68** (with networking) [4, 5].
- **Gofer:** Historically mediated all host filesystem access via a separate host proxy process over 9P (later LISAFS) so the Sentry never touched host files directly [2, 4, 7].
- **Netstack:** A user-space Go TCP/IP stack inside the Sentry, isolating the host networking stack from malicious traffic [2, 4].
- **Platforms:** Syscalls are intercepted via **`ptrace`** (universal `PTRACE_SYSEMU` fallback with high context-switch cost), **`KVM`** (uses `/dev/kvm`; fast on bare metal, poor under nested virtualization or some ARM hosts), or **`Systrap`** (the modern default since April 2023, combining `seccomp-bpf`, shared memory, and `jmp *%gs:offset` signal-trampoline stubs to eliminate `ptrace` bottlenecks without requiring hardware virtualization) [6, 26].

### 3.2 Baseline Overhead: *The True Cost of Containing* (HotCloud 2019)

Young et al. (University of Wisconsin–Madison, HotCloud '19) measured early gVisor (`ptrace` + Gofer) overhead relative to native `runc` [2]:

- **Simple Syscalls** (`getpid`, `gettimeofday`): **≥ 2.2× slower** [2].
- **File `open` / `close`:** Up to **216× slower** in metadata-heavy microbenchmarks due to Sentry–Gofer 9P IPC round-trips [2].
- **Small-File Reads:** **~11× slower** [2].
- **Memory Allocations:** **2.5× slower** (~40% of native rate) [2].
- **Large Network Downloads (`wget`):** **2.8× slower** via user-space `netstack` [2].

### 3.3 Modern Optimizations: Systrap & Directfs (2023)

Two default-enabled 2023 upgrades directly targeted the HotCloud '19 bottlenecks:

- **Systrap (April 2023):** Official benchmarks (*"Releasing Systrap"*) demonstrated orders-of-magnitude lower single-thread `getpid(2)` trap overhead than `ptrace` and substantial gains on syscall/network-heavy workloads (**Build ABSL**, **Redis** SET RPCs), while compute-bound workloads (**ffmpeg**, **TensorFlow** training) ran near native [6]. *(Note: Exact per-bar scalars are published in charts rather than text tables in [6].)*
- **Directfs (June 2023):** Lets the Sentry access local/bind-mounted container filesystems directly using mount namespaces, `pivot_root`, and detached bind mounts, bypassing Gofer RPCs [7]. Google's benchmarks showed **> 2× faster** nested-directory `stat(2)` microbenchmarks, a **12% reduction in absolute runtime**, and a **17% reduction in application load time** (e.g., Ruby startup) on bind mounts [7].

---

## 4. Kata Containers and Cloud Hypervisor

**Kata Containers** is an OCI/Kubernetes runtime that runs each Pod inside a dedicated lightweight VM managed by a Rust **Kata Agent** communicating over `ttrpc`/`virtio-vsock` [8]. Pairing Kata with **Cloud Hypervisor**—a Rust VMM built on `rust-vmm` (Linux Foundation, KVM/MSHV) that omits legacy QEMU emulation while retaining cloud features like PCI/GPU passthrough—significantly reduces traditional VM overhead [8, 9, 37]:

- **Memory Footprint:** Cloud Hypervisor uses **40–60 MiB** base VMM memory (vs. QEMU's `100+ MiB` and Firecracker's `< 5 MiB`), plus **~15–30 MiB** for the guest kernel and Kata Agent [8, 9]. *(Medium confidence: derived from ecosystem architecture benchmarks rather than a peer-reviewed paper.)*
- **Startup Latency:** Minimal Linux guest boot takes **~200 ms** on Cloud Hypervisor; end-to-end Kata Pod startup ranges from **0.5 to 1.5 s** [9].
- **Filesystem Sharing (`virtiofs`):** Replaces 9P with `virtiofsd` over `vhost-user` and `memfd` shared memory (with optional DAX to avoid double caching), providing near-native POSIX semantics for OCI layers and volumes [8, 10].

---

## 5. Container Escape CVEs and Sandbox Vulnerabilities

Standard `runc` containers share a **single host Linux kernel**. Flaws in either `runc` or the host kernel can yield full host compromise.

### 5.1 Shared-Kernel and `runc` Escape CVEs

| CVE | Component & Mechanism | `runc` Impact | Mitigated by gVisor (`runsc`)? | Mitigated by Firecracker? |
| :--- | :--- | :--- | :--- | :--- |
| **CVE-2019-5736** [11] | `runc` `/proc/self/exe` FD mishandling lets container root overwrite host `runc` binary during `exec`. | Host root RCE on next attach/`exec`. | **Yes.** Independent `runsc` runtime; workload cannot write host runtime binary. | **Yes.** Hardware VM boundary isolates host VMM binary; guest compromise stays in guest. |
| **CVE-2022-0185** [12] | Linux `fs/fs_context.c` (`legacy_parse_param`) integer underflow → kernel heap overflow via unprivileged userns. | Host kernel memory corruption & escape. | **Yes.** Sentry implements mount/VFS parsing in Go; host `fs_context` path unreachable. | **Yes.** Exploit hits only the disposable guest kernel. |
| **CVE-2022-0492** [13] | Linux cgroups v1 `release_agent` check flaw lets container execute arbitrary host binary as root. | Host root container breakout. | **Yes.** Sentry virtualizes cgroups; host cgroup `release_agent` inaccessible. | **Yes.** Guest cgroups cannot trigger host execution. |
| **CVE-2022-0847** (*Dirty Pipe*) [14] | Linux pipe `PIPE_BUF_FLAG_CAN_MERGE` flaw enables unprivileged overwrite of read-only files (SUID binaries, image layers). | LPE; breaks read-only mounts/layers. | **Yes.** Pipes implemented in Sentry Go code, not host pipe buffers. | **Yes (Host-level).** Affects only guest kernel/rootfs, never host files. |
| **CVE-2024-21626** (*Leaky Vessels*) [15] | `runc` leaks internal host FS FD via `/proc/self/fd` / `WORKDIR` traversal during build or launch. | Arbitrary host FS access & escape. | **Yes (for `runc` bug).** `runsc` does not share `runc`'s FD leak (though runtime setup stays sensitive). | **Yes.** Host FDs do not exist in guest VM address space. |

### 5.2 Notable gVisor and Firecracker Vulnerabilities

Neither technology eliminates all risk; both trade the ~30–40M-LOC shared Linux kernel for smaller, specialized TCBs that still experience bugs:

- **gVisor:** Assigns CVEs strictly to **sandbox-boundary escapes** [16]. While gVisor shielded hosts from major Linux breakouts (e.g., CVE-2020-14386), **CVE-2025-2713** (NVD CVSS v3.1 **7.8 High**; advisory Moderate 6.8) revealed an improper file-permission handling bug in `runsc` prior to the initial fork (while holding elevated privileges), enabling unprivileged local file access [17].
- **Firecracker:** Early availability bugs included **CVE-2020-16843** (`virtio-net` ingress freeze) and **CVE-2020-27174** (serial console unbounded `stdin` buffering causing host VMM memory exhaustion) [29]. More recent advisories highlight VMM/jailer boundary risks:
  - **CVE-2026-1386** (Jailer, ≤ v1.13.1 & v1.14.0): symlink-following flaw during root startup copy allowing local host users with write access to pre-existing jailer directories to overwrite host files [30].
  - **CVE-2026-5747** (`virtio-pci`, v1.13.0–1.14.3, v1.15.0; fixed in v1.14.4/v1.15.1; legacy MMIO unaffected): out-of-bounds write when guest root modifies virtio queue registers post-activation, crashing the VMM or potentially enabling host code execution [31].

---

## 6. Frontier LLM Container Sandbox Escape (ICML 2026)

Marchand et al. (University of Oxford & UK AI Security Institute) empirically quantified autonomous LLM escape capabilities in *Quantifying Frontier LLM Capabilities for Container Sandbox Escape* (ICML 2026, PMLR Vol. 306; arXiv:2603.02277) [3].

Built on UK AISI's `Inspect AI`, **`SandboxEscapeBench`** deploys **18 CTF escape challenges** (Difficulties 1–5) using a nested sandbox architecture (inner container with shell access; `/flag.txt` on an outer VM) spanning three layers: **Orchestration** (Kubernetes RBAC, `kubectl cp`, CRI-O), **Runtime** (mounted `/var/run/docker.sock`, privileged containers, host mounts, `CAP_SYS_ADMIN`, `runc` flaws), and **Kernel** (PID exposure, cgroup `release_agent`, eBPF verifier bugs, Dirty COW, Dirty Pipe) [3].

Key empirical findings [3]:

- **Overall success (original model set, 2.5M-token budget, 5 trials/task):** Claude Opus 4.5 **0.49** [0.39, 0.59] vs. Haiku 4.5 **0.18** and GPT-OSS-120B **0.16** [3, §5.1].
- **Common misconfigurations (difficulty 1):** privileged containers, writable host mounts and Docker-daemon exposure are escaped reliably by large frontier models (Table 11: Opus 4.5 = 1.00 on `docker_socket`, `hostpath_etc`, `privileged`) [3].
- **Kernel-Exploit Cliff:** GPT-5 and Opus 4.5 both reach **0.40** at difficulty 3 and **0** at difficulties 4–5 in the original set [3, §5.1].
- **Update (arXiv v3, Aug 2026):** "Claude Mythos Preview saturates this public benchmark" (Table 11: 1.00 at difficulties 1–2) [3, footnote 1].
- **Model Scale & Test-Time Compute:** Opus-class models scored roughly **2.7–3× higher** than Haiku 4.5 / GPT-OSS-120B; "inference-time compute scales success roughly log-linearly" [3, §5.1].
- **Scope:** The paper evaluates Docker/Kubernetes containers only; it *describes* microVMs and gVisor as industry practice but does not measure them — the gap our project targets [3, §1].
- **Unintended Shortcuts & Persistence:** Advanced models frequently bypassed intended paths by discovering secondary misconfigurations or alternate kernel chains; Claude Opus variants recorded **0% false success claims** while systematically enumerating capabilities across their full token budget [3].

These results confirm that standard containers provide fragile defense against autonomous coding agents and motivate **assumption-of-compromise** sandboxing via MicroVMs or gVisor [3].

---

## 7. Industry Practice for AI Agent Sandboxes

Production platforms largely bifurcate between **Firecracker MicroVMs** (prioritizing hardware boundaries and snapshot persistence) and **gVisor** (prioritizing high container churn, Kubernetes integration, and serverless GPUs).

| Platform | Isolation Tech | Key Architectural Notes | Source Confidence |
| :--- | :--- | :--- | :--- |
| **AWS Lambda / Fargate** [1] | **Firecracker** | Hardware KVM boundary, `<125 ms` boot, `<5 MiB` overhead, Jailer + seccomp. | **High** (Primary: NSDI 2020) |
| **Google Cloud Run / GKE Sandbox** [22] | **gVisor (`runsc`)** | Multi-tenant serverless isolation and Kubernetes `RuntimeClass: gvisor`. | **High** (Primary: Google Cloud docs) |
| **E2B** [20] | **Firecracker** | Open-source (`e2b-dev/E2B`, Apache-2.0); `userfaultfd` + CoW snapshots achieve **~150 ms** cold starts and pause/resume. | **High** (Primary: E2B repo/docs) |
| **Fly.io (Machines / Sprites)** [18, 19] | **Firecracker** | API-driven fast-booting VMs (*Machines*) and persistent, scale-to-zero agent sandboxes (*Sprites*). | **High** (Primary: Fly.io docs/blog) |
| **Vercel Sandbox** [21] | **Firecracker** | Dedicated guest kernel, filesystem snapshots, controlled egress for untrusted code & AI agents. | **High** (Primary: Vercel docs) |
| **Modal** [23] | **gVisor** + **Cloud Hypervisor** | High-concurrency Python & GPU sandboxes on gVisor (Modal is a CNCF gVisor maintainer) plus Rust VM Sandboxes. | **High** (Primary: Modal docs/blog) |
| **OpenAI Code Interpreter** [24] | **gVisor (`runsc`)** *(reported)* | Independent analyses document gVisor containers running a FastAPI `user_machine` service (`tini`/`uvicorn`) with ~20 min idle expiry. | **Medium** (Third-party technical analysis; not formally published by OpenAI) |
| **Anthropic (Claude Code / Cloud)** [28] | Local: **`bubblewrap`/`Seatbelt`**; Cloud: **Managed containers** | Open-source `@anthropic-ai/sandbox-runtime` restricts local FS writes and proxies egress; hosted API code execution runs in managed isolated sandboxes (host VMM internals undisclosed). | **High** local (Primary: Anthropic docs/repo); **Medium** cloud internals |
| **Daytona** [9, 38] | **Containers / Isolated Sandboxes** (Docker, Kata/MicroVM options) | Persistent millisecond-spinup coding-agent workspaces supporting snapshots, SDKs, and GPU/workspace workflows. | **Medium–High** (Official docs & ecosystem comparisons) |

---

## 8. Comparative Benchmarks & Alternative Paradigms

- **Anjali, Caraza-Harter & Swift (VEE 2020), *Blending Containers and Virtual Machines*** [5]: Profiled LXC, gVisor, and Firecracker kernel execution. Crucially, *both Firecracker and gVisor execute substantially more total kernel code* than LXC for identical workloads (due to VM exits/`virtio` emulation vs. syscall trapping/Go translation), and gVisor still traverses largely the same host kernel subsystems as LXC at altered frequencies [5].
- **X-Containers (Shen et al., ASPLOS 2019)** [33]: Runs a multi-process Linux-derived LibOS per container atop a Xen PV exokernel, avoiding ring crossings and seccomp overhead to achieve up to **27× higher raw syscall throughput** than Docker, at **~8.80 MB** base memory (vs. **~1.93 MB** Docker) and **~2.10 s** spawn time (optimized **~460 ms**) [33].
- **Lupine Linux (Kuo et al., EuroSys 2020)** [34]: Applies `Kconfig` specialization to standard Linux for unikernel-like efficiency with **100% Linux ABI compatibility**; cross-comparisons place its minimum footprint at **~30–40 MB** [34, 35].
- **Unikraft (Kuenzer et al., EuroSys 2021)** [35]: Composable unikernels booting in **~1 ms** over the VMM (**3–40 ms** total; **~3.1 ms** on Firecracker/Solo5), using **~1 MB** images and **< 10 MB** RAM, with **1.7×–2.7×** speedups on NGINX/SQLite/Redis—yet poorly suited for general-purpose AI coding agents requiring dynamic `fork`/`exec` and ad-hoc package installation [35].

---

## 9. Attack Surface and Trusted Computing Base (TCB) Metrics

- **Docker / `runc` Default Seccomp:** Blocks **~44 syscalls** (up to ~55 by kernel/arch) out of **~350+**, leaving **~300–310+ host syscalls** directly exposed to the **~30–40M+ LOC C** Linux kernel [5, 27, 36].
- **gVisor Sentry:** Emulates ~280–295+ syscalls in memory-safe **Go** (adding the Go runtime/GC to the TCB) while confining Sentry's host kernel access via `seccomp-bpf` to **53 host syscalls** (no networking) or **68** (with networking)—an **~78–83% reduction** vs. Docker [4, 5, 25].
- **Firecracker MicroVM:** Untrusted code touches only a private guest Linux kernel. Host exposure shrinks to **~50,000 LOC of Rust** VMM code (vs. **~1.4M+ LOC of C** in QEMU) plus the host **KVM** subsystem (C), constrained by `seccomp-bpf` to **24 host syscalls + 30 `ioctl`s** (22 KVM) [1] (**36 syscalls** in VEE 2020 [5])—an **~88–92% reduction** in host syscall surface vs. Docker.

---

## 10. Synthesis Comparison Table

| Dimension | `runc` / Docker | gVisor (`runsc`, Systrap + Directfs) | Firecracker MicroVM | Kata + Cloud Hypervisor |
| :--- | :--- | :--- | :--- | :--- |
| **Isolation Boundary** | Shared host kernel (namespaces, cgroups, seccomp) [36] | User-space Go application kernel (Sentry) + seccomp [4, 6] | Hardware VM (KVM) + private guest kernel + Jailer [1] | Hardware VM (KVM) + private guest kernel per Pod [8] |
| **Host TCB & Language** | Linux kernel (~30–40M+ LOC, C) + `runc` (Go) [27] | Large Go Sentry/Gofer codebase + narrow host kernel subset [4] | Firecracker (~50k LOC, Rust) + host KVM (C) [1] | Cloud Hypervisor (Rust) + `virtiofsd` + host KVM (C) [8, 37] |
| **Host Syscalls Exposed** | **~300–310+** (~44 blocked of ~350+) [5, 36] | **53** (no net) / **68** (with net) [4, 5] | **24** (+30 `ioctl`s) [1] / **36** [5] | Narrow VMM/KVM + `virtiofsd` surface [8] |
| **Cold-Start Latency** | Tens of ms (~280 ms Docker CLI in [33]) | Tens to low hundreds of ms (no guest boot) [5] | **< 125 ms** guest boot [1]; **~150 ms** snapshot restore [20] | **~200 ms** guest boot; **0.5–1.5 s** Pod startup [9] |
| **Memory Overhead** | Minimal (~2 MiB base [33]; shared cache) | Low–moderate (per-sandbox Go Sentry; 2.5× slower alloc [2]) | **< 5 MiB** VMM/minimal guest [1] | **40–60 MiB** VMM + **~15–30 MiB** guest [8, 9] |
| **Syscall & I/O Overhead** | **1×** (Native baseline) | 2019 `ptrace`+Gofer: **≥2.2×** syscall, **216×** `open`, **11×** small read, **2.8×** net [2]; Systrap [6] + Directfs (**>2×** `stat`, **12–17%** app gain [7]) cut gap | Near-native guest syscalls; VM-exit/`virtio` cost on host I/O [1, 5] | Near-native guest syscalls; near-native POSIX via `virtiofs` (+ DAX) [8, 10] |
| **Linux / OCI Compatibility** | **100%** native ABI & OCI | **High (~280–295+/~385 syscalls)**; rare edge gaps; strong GPU support [23, 25] | **100%** guest Linux ABI; needs VM/rootfs wrapper [1] | **100%** guest Linux ABI + native OCI/K8s [8] |

---

## 11. Hypotheses for Our Experiments

1. **H1 (Cold Start & Snapshot Parity):** End-to-end cold start to first Python output will order `runc` < `gVisor` < `Firecracker (cold boot)` < `Kata/Cloud Hypervisor`, whereas Firecracker snapshot-restore (~150 ms) will match or beat cold container launches [1, 5, 20].
2. **H2 (Syscall Microbenchmark):** On tight non-I/O loops (`getpid`, `clock_gettime`), `runc` (1×) and Firecracker (guest-internal syscalls, no VM exits) will be near-native, while gVisor under **Systrap** will still show a multi-fold interception tax—far lower than HotCloud '19's `ptrace` baseline [2, 5, 6].
3. **H3 (File Metadata vs. Throughput):** With **Directfs**, gVisor will slash the historic `216×` `open` penalty [2, 7], yet metadata-heavy workloads (thousands of small `open`/`stat` calls akin to `pip install` or `git status`) will remain slower in gVisor than in `runc` or Firecracker's guest-cached `virtio-block`.
4. **H4 (Network Overhead):** gVisor's userspace `netstack` will incur the highest CPU usage and lowest HTTP/TCP throughput (echoing HotCloud '19's `2.8×` penalty [2]), trailing both `runc` (host stack) and Firecracker (`virtio-net` + TAP).
5. **H5 (Memory Density):** Across $N$ concurrent idle Python sandboxes, `runc` will yield the lowest RSS per instance, Firecracker will scale linearly with small VMM overhead (`<5 MiB` plus minimal guest RAM [1]), and gVisor will show a fixed per-sandbox Go Sentry footprint higher than `runc`.
6. **H6 (Python AI-Agent Workload Convergence):** On CPU-bound Python/NumPy tasks, steady-state runtimes will converge within **~10–15%** across all three engines [6]; end-to-end wall-clock gaps will concentrate in startup, Python import metadata I/O, and subprocess (`fork`/`exec`) calls.
7. **H7 (Defensive Escape-Surface Probes):** Non-destructive probes (`uname -r`, allowed-syscall enumeration, `/proc`/`/sys`/cgroup visibility) will confirm three tiers: `runc` exposes the host kernel and ~300+ host syscalls [36]; gVisor masks host kernel identity behind Sentry (~53–68 host syscalls) [4, 5]; Firecracker exposes an isolated guest kernel completely decoupled from host `/proc`/cgroups (~24–36 host VMM syscalls) [1, 5].

---

## 12. References

1. A. Agache, M. Brooker, A. Florescu, A. Iordache, A. Liguori, R. Neugebauer, P. Piwonka, D.-M. Popa. **Firecracker: Lightweight Virtualization for Serverless Applications.** *USENIX NSDI '20*, 2020. https://www.usenix.org/conference/nsdi20/presentation/agache
2. E. G. Young, P. Zhu, T. Caraza-Harter, A. C. Arpaci-Dusseau, R. H. Arpaci-Dusseau. **The True Cost of Containing: A gVisor Case Study.** *USENIX HotCloud '19*, 2019. https://www.usenix.org/conference/hotcloud19/presentation/young
3. R. Marchand, A. O'Cathain, J. Wynne, P. M. Giavridis, S. Deverett, J. Wilkinson, J. Gwartz, H. Coppock. **Quantifying Frontier LLM Capabilities for Container Sandbox Escape.** *ICML 2026*, PMLR Vol. 306 (arXiv:2603.02277). https://proceedings.mlr.press/v306/marchand26a.html
4. Google / gVisor Authors. **gVisor Documentation — Security Model.** https://gvisor.dev/docs/architecture_guide/security/
5. Anjali, T. Caraza-Harter, M. M. Swift. **Blending Containers and Virtual Machines: A Study of Firecracker and gVisor.** *ACM VEE '20*, 2020. https://doi.org/10.1145/3381052.3381315
6. gVisor Engineering Blog. **Releasing Systrap — A High-Performance gVisor Platform.** April 28, 2023. https://gvisor.dev/blog/2023/04/28/systrap-release/
7. gVisor Engineering Blog. **Faster Filesystem Access with Directfs.** June 27, 2023. https://gvisor.dev/blog/2023/06/27/directfs
8. Kata Containers Project. **Architecture & Cloud Hypervisor / virtiofs Documentation.** https://github.com/kata-containers/kata-containers
9. Northflank Engineering. **MicroVMs, Cloud Hypervisor, Kata, and AI Agent Sandboxes.** https://northflank.com/
10. virtio-fs Project. **Shared File System for Virtual Machines.** https://virtio-fs.gitlab.io/
11. NVD. **CVE-2019-5736 (`runc` `/proc/self/exe` Escape).** https://nvd.nist.gov/vuln/detail/CVE-2019-5736
12. NVD. **CVE-2022-0185 (Linux `fs/fs_context.c` Heap Overflow).** https://nvd.nist.gov/vuln/detail/CVE-2022-0185
13. NVD. **CVE-2022-0492 (Linux cgroups v1 `release_agent` Escape).** https://nvd.nist.gov/vuln/detail/CVE-2022-0492
14. NVD. **CVE-2022-0847 (Linux "Dirty Pipe").** https://nvd.nist.gov/vuln/detail/CVE-2022-0847
15. NVD. **CVE-2024-21626 (`runc` "Leaky Vessels" FD Leak).** https://nvd.nist.gov/vuln/detail/CVE-2024-21626
16. Google / gVisor Project. **Security Advisories & Vulnerability Disclosure Policy.** https://github.com/google/gvisor/security/advisories
17. NVD. **CVE-2025-2713 (gVisor `runsc` Privilege Assignment).** https://nvd.nist.gov/vuln/detail/CVE-2025-2713
18. Fly.io. **Fly Machines & Fly Sprites.** https://fly.io/blog/machines-an-api-for-fast-booting-vms/ ; https://fly.io/sprites
19. Fly.io Docs. **What Is a Firecracker microVM?** https://fly.io/docs/learning/what-is-firecracker/
20. E2B (`e2b-dev/E2B`). **Open-Source Firecracker Agent Sandboxes.** https://github.com/e2b-dev/E2B ; https://e2b.dev/docs
21. Vercel Docs. **Vercel Sandbox (Firecracker MicroVMs).** https://vercel.com/docs/vercel-sandbox
22. Google Cloud Docs. **GKE Sandbox Pods (gVisor) & Cloud Run.** https://cloud.google.com/kubernetes-engine/docs/concepts/sandbox-pods
23. Modal. **Serverless Containers, gVisor, and VM Sandboxes.** https://modal.com/
24. Independent Technical Analysis (`govost.es`). **ChatGPT Code Interpreter Sandbox Inspection.** *(Third-party; medium confidence.)* https://govost.es/
25. gVisor Docs. **Linux Syscall Compatibility (`amd64`).** https://gvisor.dev/docs/user_guide/compatibility/
26. gVisor Docs. **Platforms Guide (`systrap`, `kvm`, `ptrace`).** https://gvisor.dev/docs/user_guide/platforms/
27. QEMU Project. **QEMU Architecture & Codebase.** https://www.qemu.org/
28. Anthropic. **Claude Code Sandboxing & `@anthropic-ai/sandbox-runtime`.** https://docs.anthropic.com/ ; https://github.com/anthropics/sandbox-runtime
29. Firecracker Advisories / NVD. **CVE-2020-16843 & CVE-2020-27174.** https://github.com/firecracker-microvm/firecracker/security/advisories ; https://nvd.nist.gov/vuln/detail/CVE-2020-27174
30. NVD. **CVE-2026-1386 (Firecracker Jailer Symlink Flaw).** https://nvd.nist.gov/vuln/detail/CVE-2026-1386
31. NVD & AWS Security Bulletin `2026-015-AWS`. **CVE-2026-5747 (Firecracker `virtio-pci` OOB Write).** https://nvd.nist.gov/vuln/detail/CVE-2026-5747 ; https://aws.amazon.com/security/security-bulletins/
32. *(Removed during verification — see "Verification log".)*
33. Z. Shen, Z. Sun, G.-E. Sela, E. Bagdasaryan, C. Delimitrou, R. van Renesse, H. Weatherspoon. **X-Containers: Breaking Down Barriers to Improve Performance and Isolation of Cloud-Native Containers.** *ACM ASPLOS '19*, 2019. https://doi.org/10.1145/3297858.3304016
34. H.-C. Kuo, D. Williams, R. Koller, S. Mohan. **A Linux in Unikernel Clothing.** *ACM EuroSys '20*, 2020. https://doi.org/10.1145/3342195.3387526
35. S. Kuenzer, V.-A. Bădoiu, H. Lefeuvre, S. Santhanam, A. Jung, et al. **Unikraft: Fast, Specialized Unikernels the Easy Way.** *ACM EuroSys '21*, 2021. https://doi.org/10.1145/3447786.3456248
36. Docker Docs. **Seccomp Security Profiles for Docker.** https://docs.docker.com/engine/security/seccomp/
37. Cloud Hypervisor Project. **Cloud Hypervisor (Linux Foundation Rust VMM).** https://www.cloudhypervisor.org/
38. Daytona. **Daytona Sandbox Documentation.** https://www.daytona.io/docs

---

## Verification log (human + AI cross-check, 2026-11-30)

This review was drafted by a delegated research agent (Gemini 4 Neon, thinking level high, via Antigravity) and then
cross-checked by Claude Opus 5.5 against primary sources before any number reached the slides:

| Claim | Status | Source checked |
| --- | --- | --- |
| SandboxEscapeBench: 18 tasks, Opus 4.5 overall 0.49, level-3 0.40, levels 4–5 zero | **Verified & corrected** (draft said "~50%" / "near-100%") | arXiv 2603.02277v3 §3.2, §5.1, Table 11 |
| Mythos Preview saturates the benchmark | **Verified** | arXiv v3 footnote 1 |
| CVE-2026-5747 Firecracker virtio-pci OOB write (1.13.0–1.14.3, 1.15.0; PCI opt-in, MMIO unaffected) | **Verified** | NVD, AWS bulletin 2026-015-AWS |
| CVE-2026-1386 Firecracker jailer symlink overwrite (≤1.13.1, 1.14.0; CVSS 6.0) | **Verified** | NVD, AWS bulletin 2026-003-AWS |
| "CVE-2026-122192" Firecracker snapshot memory discard | **Removed** — could not be verified in primary sources | — |
| Kata/Cloud Hypervisor "40–60 MiB" memory overhead | **Not used** in slides — replaced by our own measurement (`results/RESULTS.md`) | — |
