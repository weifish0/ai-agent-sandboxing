#!/usr/bin/env python3
"""Summarize a Firecracker snapshot run (fc_bench.py --suites snapshot,coldstart plus docker coldstart rows).

    python3 results/analysis/snapshot_summary.py results/raw/<run-id>

Reads snapshot_create.jsonl, snapshot.jsonl and coldstart.jsonl from the run directory and writes
<run-id>/summary.json. Statistics come from analyze.py's stats() (median, p25, p75 and a linearly interpolated
p95, 3 dp), the same helper as every other summary; min and max are added. Timing statistics use passing rows
only (snapshot: ok=True; coldstart: rc == 0); the counts of passing / all rows are reported next to them.
"""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analyze import load, stats  # noqa: E402

PROBES = ("python_print", "alpine_true")  # preferred order; other probes follow
NOTE = ("Same session. Snapshot = Full snapshot, File mem backend (mmap), warm guest page cache, no jailer, "
        "no network; t0 = firecracker spawn. Firecracker coldstart is spawn->exit without containerd; runc/runsc "
        "are `docker run --rm`.")


def summary(xs: list) -> dict:
    xs = [x for x in xs if x is not None]
    s = stats(xs)
    if xs:
        s.update(min=round(min(xs), 3), max=round(max(xs), 3))
    return s


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    d = pathlib.Path(sys.argv[1])
    script = pathlib.Path(__file__).resolve()
    try:
        script = script.relative_to(pathlib.Path.cwd().resolve())
    except ValueError:
        pass
    S: dict = {"run": d.name,
               "generated_by": f"python {script.as_posix()} {d.as_posix()}",
               "p95_method": "linear interpolation between closest ranks (results/analysis/analyze.py q())"}

    create = load([d], "snapshot_create")
    if create:
        c = create[-1]
        S["snapshot_create"] = {k: c.get(k) for k in ("ok", "ready_ms", "pause_ms", "create_ms",
                                                      "vmstate_bytes", "mem_bytes")}
        if not c.get("ok"):
            S["snapshot_create"]["error"] = c.get("error")
        S["snapshot_create_attempts"] = len(create)

    snap = load([d], "snapshot")
    ok = [r for r in snap if r.get("ok")]
    S["snapshot_restore_ok"] = f"{len(ok)}/{len(snap)}"
    for k in ("load_ms", "restore_to_output_ms", "total_ms"):
        S[f"snapshot_{k}"] = summary([r.get(k) for r in ok])

    cs = load([d], "coldstart")
    runtimes = list(dict.fromkeys(r["runtime"] for r in cs))
    probes = [p for p in PROBES if any(r.get("probe") == p for r in cs)] + \
        sorted({r.get("probe") for r in cs} - set(PROBES))
    S["coldstart_ms"], S["coldstart_ok"], ready = {}, {}, {}
    for rt in runtimes:
        for p in probes:
            rows = [r for r in cs if r["runtime"] == rt and r.get("probe") == p]
            if not rows:
                continue
            good = [r for r in rows if r.get("rc", 0) == 0]
            S["coldstart_ms"][f"{rt}/{p}"] = summary([r.get("ms") for r in good])
            S["coldstart_ok"][f"{rt}/{p}"] = f"{len(good)}/{len(rows)}"
            if any(r.get("ready_ms") is not None for r in good):
                ready[f"{rt}/{p} ready_ms (spawn->userspace)"] = summary([r.get("ready_ms") for r in good])
    S["coldstart_ms"].update(ready)
    S["note"] = NOTE
    out = d / "summary.json"
    out.write_text(json.dumps(S, indent=1), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
