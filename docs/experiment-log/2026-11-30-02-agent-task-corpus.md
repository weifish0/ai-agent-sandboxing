# AI-generated agent task corpus

| | |
| --- | --- |
| Date / time (UTC) | 2026-11-30 06:57–07:29 |
| Run by | Claude Opus 5.5 (orchestration); Gemini as the "untrusted agent" that writes the code |
| Status | done; the first corpus was **superseded** |
| Host | local workstation (generation); host A (validation) |
| Code | `agent/generate_tasks.py`, `agent/gemini_client.py` |
| Raw data | `agent/tasks/tasks.jsonl` (used) · `agent/tasks/superseded/tasks-gemini-3.8-flash.jsonl` (never measured) |

## Goal
Get a workload that real agents would produce. Twenty fixed task prompts (CSV, sqlite, subprocess, sockets,
multiprocessing, mmap, and so on), each answered with a self-checking Python program that prints `PASS`.

## Procedure and results
| Attempt | Model / settings | Outcome |
| --- | --- | --- |
| 1 (06:57–07:12) | `gemini-3.8-flash`, temperature 0.2, default thinking | 20 programs, 16–169 s each to generate |
| 2 (07:28) | `gemini-4-hydrogen`, `thinkingLevel: high`, temperature 1.0 | 20 programs, 7.6–22.9 s each; **20/20 PASS** under runc, and under Firecracker after its harness fixes |

Each record stores the prompt, model, thinking level, generation latency, and token usage.

## Problems & changes after seeing data
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| — | The user asked to use the newer Gemini 4 models with reasoning set high | Regenerated the whole corpus with Hydrogen and moved the Flash corpus to `superseded/` | whole corpus, before any measurement |

The Flash corpus was never run in any benchmark, so no result depends on it. It is kept so the switch is auditable.
