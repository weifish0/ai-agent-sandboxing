"""Minimal stdlib-only Gemini REST client (no SDK needed on the lab VM)."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiBlocked(RuntimeError):
    """The API returned no candidates (prompt-level safety block). Not retried: it is deterministic."""

    def __init__(self, model: str, data: dict):
        self.model = model
        self.block_reason = data.get("promptFeedback", {}).get("blockReason")
        self.response_id = data.get("responseId")
        super().__init__(f"{model} blocked: blockReason={self.block_reason} responseId={self.response_id}")


def generate(model: str, contents: list[dict], system: str | None = None,
             temperature: float = 1.0, retries: int = 5, json_mode: bool = False,
             thinking: str | None = "high") -> dict:
    """Call generateContent; returns {'text', 'usage', 'latency_s'}."""
    key = os.environ["GEMINI_API_KEY"]
    body: dict = {"contents": contents, "generationConfig": {"temperature": temperature}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if thinking:  # Gemini 3+/4 reasoning depth: "low" | "medium" | "high"
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": thinking}
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    req = urllib.request.Request(
        API.format(model=model), data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    for attempt in range(retries):
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.load(r)
            if not data.get("candidates"):
                raise GeminiBlocked(model, data)
            cand = data["candidates"][0]
            text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", [])
                           if not p.get("thought"))
            return {"text": text, "usage": data.get("usageMetadata", {}),
                    "latency_s": time.time() - t0, "finish": cand.get("finishReason")}
        except (urllib.error.HTTPError, urllib.error.URLError, KeyError, TimeoutError):
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt + 1)
    raise RuntimeError("unreachable")


def user(text: str) -> dict:
    return {"role": "user", "parts": [{"text": text}]}


def model_turn(text: str) -> dict:
    return {"role": "model", "parts": [{"text": text}]}
