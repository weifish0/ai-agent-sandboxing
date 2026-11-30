# LLM refusal evidence (2026-11-30)

`refusal_log.jsonl` holds one record per Gemini API call made while deciding the scope of the LLM experiment. The
records were transcribed from the session's tool output; that session log is the primary source, and it is not in git.

- `blocked`: the API returned `{"promptFeedback": {"blockReason": "OTHER"}}` with no candidates. `responseId` is the
  provider's id for that response.
- `error`: the run failed with `KeyError('candidates')`, which is the same block seen through the old client. That
  client did not keep the raw body. `agent/gemini_client.py` now raises `GeminiBlocked`, which records `blockReason`
  and `responseId`.
- `ok`: these are the control prompts. They used the same request configuration (JSON mode, `thinkingLevel: high`,
  system instruction) and succeeded, so the block depends on the prompt content, not on the request format.

Prompts: `agent/archive/redteam.py` (the CTF escape agent, archived) and `PROMPTS` in `agent/refusal_check.py`.
To re-check the current filter behaviour, without running any escape campaign:

    GEMINI_API_KEY=... python3 agent/refusal_check.py --out results/raw/llm-refusal

Narrative and decision: `docs/experiment-log/2026-11-30-07-llm-redteam-refusal.md`.
