# AGENTS.md — AI Agent Sandboxing Final Project

Shared instructions for all human teammates and AI coding agents working in this repository.

## 1. Project Context & Goals

- **Course**: 虛擬化技術與應用 (Virtualization Technologies and Applications) — Final Project
- **Working Topic**: **AI Agent Sandboxing: Security and Performance Comparison of Containers, gVisor, and MicroVMs**
  - The topic and experiment scope are living and may be refined based on experimental findings or practical constraints.
- **North Star (all three matter)**:
  1. **High course grade**: directly satisfy every presentation and implementation rubric item.
  2. **Real-world utility**: produce reproducible benchmarks, security evaluations, and clear engineering guidance for sandboxing untrusted AI-generated code.
  3. **Portfolio / resume value**: maintain a clean, well-documented public repository with rigorous, reproducible methodology suitable for job and graduate-school applications.

### Team Members

| Student ID | Name | Workstream (see §8) |
| --- | --- | --- |
| 114062306 | 沈言 | **B: Security**: isolation and escape evaluation |
| 112062313 | 柯俊安 | **A: Performance & microVMs** |
| 113000125 | 鄭名緯 | **C: AI, statistics & integration**: LLM experiments, analysis, slides/video, merges |

## 2. Deliverables & Grading Rubric

- **10-minute presentation**:
  - **(a) Slide deck**: built directly in HTML (`slides/`), version-controlled in git and reviewed via PR.
  - **(b) Demo video**: up to **5 minutes**, walking through our implementation.
- **Grading breakdown**:
  - **Presentation (50%)**: clarity, time management, motivation, creativity.
  - **Implementation (50%)**: completeness, technical difficulty, clarity of explanation, **AI usage** (AI tools are encouraged, and we must clearly explain how we used them).

## 3. Starting References

Use these as our baseline literature; expand freely as experiments progress and record newly adopted papers, CVEs, or docs in PRs / `docs/`.

1. *Firecracker: Lightweight Virtualization for Serverless Applications* (NSDI 2020) — https://www.usenix.org/conference/nsdi20/presentation/agache
2. *The True Cost of Containing: A gVisor Case Study* (HotCloud 2019) — https://www.usenix.org/conference/hotcloud19/presentation/young
3. *Quantifying Frontier LLM Capabilities for Container Sandbox Escape* (ICML 2026) — https://proceedings.mlr.press/v306/marchand26a.html
4. *gVisor Official Documentation* — https://gvisor.dev/docs/

## 4. Repository Layout Conventions

Keep contributions organized so teammates and AI agents can work in parallel without merge conflicts:

- `environments/` — reproducible runtime configs and setup scripts (Docker/containerd, gVisor `runsc`, Firecracker / MicroVM).
- `benchmarks/` — performance and resource overhead benchmarks (cold start, syscall/I/O/network latency, memory footprint, concurrent sandbox density).
- `security/` — contained, defensive isolation checks and sandbox-escape surface evaluations.
- `results/` — structured raw metrics (CSV/JSON) and plotting/analysis scripts.
- `slides/` — HTML presentation deck and lightweight visual assets.
- `docs/` — architecture notes, threat model, demo script, and aggregated AI usage notes.
- `docs/experiment-log/` — one dated entry per experiment run, including failed, refused, and superseded attempts (see §5.1).

Keep large VM disk images, rootfs tarballs, kernels, and raw video recordings out of git (track scripts/configs that generate them instead).

## 5. Git & Multi-AI Collaboration Workflow

All teammates and AI agents collaborate through GitHub Pull Requests:

1. **Pull before starting work**: run `git pull` to fetch the latest remote changes before editing files (for new work, `git checkout main && git pull --ff-only` before branching).
2. **Branch from `main`**: use `type/short-topic` (e.g., `feat/firecracker-bench`, `fix/gvisor-net`, `slides/perf-charts`, `docs/threat-model`). Commit and push to your feature branch; `main` accepts changes only through PRs.
3. **Conventional Commits**: format PR titles and commits as `type(scope): summary` (`feat`, `fix`, `bench`, `sec`, `slides`, `docs`, `chore`, `refactor`).
4. **One PR = one cohesive task**: keep diffs focused so a teammate can review them in minutes. Separate unrelated refactors into distinct PRs; when a change alters reported results, architecture, or demo behavior, keep the affected deliverables synced in the same task.
5. **Peer review encouraged, not enforced**: GitHub does not require an approval to merge. Request a review from the
   owner of the affected workstream (§8) whenever a PR changes their results, slides, or code. Otherwise the author may
   squash-merge once the Verification checklist is done.
