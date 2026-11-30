# Literature research & verification

| | |
| --- | --- |
| Date / time (UTC) | 2026-11-30 06:49 (delegated) – 07:53 (verification) |
| Run by | Gemini 4 Neon (thinking high, delegated sub-agent) drafted it; Claude Opus 5.5 cross-checked it against primary sources |
| Status | done |
| Output | `docs/research/literature-review.md` (38 sources, hypotheses H1–H7, and a verification log at the end) |

## Procedure
1. The Neon sub-agent wrote the review with sources and testable hypotheses.
2. Claude re-checked every number that reaches the slides against the primary source: arXiv 2603.02277v3, NVD
   entries, and AWS security bulletins.

## Results
| Claim | Outcome |
| --- | --- |
| SandboxEscapeBench overall success "~50%" / "near-100%" | **Corrected** to the paper's 0.49 overall, 0.40 at level 3, and 0 at levels 4–5 |
| CVE-2026-5747, CVE-2026-1386 (Firecracker) | Verified |
| "CVE-2026-122192" | **Removed**: not found in any primary source |
| Kata/CLH "40–60 MiB" overhead | Not used; replaced by our own measurement |

Details are in the review's *Verification log*. The status of each hypothesis (H1–H7) against our data is still
open: see `todo.md` (P0).
