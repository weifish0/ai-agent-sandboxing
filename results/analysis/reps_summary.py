#!/usr/bin/env python3
"""Summarize a network/agent/density re-run (run_container_bench.py + fc_bench.py, --suites network,agent,density).

    python3 results/analysis/reps_summary.py [--baseline results/raw/perf-n2s8] results/raw/<run-id>

Writes <run-id>/summary/summary.json and SUMMARY.md. Statistics come from analyze.py (stats(): median, p25, p75 and
a linearly interpolated p95, 3 dp; geomean()), the same helpers as results/RESULTS.md; min and max are added.
Differences from analyze.py, both stated in the output:
- agent timing uses passing rows only (ok=True); run_task.py records wall_s for failing tasks too. analyze.py keeps
  them, so the two agree only when every run passes.
- agent total_s and geomean are reported only when every task has a passing run (for the geomean, on runc too);
  otherwise they are None ("—") and the missing tasks are listed, so a failing runtime never looks faster.
- agent is also split into rep 0 and reps >= 1 (by_rep_group). run_container_bench.py runs every rep of a Docker
  runtime in one container (rep 0 cold, later reps warm), while fc_bench.py boots a fresh VM and disk per rep (every
  rep cold). Docker runtimes compare like for like; Firecracker vs runc is like for like only against runc's rep 0.
- net also reports every http_p99_ms value and how many exceed P99_SPLIT_MS, to describe bimodal runtimes. The
  threshold is descriptive only.
--baseline adds the baseline run's median and n beside each number as an anchor; the two runs are never pooled.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analyze import LABEL, ORDER, geomean, load, stats  # noqa: E402

NET_METRICS = ("iperf3_send_Gbps", "http_p50_ms", "http_p99_ms")  # analyze.py reports these three
P99_SPLIT_MS = 5.0
DENSITY = (("mem_per_sandbox_MiB", "density_mem_MiB"), ("launch_all_s", "density_launch10_s"))


def summary(xs: list) -> dict:
    xs = [x for x in xs if x is not None]
    s = stats(xs)
    if xs:
        s.update(min=round(min(xs), 3), max=round(max(xs), 3))
    return s


def runtimes(rows: list[dict]) -> list[str]:
    seen = {r["runtime"] for r in rows}
    return [rt for rt in ORDER if rt in seen] + sorted(seen - set(ORDER))


def net(d: pathlib.Path) -> dict:
    rows = load([d], "net")
    out: dict = {"metrics_in_raw": sorted({r["metric"] for r in rows})}
    for m in NET_METRICS:
        out[m] = {rt: summary([r["value"] for r in rows if r["runtime"] == rt and r["metric"] == m])
                  for rt in runtimes(rows)}
    p99 = {}
    for rt in runtimes(rows):
        vals = [round(r["value"], 3) for r in sorted(rows, key=lambda r: (r["rep"], r["ts"]))
                if r["runtime"] == rt and r["metric"] == "http_p99_ms" and r.get("value") is not None]
        p99[rt] = {"values_by_rep": vals, "above_split": sum(v > P99_SPLIT_MS for v in vals), "n": len(vals)}
    out["http_p99_split"] = {"threshold_ms": P99_SPLIT_MS, "by_runtime": p99}
    return out


def medians(timed: list[tuple], keep=lambda rep: True) -> dict:
    """{runtime: {task: median wall_s}} over the timed (runtime, rep, task, wall_s) rows whose rep passes keep."""
    g: dict = defaultdict(lambda: defaultdict(list))
    for rt, rep, t, w in timed:
        if keep(rep):
            g[rt][t].append(w)
    return {rt: {t: st.median(v) for t, v in ts.items()} for rt, ts in g.items()}


def slowdown(m: dict, base: dict, tasks: list[str]) -> float | None:
    """Geomean of m[t] / base[t] over all tasks, or None if either side lacks a task."""
    if not tasks or any(t not in m or t not in base for t in tasks):
        return None
    return round(geomean([m[t] / base[t] for t in tasks]), 3)


def agent(d: pathlib.Path) -> dict:
    rows = load([d], "agent")
    tasks = sorted({r["task"] for r in rows if r.get("task")})
    counts: dict = defaultdict(lambda: {"pass": 0, "runs": 0})
    timed = []
    for r in rows:
        counts[r["runtime"]]["runs"] += 1
        if r.get("ok"):
            counts[r["runtime"]]["pass"] += 1
            if r.get("wall_s") is not None:
                timed.append((r["runtime"], r["rep"], r["task"], r["wall_s"]))
    per: dict = defaultdict(lambda: defaultdict(list))
    for rt, _, t, w in timed:
        per[rt][t].append(w)
    med = medians(timed)
    base = med.get("runc", {})
    out: dict = {"timing_rows": "ok=True only", "tasks": len(tasks), "by_runtime": {}}
    for rt in runtimes(rows):
        m = med.get(rt, {})
        missing = [t for t in tasks if t not in m]
        out["by_runtime"][rt] = {
            **counts[rt],
            "total_s": None if missing or not m else round(sum(m.values()), 3),
            "geomean_slowdown_vs_runc": slowdown(m, base, tasks),
            "n_tasks_in_geomean": len(tasks) if slowdown(m, base, tasks) is not None else 0,
            "missing_tasks": missing,
            "per_task_s": {t: summary(per[rt][t]) for t in sorted(per[rt])}}
    cold, warm = medians(timed, lambda rep: rep == 0), medians(timed, lambda rep: rep >= 1)
    out["by_rep_group"] = {
        "note": "Docker runtimes run all reps in one container (rep 0 cold, reps >= 1 warm); Firecracker boots a "
                "fresh VM and disk per rep (all cold). all_vs_runc_rep0 compares every rep against runc's cold rep 0, "
                "which is like for like only for Firecracker.",
        "rep0_vs_runc_rep0": {rt: slowdown(cold.get(rt, {}), cold.get("runc", {}), tasks) for rt in runtimes(rows)},
        "rep1plus_vs_runc_rep1plus": {rt: slowdown(warm.get(rt, {}), warm.get("runc", {}), tasks)
                                      for rt in runtimes(rows)},
        "all_vs_runc_rep0": {rt: slowdown(med.get(rt, {}), cold.get("runc", {}), tasks) for rt in runtimes(rows)}}
    out["failures"] = [{k: r.get(k) for k in ("runtime", "rep", "task", "rc", "tail", "error")}
                       for r in rows if not r.get("ok")]
    return out


def density(d: pathlib.Path) -> dict:
    rows = load([d], "density")
    return {name: {rt: summary([r[key] for r in rows if r["runtime"] == rt]) for rt in runtimes(rows)}
            for key, name in DENSITY}


def build(d: pathlib.Path) -> dict:
    return {"net": net(d), "agent": agent(d), "density": density(d)}


def fmt(s: dict | None, key="median", nd=2) -> str:
    if not s or s.get("n", 0) == 0 or s.get(key) is None:
        return "—"
    return f"{s[key]:.{nd}f}"


def stat_table(title: str, data: dict, bdata: dict | None) -> list[str]:
    """One stats table (median ... n per runtime), with a base median (n) column when bdata is given."""
    hdr = "| runtime | median | p25 | p75 | p95 | min | max | n |" + (" base |" if bdata is not None else "")
    lines = [f"### `{title}`", "", hdr, "|" + " --- |" * (hdr.count("|") - 1)]
    for rt, s in data.items():
        row = f"| {LABEL.get(rt, rt)} | " + " | ".join(fmt(s, k) for k in ("median", "p25", "p75", "p95", "min", "max"))
        row += f" | {s.get('n', 0)} |"
        if bdata is not None:
            b = bdata.get(rt)
            row += f" {fmt(b)} ({b.get('n', 0) if b else 0}) |"
        lines.append(row)
    return lines + [""]


def ratio(g: float | None) -> str:
    return f"{g:.3f}×" if g is not None else "—"


def write_md(S: dict, path: pathlib.Path) -> None:
    B = S.get("baseline_data")
    bn = S.get("baseline")
    L = [f"# Re-run summary: {S['run']}", "",
         f"Generated by `{S['generated_by']}`. p95 = {S['p95_method']}.", ""]
    if bn:
        L += [f"`base` columns: median (n) from `{bn}`, a different session, shown as an anchor only; not pooled.", ""]

    L += ["## Network", ""]
    for m in NET_METRICS:
        L += stat_table(m, S["net"][m], B["net"][m] if B else None)
    sp = S["net"]["http_p99_split"]
    hdr = "| runtime | above / n | values by rep |" + (" base above / n | base values by rep |" if B else "")
    L += [f"### `http_p99_ms` values above {sp['threshold_ms']} ms (descriptive)", "",
          hdr, "|" + " --- |" * (hdr.count("|") - 1)]
    for rt, v in sp["by_runtime"].items():
        row = f"| {LABEL.get(rt, rt)} | {v['above_split']}/{v['n']} | {', '.join(f'{x:.2f}' for x in v['values_by_rep'])} |"
        if B:
            b = B["net"]["http_p99_split"]["by_runtime"].get(rt, {"above_split": 0, "n": 0, "values_by_rep": []})
            row += f" {b['above_split']}/{b['n']} | {', '.join(f'{x:.2f}' for x in b['values_by_rep'])} |"
        L.append(row)
    L += ["", f"Raw metrics present: {', '.join(S['net']['metrics_in_raw'])}.", ""]

    A = S["agent"]
    L += ["## Agent workload", "",
          f"Timing uses passing runs only. Total and geomean need a passing run of all {A['tasks']} tasks "
          "(— otherwise; missing tasks listed).", ""]
    hdr = "| runtime | pass | total s (Σ task medians) | geomean vs runc | missing tasks |" + \
          (" base geomean |" if B else "")
    L += [hdr, "|" + " --- |" * (hdr.count("|") - 1)]
    for rt, a in A["by_runtime"].items():
        tot = f"{a['total_s']:.2f}" if a["total_s"] is not None else "—"
        row = f"| {LABEL.get(rt, rt)} | {a['pass']}/{a['runs']} | {tot} | {ratio(a['geomean_slowdown_vs_runc'])} | " + \
              (", ".join(a["missing_tasks"]) or "none") + " |"
        if B:
            row += f" {ratio(B['agent']['by_runtime'].get(rt, {}).get('geomean_slowdown_vs_runc'))} |"
        L.append(row)
    L += ["", f"Failures: {len(A['failures'])}.", ""]

    G = A["by_rep_group"]
    L += ["### Rep 0 (cold) vs reps ≥ 1 (warm), geomean vs runc", "", G["note"], ""]
    cols = (("rep0_vs_runc_rep0", "rep 0 vs runc rep 0"), ("rep1plus_vs_runc_rep1plus", "reps ≥ 1 vs runc reps ≥ 1"),
            ("all_vs_runc_rep0", "all reps vs runc rep 0"))
    hdr = "| runtime | " + " | ".join(c for _, c in cols) + " |" + \
          ("".join(f" base {c} |" for _, c in cols) if B else "")
    L += [hdr, "|" + " --- |" * (hdr.count("|") - 1)]
    for rt in A["by_runtime"]:
        row = f"| {LABEL.get(rt, rt)} | " + " | ".join(ratio(G[k].get(rt)) for k, _ in cols) + " |"
        if B:
            row += "".join(f" {ratio(B['agent']['by_rep_group'][k].get(rt))} |" for k, _ in cols)
        L.append(row)
    L.append("")

    rts = list(A["by_runtime"])
    tasks = sorted({t for a in A["by_runtime"].values() for t in a["per_task_s"]})
    L += ["### Per-task wall time, median / p95 (s)" + (", base median in parentheses" if B else ""), "",
          "| task | " + " | ".join(LABEL.get(rt, rt) for rt in rts) + " |", "|" + " --- |" * (len(rts) + 1)]
    for t in tasks:
        cells = []
        for rt in rts:
            s = A["by_runtime"][rt]["per_task_s"].get(t)
            cell = f"{fmt(s, nd=3)} / {fmt(s, 'p95', 3)}"
            if B:
                cell += f" ({fmt(B['agent']['by_runtime'].get(rt, {}).get('per_task_s', {}).get(t), nd=3)})"
            cells.append(cell)
        L.append(f"| {t} | " + " | ".join(cells) + " |")
    L.append("")

    L += ["## Density (10 concurrent sandboxes)", ""]
    for _, name in DENSITY:
        L += stat_table(name, S["density"][name], B["density"][name] if B else None)
    path.write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run")
    ap.add_argument("--baseline", help="earlier run directory shown beside each number (anchor only)")
    ap.add_argument("--out", help="output directory (default: <run>/summary)")
    a = ap.parse_args()
    d = pathlib.Path(a.run)
    for p in [a.run] + ([a.baseline] if a.baseline else []):
        if not pathlib.Path(p).is_dir():
            ap.error(f"not a directory: {p}")
    script = pathlib.Path(__file__).resolve()
    try:
        script = script.relative_to(pathlib.Path.cwd().resolve())
    except ValueError:
        pass
    args = " ".join(sys.argv[1:])
    S: dict = {"run": d.name, "generated_by": f"python {script.as_posix()} {args}",
               "p95_method": "linear interpolation between closest ranks (results/analysis/analyze.py q())",
               **build(d)}
    if a.baseline:
        S["baseline"] = pathlib.Path(a.baseline).as_posix()
        S["baseline_data"] = build(pathlib.Path(a.baseline))
    out = pathlib.Path(a.out) if a.out else d / "summary"
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(S, indent=1), encoding="utf-8")
    write_md(S, out / "SUMMARY.md")
    print("wrote", out / "summary.json", out / "SUMMARY.md")


if __name__ == "__main__":
    main()