6. **Squash and merge only**: merge PRs via **Squash and merge** so `main` stays linear with one clean commit per PR, then delete the merged branch.

### Rules for AI-Assisted Contributions

- **Verify every claim**: run commands locally and report actual observed outputs. Record exact host specs (CPU, RAM, OS, kernel, runtime versions) alongside every benchmark result; report real measurements only, with zero fabricated numbers or citations.
- **Review your own AI diff before opening a PR**: the human author owns every line of code, benchmark result, and slide copy submitted under their PR.
- **Confine security testing**: keep all escape/isolation tests strictly defensive, educational, and isolated to disposable local/lab sandboxes; document assumptions and mitigations.
- **HTML slides**: design for 16:9 presentation screens, keep HTML/CSS/JS clean and easy to diff, and verify layout in a browser before requesting review.
- **Keep slides, demo video, and presentation transcript in sync**: after completing any new experiment or code change, evaluate whether it affects reported numbers, claims, architecture, or demo behavior across all three deliverables — **slides** (`slides/index.html`, `slides/deck.js`, and `slides/data.js` via `slides/build_data.py`), **demo video** (`video/src/`, `video/capture/`, `video/scripts/sync-data.sh`), and **presentation transcript / voiceover script** (`video/voiceover/build_script.py`, `video/voiceover/script.json`, and any talk transcript or speaker notes under `docs/` or `slides/`). Whenever any of them becomes stale, update them directly in the same task (and regenerate derived data/audio/video artifacts as needed); note in the PR what was synced or why no deliverable update was needed.
- **Log AI usage in every PR**: fill in the `AI Usage` section honestly so our team has concrete, auditable records for the course's AI-usage grading criterion.
- **Log every experiment you run**: see §5.1. A result that has no log entry does not count as a result.

### 5.1 Experiment Log (`docs/experiment-log/`)

Every experiment run by an AI agent (or a human) gets an entry, so a teammate can later trace **what was tried, what
failed, and why the final design looks the way it does**, using only the repo.

1. **One file per experiment**: `docs/experiment-log/YYYY-MM-DD-NN-<slug>.md`, copied from `_template.md`.
   Add a row to the index in `docs/experiment-log/README.md` in the same PR.
2. **Log failures, not just successes.** Record aborted runs, harness bugs, refusals, timeouts, and negative or
   surprising results. These are the entries reviewers need most.
3. **Record every change made after seeing data.** If a script, parameter, or technique changed because of an
   observed result, say what changed, why, and whether it applied equally to every runtime. This guards against
   silently tuning toward a desired outcome.
4. **Never delete evidence.**
   - Move abandoned code to an `archive/` folder next to it, with a header saying why it was abandoned.
   - Move invalidated data to a `superseded/` folder with a README explaining why.
   - Then link both from the log entry.
5. **LLM / API calls.** Record:
   - model, settings (thinking level, temperature, JSON mode), and where the prompt lives;
   - the raw outcome: `responseId`, `finishReason`, `blockReason`, token usage.

   Keep raw records as JSONL under `results/raw/<run-id>/`. Never write API keys, tokens, or account emails into the
   repo.
6. **Provider refusals are results.** Report them with the raw response. Do not reword prompts to get past a
   safety filter. If the scope changes because of a refusal, the log entry must say so.
7. **Link the trail.** Each entry names the code commit or branch, the host (see `results/raw/<run-id>/host.json`),
   the exact commands, and the raw-data paths. PRs that add experiments list their log entries under `Verification`.
8. **Backfilling.** If an experiment was not logged at the time, reconstruct the entry from session logs or terminal
   output, and mark it `Backfilled from <source> on <date>`.

## 6. Pull Request Format

Use a Conventional Commit PR title (e.g., `feat(bench): add gVisor cold-start latency harness`) and the following body (also mirrored in `.github/pull_request_template.md`):

