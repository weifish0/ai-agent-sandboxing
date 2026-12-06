#!/usr/bin/env python3
"""Summarize a relocate run (Log 16): the 20 agent tasks under the four tier2x conditions.

    python3 results/analysis/relocate.py [--out DIR] [--exclude-task TASK ...] [--group NAME=t1,t2,...] \
        [--base runc-tmpfs] results/raw/<relocate-run>

Conditions (benchmarks/workloads/residual_probe.py --mode tier2x): A = rootfs python3 (chroot "/"),
B1 = tier2's B (mini python3, no chroot), B2 = chroot into the mini root on /tmp (only the root differs from A),
B2p = B2 pinned to one CPU. Reads relocate_agent.jsonl (+ relocate_setup.jsonl, relocate_check.jsonl) and writes
relocate.json and RELOCATE.md into --out (default: RUN_DIR/summary).

Per (runtime, cond, task) the median wall time over reps of passing runs (ok=True); pass counts include every
run. Ratios are runtime / --base per condition, geomeans over the task set minus --exclude-task, overall and per
--group (tasks in no named group form the group "other"). Shares are in log terms of the A geomean:
rootfs_share = (ln gA - ln gB2) / ln gA, b1_share = the same with B1, pin_share = (ln gB2 - ln gB2p) / ln gA.
DiDs pair runs by rep: rootfs = (rt_A - rt_B2) - (base_A - base_B2), pin = (rt_B2 - rt_B2p) - (base_B2 - base_B2p),
in ms, median over reps per task. Values are exact internally and rounded only when written.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import shlex
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ablation import _gm, _log_share, _med, _rnd, _sub, _xstats  # noqa: E402
from analyze import load  # noqa: E402

CONDS = ["A", "B1", "B2", "B2p"]
OTHER = "other"


def group(spec: str) -> tuple[str, list[str]]:
    name, _, ts = spec.partition("=")
    tasks = [t for t in ts.split(",") if t]
    if not name or not tasks or name in (OTHER, "all"):
        raise argparse.ArgumentTypeError(f"expected NAME=t1,t2,... (NAME not 'all'/'other'), got {spec!r}")
    return name, tasks


def _pin_share(ga, gb2, gb2p):
    """(ln gB2 - ln gB2p) / ln gA: the part of the A slowdown, in log terms, that pinning B2 removes."""
    if not all(g and g > 0 for g in (ga, gb2, gb2p)) or math.log(ga) == 0:
        return None
    return (math.log(gb2) - math.log(gb2p)) / math.log(ga)


def _sum(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) if xs else None


def summarize(ag: list[dict], base: str, exclude: list[str], groups: dict[str, list[str]]) -> dict:
    R: dict = {"base": base, "exclude_tasks": exclude,
               "errors": [{k: r.get(k) for k in ("runtime", "rep", "error")} for r in ag if "error" in r]}
    ag = [r for r in ag if "error" not in r]
    good = lambda r: bool(r.get("ok")) and r.get("wall_s") is not None  # noqa: E731
    walls, runs = defaultdict(list), defaultdict(dict)
    ok = defaultdict(lambda: [0, 0])
    for r in ag:
        ok[(r["runtime"], r["cond"])][0] += bool(r.get("ok"))
        ok[(r["runtime"], r["cond"])][1] += 1
        if good(r):  # a fast crash must not look like a fast run
            walls[(r["runtime"], r["cond"], r["task"])].append(r["wall_s"])
            runs[(r["runtime"], r["task"], r.get("rep"))][r["cond"]] = r["wall_s"] * 1e3
    med = {k: _med(v) for k, v in walls.items()}
    tasks = sorted({r["task"] for r in ag})
    rts = sorted({r["runtime"] for r in ag})
    reps = sorted({r.get("rep") for r in ag}, key=str)
    T = [t for t in tasks if t not in exclude]
    for t in exclude:
        if t not in tasks:
            print(f"warning: --exclude-task {t}: no such task in the data", file=sys.stderr)
    G = {g: [t for t in ts if t in T] for g, ts in groups.items()}
    for g, ts in groups.items():
        for t in ts:
            if t not in T:
                print(f"warning: --group {g}: {t} is " + ("excluded" if t in tasks else "not in the data"),
                      file=sys.stderr)
    named = {t for ts in G.values() for t in ts}
    G[OTHER] = [t for t in T if t not in named]
    R.update(tasks=T, groups=G)
    gof = {t: next((g for g, ts in G.items() if t in ts), "(excluded)") for t in tasks}

    R["pass"] = {rt: {c: {"pass": ok[(rt, c)][0], "runs": ok[(rt, c)][1]} for c in CONDS} for rt in rts}
    R["per_task_s"] = {rt: {t: {c: med.get((rt, c, t)) for c in CONDS} for t in tasks} for rt in rts}
    R["per_task_n"] = {rt: {t: {c: len(walls.get((rt, c, t), [])) for c in CONDS} for t in tasks} for rt in rts}

    def paired(rt, t, f):
        """Per-rep values of f(rt runs, base runs), only reps where f has every run it needs."""
        out = []
        for rep in reps:
            v = f(runs.get((rt, t, rep), {}), runs.get((base, t, rep), {}))
            if v is not None:
                out.append(v)
        return out
    d_root = lambda x, b: _sub(_sub(x.get("A"), x.get("B2")), _sub(b.get("A"), b.get("B2")))  # noqa: E731
    d_pin = lambda x, b: _sub(_sub(x.get("B2"), x.get("B2p")), _sub(b.get("B2"), b.get("B2p")))  # noqa: E731

    R["geomean"], R["did"], R["rows"] = {}, {}, {}
    for rt in rts:
        if rt == base or base not in rts:
            continue
        ratio = {c: {t: med[(rt, c, t)] / med[(base, c, t)] for t in tasks
                     if med.get((rt, c, t)) and med.get((base, c, t))} for c in CONDS}
        did = {t: {"rootfs_ms": _xstats(paired(rt, t, d_root)), "pin_ms": _xstats(paired(rt, t, d_pin))}
               for t in tasks}
        dmed = {t: {k: v.get("median") for k, v in did[t].items()} for t in tasks}

        def geo(ts):
            e = {c: _gm([ratio[c][t] for t in ts if t in ratio[c]]) for c in CONDS}
            e["n_tasks"] = {c: sum(t in ratio[c] for t in ts) for c in CONDS}
            e["rootfs_share"] = _log_share(e["A"], e["B2"])
            e["b1_share"] = _log_share(e["A"], e["B1"])
            e["pin_share"] = _pin_share(e["A"], e["B2"], e["B2p"])
            e["residual_after_both"] = e["B2p"]
            return e

        def dsum(ts):
            return {"rootfs_ms": _sum(dmed[t]["rootfs_ms"] for t in ts),
                    "pin_ms": _sum(dmed[t]["pin_ms"] for t in ts),
                    "n_tasks_rootfs": sum(dmed[t]["rootfs_ms"] is not None for t in ts),
                    "n_tasks_pin": sum(dmed[t]["pin_ms"] is not None for t in ts)}
        R["geomean"][rt] = {**geo(T), "groups": {g: geo(ts) for g, ts in G.items()}}
        R["did"][rt] = {"per_task": did, "sum": {"all": dsum(T), **{g: dsum(ts) for g, ts in G.items()}}}
        R["rows"][rt] = [{"task": t, "group": gof[t], **{f"ratio_{c}": ratio[c].get(t) for c in CONDS},
                          "did_rootfs_ms": dmed[t]["rootfs_ms"], "did_pin_ms": dmed[t]["pin_ms"]} for t in tasks]

    if base in rts:  # negative control: the base itself, where relocating the root should change ~nothing
        nc = {t: {"A_minus_B2": _xstats(paired(base, t, lambda x, b: _sub(x.get("A"), x.get("B2")))),
                  "A_minus_B1": _xstats(paired(base, t, lambda x, b: _sub(x.get("A"), x.get("B1"))))}
              for t in tasks}
        R["negative_control"] = {"runtime": base, "per_task_ms": nc,
                                 "sum_ms": {k: _sum(nc[t][k].get("median") for t in T)
                                            for k in ("A_minus_B2", "A_minus_B1")},
                                 "n_tasks": {k: sum(nc[t][k]["n"] > 0 for t in T)
                                             for k in ("A_minus_B2", "A_minus_B1")}}
    return R


def write_md(R: dict, path: pathlib.Path) -> None:
    base, G = R["base"], R["groups"]
    neg = lambda v, nd=2: "—" if v is None else f"{v:.{nd}f}" + (" †" if v < 0 else "")  # noqa: E731
    x = lambda v: "—" if v is None else f"{v:.2f}×"  # noqa: E731
    L = ["# Relocate (Log 16): tier 2 agent tasks with the mini root chrooted (B2) and pinned (B2p)", "",
         f"Generated by `{R['command']}` from `{R['run']}`. Medians over reps of passing runs; ratios are against "
         f"`{base}` per condition, geomeans over {len(R['tasks'])} tasks"
         + (" (excluding " + ", ".join(f"`{t}`" for t in R["exclude_tasks"]) + ")" if R["exclude_tasks"] else "")
         + ". A = rootfs python3 (chroot `/`), B1 = tier 2 B (mini python3, no chroot), B2 = chroot into the "
         "mini root on `/tmp`, B2p = B2 pinned to one CPU.", ""]
    h = R.get("host")
    if h:
        L += [f"- Host: GCE `{h.get('gce_machine_type')}`, kernel `{h.get('kernel')}`, {h.get('kata')}, "
              f"{h.get('runsc')}, commit `{str(h.get('git_commit'))[:10]}`", ""]
    L += ["## Geomean vs base", "",
          "| Runtime | Group | n | A | B1 | B2 | B2p | rootfs share | B1 share | pin share | Σ DiD rootfs ms | Σ DiD pin ms |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for rt, e in R["geomean"].items():
        S = R["did"][rt]["sum"]
        for g, ge in [("all", e)] + list(e["groups"].items()):
            n = sorted(set(ge["n_tasks"].values()))
            L.append(f"| `{rt}` | {g} | {'/'.join(map(str, n))} | " + " | ".join(x(ge[c]) for c in CONDS) +
                     f" | {neg(ge['rootfs_share'])} | {neg(ge['b1_share'])} | {neg(ge['pin_share'])}"
                     f" | {neg(S[g]['rootfs_ms'], 0)} | {neg(S[g]['pin_ms'], 0)} |")
    L += ["", "Groups: " + "; ".join(f"{g} = " + (", ".join(f"`{t}`" for t in ts) or "—") for g, ts in G.items()),
          "", "## Pass counts (all runs)", "", "| Runtime | " + " | ".join(CONDS) + " |", "|---|" + "---|" * len(CONDS)]
    for rt, p in R["pass"].items():
        L.append(f"| `{rt}` | " + " | ".join(f"{p[c]['pass']}/{p[c]['runs']}" for c in CONDS) + " |")
    L.append("")
    for e in R["errors"]:
        L.append(f"- Error: `{e['runtime']}` rep {e['rep']}: {str(e['error'])[-120:]!r}")
    nc = R.get("negative_control")
    if nc:
        L += ["", f"## Negative control (`{nc['runtime']}`, paired per rep, ms)", "",
              f"- Σ over tasks of median (A − B2): {neg(nc['sum_ms']['A_minus_B2'], 0)} "
              f"({nc['n_tasks']['A_minus_B2']} tasks)",
              f"- Σ over tasks of median (A − B1): {neg(nc['sum_ms']['A_minus_B1'], 0)} "
              f"({nc['n_tasks']['A_minus_B1']} tasks)", ""]
    for rt, c in R.get("checks", {}).items():
        L.append(f"- Checks `{rt}` (rep {c.get('rep')}, pin CPU {c.get('pin_cpu')}): `{json.dumps(c.get('checks'))}`")
    for rt, rows in R["rows"].items():
        L += ["", f"### Per task, `{rt}` vs `{base}`: ratios per condition; DiD ms = median over reps", "",
              "| Task | Group | A | B1 | B2 | B2p | DiD rootfs ms | DiD pin ms | base A − B2 ms |",
              "|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            b = (nc or {}).get("per_task_ms", {}).get(r["task"], {}).get("A_minus_B2", {}).get("median")
            L.append(f"| {r['task']} | {r['group']} | " + " | ".join(x(r[f'ratio_{c}']) for c in CONDS) +
                     f" | {neg(r['did_rootfs_ms'], 0)} | {neg(r['did_pin_ms'], 0)} | {neg(b, 0)} |")
    L += ["", "† negative, reported as measured (not clamped). DiD rootfs = (rt A − rt B2) − (base A − base B2); "
          "DiD pin = (rt B2 − rt B2p) − (base B2 − base B2p); shares are (ln gA − ln gX) / ln gA of the geomeans, "
          "pin share = (ln gB2 − ln gB2p) / ln gA. `n` lists the distinct per-condition task counts in a geomean.", ""]
    path.write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run", help="run directory under results/raw/ with relocate_agent.jsonl")
    ap.add_argument("--out", help="output directory (default: RUN_DIR/summary)")
    ap.add_argument("--exclude-task", action="append", default=[], metavar="TASK")
    ap.add_argument("--group", action="append", default=[], type=group, metavar="NAME=t1,t2,...")
    ap.add_argument("--base", default="runc-tmpfs")
    a = ap.parse_args()
    d = pathlib.Path(a.run)
    ag = load([d], "relocate_agent")
    if not ag:
        sys.exit(f"no relocate_agent.jsonl records in {d}")
    R = {"command": shlex.join(["results/analysis/relocate.py", *sys.argv[1:]]), "run": d.as_posix()}
    if (d / "host.json").exists():
        R["host"] = json.loads((d / "host.json").read_text())
    R.update(summarize(ag, a.base, a.exclude_task, dict(a.group)))
    chk = {}
    for r in sorted(load([d], "relocate_check"), key=lambda r: (r.get("rep") is None, r.get("rep") or 0)):
        chk.setdefault(r["runtime"], {k: r.get(k) for k in ("rep", "pin_cpu", "checks")})  # first rep per runtime
    R["checks"] = chk
    R["setup"] = {r["runtime"]: {k: r.get(k) for k in ("error", "reused", "mknod", "etc_skipped", "missing",
                                                       "fstype_root", "fstype_tmp", "nproc", "cpu_count", "setup_s")
                                 if k in r} for r in load([d], "relocate_setup")}
    out = pathlib.Path(a.out) if a.out else d / "summary"
    out.mkdir(parents=True, exist_ok=True)
    (out / "relocate.json").write_text(json.dumps(_rnd(R), indent=1, default=str), encoding="utf-8")
    write_md(R, out / "RELOCATE.md")
    print("wrote", out / "relocate.json", out / "RELOCATE.md")


if __name__ == "__main__":
    main()
