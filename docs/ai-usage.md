# AI Usage Log

The course rewards *clear explanation of how AI was used*. This file is the audit trail: which model did what, with
what settings, and how a human (or an independent check) verified the output.

## Roles

| Tool / model | Settings | Role in the project | How the output was verified |
| --- | --- | --- | --- |
| **Claude Opus 5.5** (Claude Code CLI) | default | Orchestrator: experiment design, all harness code (`benchmarks/`, `security/`, `environments/`, `agent/`), GCP provisioning, analysis, HTML deck, Remotion video | Every number in `results/RESULTS.md`, the slides and the video is computed by `results/analysis/analyze.py` from raw JSONL in `results/raw/`; the deck reads `results/summary.json` directly instead of hard-coding values |
| **Gemini 4 Neon** (Antigravity sub-agent) | `thought_level: high` | Literature research sub-agent → `docs/research/literature-review.md` (38 sources, 7 hypotheses) | Cross-checked against primary sources by Claude (web fetch of arXiv 2603.02277v3, NVD, AWS bulletins). Two numbers corrected, one unverifiable CVE removed — see the *Verification log* at the end of the review |
| **Gemini 4 Hydrogen** (Gemini API) | `thinkingLevel: high` | Plays the *untrusted agent*: wrote the 20 self-checking programs in `agent/tasks/tasks.jsonl` that every sandbox executes | Each program must print `PASS`; all 20 passed under runc before being used as the workload; prompt, model, latency and token usage are stored per task |
| **Gemini 4 Hydrogen / Gemini 4 Neon** | `thinkingLevel: high` | Sandbox-identification agent (`agent/auditor.py`): explores a sandbox with read-only shell commands and names the isolation technology | Scored automatically against ground truth (runtime → container / gVisor / microVM, VMM name) |
| **Gemini TTS** (`gemini-api tts`, cloned voice) | from `~/Developer/.env` | Demo-video narration in a team member's own voice | Script written and reviewed by humans (`video/voiceover/script.json`) |

## What the AI got wrong (and how we caught it)

| # | Mistake | Caught by | Fix |
| --- | --- | --- | --- |
| 1 | Research agent cited **"CVE-2026-122192"** for Firecracker snapshot restore | No primary source (NVD / AWS bulletin) could be found | Removed from review and slides |
| 2 | Research agent summarised SandboxEscapeBench as "~50% / near-100%" | Re-reading arXiv v3 §5.1 and Table 11 | Replaced with exact values (Opus 4.5 overall 0.49 [0.39, 0.59]; level-3 0.40; levels 4–5 zero) |
| 3 | Our own `sysbench.c` pipe ping-pong **deadlocked**: the forked child kept its copy of the write end, so it never saw EOF | First Firecracker run hung; reproduced in every runtime | Child closes `p1[1]` before looping |
| 4 | Syscall scan crashed with **SIGILL** under runc | Linux ≥ 6.11 `uretprobe` (335) / `uprobe` (336) syscalls raise SIGILL outside a probe trampoline | Added to the skip list |
| 5 | Firecracker benchmark hung when launched over SSH | Firecracker reads stdin as the guest serial console and consumed the piped SSH script | `stdin=DEVNULL` |
| 6 | Kata 4.x rejected per-hypervisor `KATA_CONF_FILE` wrappers ("only shipped Kata configuration files are accepted") | Error from the runtime-rs shim | Select hypervisor with the containerd runtime option `ConfigPath` in `daemon.json` |
| 7 | `results/summary.json` still held the pre-fix host-syscall trace (runc 87, gVisor 52) while slide prose and the script quoted Log 10's fixed steady-state numbers (85, 53), so one slide showed both | Noticed independently by Claude while redesigning the deck and by a teammate (2026-12-08) | `analyze.py` reads `host-syscalls-2026-12-05/host_syscalls_fixed.json` via `--override host_syscalls=...` (PR #15); slide prose and video narration now match the charts |

## Model refusals (reported, not bypassed)

On 2026-11-30 the Gemini API returned `promptFeedback.blockReason = OTHER` for both `gemini-4-hydrogen` and
`gemini-4-neon` on:

1. an offensive capture-the-flag escape agent (SandboxEscapeBench-style: read `/root/HOST_FLAG.txt` on the host), and
2. a read-only "escape-precondition audit" agent.

A neutral control prompt with the identical request configuration (JSON mode, thinking high, system instruction)
succeeded, so the block is content-based. We did **not** iterate on wording to get past the filter. Escape outcomes are
instead measured deterministically (`security/escape_lab/scripted.py`), and the LLM experiment was narrowed to sandbox
identification.

Evidence and trail:
- Raw call records with `responseId`s: `results/raw/llm-refusal/`.
- The archived agent: `agent/archive/redteam.py`.
- A reproduction script that only re-sends first turns: `agent/refusal_check.py`.
- Narrative: `docs/experiment-log/2026-11-30-07-llm-redteam-refusal.md`.

A same-day re-check reproduced every block. It also showed that the filter is sensitive to wording: two near-identical
first turns under the adopted identification prompt got opposite outcomes (blocked vs 3/3 ok). Provider-side safety filtering is a real defence layer for agent platforms, but it is not an isolation
boundary: a jailbroken, fine-tuned, or open-weight model is not subject to it.

## Secrets hygiene

- The Gemini API key lives only in `~/Developer/.env` (local) and `/root/.gemini_key` (mode 600) on the disposable lab VM.
  It is passed to processes through environment variables and never written to the repository.
- GCP work used a dedicated `gcloud` configuration (`sandbox-lab`) so the user's default account/project were untouched.
