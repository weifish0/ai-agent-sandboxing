#!/usr/bin/env python3
"""Inline results/summary.json (plus ablation.json) into slides/data.js so the deck opens from file:// ."""
import json
import pathlib

root = pathlib.Path(__file__).resolve().parents[1]
data = json.loads((root / "results" / "summary.json").read_text())
data["ablation"] = json.loads((root / "results" / "ablation.json").read_text())
(root / "slides" / "data.js").write_text("window.SUMMARY = " + json.dumps(data, separators=(",", ":")) + ";\n")
print("wrote slides/data.js")
