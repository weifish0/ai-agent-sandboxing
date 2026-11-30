#!/usr/bin/env python3
"""Inline results/summary.json into slides/data.js so the deck opens from file:// ."""
import json
import pathlib

root = pathlib.Path(__file__).resolve().parents[1]
data = json.loads((root / "results" / "summary.json").read_text())
(root / "slides" / "data.js").write_text("window.SUMMARY = " + json.dumps(data, separators=(",", ":")) + ";\n")
print("wrote slides/data.js")