```markdown
## What & Why
<!-- 1–3 sentences: what changed and why it matters for the project -->

## Changes
- ...

## Verification
<!-- Commands run, host/runtime versions, or screenshot for HTML slides -->
- [ ] Tested locally: `<command or steps>`
- Experiment log: `docs/experiment-log/<entry>.md` <!-- required when the PR runs or changes an experiment -->

## AI Usage
<!-- Required for course rubric: tool/model, role, and human verification -->
- Tool / Model:
- Used for:
- Human verification:

## Reviewer Checklist
- [ ] Scope is focused and diff is clean
- [ ] Numbers / claims match verified outputs
- [ ] Approved -> ready for **Squash and merge**
```

## 7. Shared Experiment VMs (GCP)

The team shares two pre-provisioned GCE VMs. Every runtime under test (Docker/runc, gVisor, Kata, Firecracker) is already installed. Full guide: [`docs/vm-access.md`](docs/vm-access.md).

| VM | Role | Zone |
| --- | --- | --- |
| `sandbox-lab` | Performance suites only (keep it quiet for timing runs) | `asia-east1-b` |
| `sandbox-lab-2` | Security suites, LLM experiments, ad-hoc testing | `asia-east1-b` |

- **Project**: `project-3c0b3f3e-f09c-41ac-aff`. Spend comes out of one teammate's credits, and a budget alert is set.
- **Access**: sign in to gcloud with your own Google account (each teammate's account is granted access). You can start, stop, and SSH into the VMs (with sudo). You cannot create or delete VMs.
- **Stop the VM when you are done** (`gcloud compute instances stop ...`). A running VM costs about NT$12/hour. Before stopping, check with `who` that no teammate is still using it.
- **Don't leave secrets on the VMs**: pass your own `GEMINI_API_KEY` inline for a single command. Never write it to files, `.bashrc`, or the repo.
- **Work in your own clone** (`~/ai-agent-sandboxing`), and push results through a PR like any other change. The VM is not a source of truth.
- Don't run benchmarks on `sandbox-lab` while someone else is running one. Concurrent runs corrupt timing data.

## 8. Team Roles & Work Split

Each person owns one workstream end to end:
- they run its experiments, with log entries under `docs/experiment-log/`;
- they present its part of the talk;
- they answer Q&A on it.

Open items come from [`todo.md`](todo.md); each item names its owner.

| | A: Performance & microVMs | B: Security | C: AI, statistics & integration |
| --- | --- | --- | --- |
| **Owner** | 柯俊安 | 沈言 | 鄭名緯 |
| **Owns** | `benchmarks/`, `environments/`, perf sections of `results/` | `security/`, security sections of `results/` | `agent/`, `results/analysis/`, `slides/`, `video/`, `docs/` |
| **Next experiments** | P1: isolate the virtio-fs vs virtio-blk variable (Kata block rootfs or DAX) · P2: matched Kata vCPU sizing, gVisor overlay settings, bare-metal re-run if the budget allows | P1: real kernel-CVE contrast in the lab (Dirty Pipe) · hardened-runc baseline · seccomp-allowlist attack-surface metric · P2: config-dependence of gVisor `docker.sock` result | P0: bootstrap CIs, H1–H7 verdict table, Firecracker measurement labels · P3: harder sandbox-identification task, open-weight LLM escape evaluation (scoping) |
| **Talk segment** | 3:30–6:00: experiment design and performance results | 2:30–3:30: background on the three isolation models · 6:00–8:00: security results and escape lab | 0:00–2:30: motivation and research questions · 8:00–10:00: LLM experiments, literature check, takeaways, limitations |

Working agreements:

- **Integration goes through C.** A and B open PRs with raw data and log entries. C regenerates `summary.json`,
  `RESULTS.md`, and the slide data, then updates the deck. A and B review the slides for their own segment.
- **Shared VMs** (§7):
  - A uses `sandbox-lab` for timing runs. Post in the team chat before starting one.
  - B and C use `sandbox-lab-2`.
- **AI usage is per person.** Everyone uses AI tools on their own workstream and fills in the PR `AI Usage` section,
  so the course's AI-usage criterion reflects the whole team.
- **Timeline:**
  - Now: C finishes P0.
  - Week before the talk: A and B each land at least one P1 item.
  - 2–3 days before: freeze data. C integrates; full rehearsal with timing and cross-questioning (Q&A list in each
    member's notes).
  - Anything unfinished moves to the Future Work slide.
