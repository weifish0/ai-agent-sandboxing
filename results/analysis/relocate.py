#!/usr/bin/env python3
"""Summarize a relocate run (Log 16): the 20 agent tasks under the four tier2x conditions.

    python3 results/analysis/relocate.py [--out DIR] [--exclude-task TASK ...] [--group NAME=t1,t2,...] \
        [--sensitivity-exclude TASK ...] [--base runc-tmpfs] results/raw/<relocate-run>

Conditions (benchmarks/workloads/residual_probe.py --mode tier2x): A = rootfs python3 (chroot "/"),
B1 = tier2's B (mini python3, no chroot), B2 = chroot into the mini root on /tmp (only the root differs from A),
B2p = B2 pinned to one CPU. Reads relocate_agent.jsonl (+ relocate_setup.jsonl, relocate_check.jsonl) and writes
relocate.json and RELOCATE.md into --out (default: RUN_DIR/summary).

Per (runtime, cond, task) the median wall time over reps of passing runs (ok=True); pass counts include every
run. Ratios are runtime / --base per condition, geomeans over the task set minus --exclude-task, overall and per
--group (tasks in no named group form the group "other"). Shares are in log terms of the A geomean:
rootfs_share = (ln gA - ln gB2) / ln gA, b1_share = the same with B1, pin_share = (ln gB2 - ln gB2p) / ln gA,
each computed on the tasks that have a ratio in every condition it uses (sizes under "n_share"); the per-condition
geomeans in the table use each condition's own task set. DiDs are paired within each runtime only (the runtimes ran
in different containers, so rep k of one runtime is unrelated to rep k of another): per rep, the A and B2 runs of
the same rep (both passing) give A - B2; DiD rootfs = median_rep(rt A - rt B2) - median_rep(base A - base B2), and
DiD pin likewise with B2 - B2p, in ms. --sensitivity-exclude TASK (repeatable) recomputes the geomeans and shares
with those tasks also removed (key "sensitivity"). Values are exact internally and rounded only when written.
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


def _key_rep(r):
    return (r.get("rep") is None, r.get("rep") if isinstance(r.get("rep"), int) else str(r.get("rep")))


def summarize(ag: list[dict], base: str, exclude: list[str], groups: dict[str, list[str]],
              sens_exclude: list[str] | None = None) -> dict:
    sens_exclude = list(sens_exclude or [])
    R: dict = {"base": base, "exclude_tasks": exclude,
               "errors": [{k: r.get(k) for k in ("runtime", "rep", "error")} for r in ag if "error" in r]}
    ag = [r for r in ag if "error" not in r]
    good = lambda r: bool(r.get("ok")) and r.get("wall_s") is not None  # noqa: E731
    walls = defaultdict(list)
    runs = defaultdict(lambda: defaultdict(list))  # (rt, task, rep) -> cond -> every run in file order
    ok = defaultdict(lambda: [0, 0])
    for r in ag:
        ok[(r["runtime"], r["cond"])][0] += bool(r.get("ok"))
        ok[(r["runtime"], r["cond"])][1] += 1
        if good(r):  # a fast crash must not look like a fast run
            walls[(r["runtime"], r["cond"], r["task"])].append(r["wall_s"])
        # failed runs are kept too, so the n-th run of one condition still pairs with the n-th run of another
        runs[(r["runtime"], r["task"], r.get("rep"))][r["cond"]].append(r)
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
    group_of = {t: next((g for g, ts in G.items() if t in ts), "(excluded)") for t in tasks}

    R["pass"] = {rt: {c: {"pass": ok[(rt, c)][0], "runs": ok[(rt, c)][1]} for c in CONDS} for rt in rts}
    R["per_task_s"] = {rt: {t: {c: med.get((rt, c, t)) for c in CONDS} for t in tasks} for rt in rts}
    R["per_task_n"] = {rt: {t: {c: len(walls.get((rt, c, t), [])) for c in CONDS} for t in tasks} for rt in rts}

    def within(rt, t, c1, c2):
        """c1 - c2 in ms within one runtime: runs of the same rep paired by position, both passing."""
        out = []
        for rep in reps:
            v = runs.get((rt, t, rep), {})
            out += [(a["wall_s"] - b["wall_s"]) * 1e3 for a, b in zip(v.get(c1, []), v.get(c2, []))
                    if good(a) and good(b)]
        return out

    def did_of(rt, t, c1, c2):
        """median_rep(rt c1 - rt c2) - median_rep(base c1 - base c2); each runtime paired in its own container."""
        x, b = _xstats(within(rt, t, c1, c2)), _xstats(within(base, t, c1, c2))
        return {"rt": x, "base": b, "did": _sub(x.get("median"), b.get("median"))}

    R["geomean"], R["did"], R["rows"] = {}, {}, {}
    sens_T = [t for t in T if t not in sens_exclude]
    for t in sens_exclude:
        if t not in T:
            print(f"warning: --sensitivity-exclude {t}: " + ("already excluded" if t in tasks else "not in the data"),
                  file=sys.stderr)
    if sens_exclude:
        R["sensitivity"] = {"excluded": sens_exclude}
    for rt in rts:
        if rt == base or base not in rts:
            continue
        ratio = {c: {t: med[(rt, c, t)] / med[(base, c, t)] for t in tasks
                     if med.get((rt, c, t)) and med.get((base, c, t))} for c in CONDS}
        did = {t: {"rootfs_ms": did_of(rt, t, "A", "B2"), "pin_ms": did_of(rt, t, "B2", "B2p")} for t in tasks}
        dmed = {t: {k: v["did"] for k, v in did[t].items()} for t in tasks}

        def geo(ts):
            e = {c: _gm([ratio[c][t] for t in ts if t in ratio[c]]) for c in CONDS}
            e["n_tasks"] = {c: sum(t in ratio[c] for t in ts) for c in CONDS}
            # shares compare geomeans over one common task set: tasks with a ratio in every condition used
            both = lambda *cs: [t for t in ts if all(t in ratio[c] for c in cs)]  # noqa: E731
            gm_on = lambda c, sub: _gm([ratio[c][t] for t in sub])  # noqa: E731
            sr, sb, sp = both("A", "B2"), both("A", "B1"), both("A", "B2", "B2p")
            e["rootfs_share"] = _log_share(gm_on("A", sr), gm_on("B2", sr)) if sr else None
            e["b1_share"] = _log_share(gm_on("A", sb), gm_on("B1", sb)) if sb else None
            e["pin_share"] = _pin_share(gm_on("A", sp), gm_on("B2", sp), gm_on("B2p", sp)) if sp else None
            e["n_share"] = {"rootfs": len(sr), "b1": len(sb), "pin": len(sp)}
            e["residual_after_both"] = e["B2p"]
            return e

        def dsum(ts):
            return {"rootfs_ms": _sum(dmed[t]["rootfs_ms"] for t in ts),
                    "pin_ms": _sum(dmed[t]["pin_ms"] for t in ts),
                    "n_tasks_rootfs": sum(dmed[t]["rootfs_ms"] is not None for t in ts),
                    "n_tasks_pin": sum(dmed[t]["pin_ms"] is not None for t in ts)}
        R["geomean"][rt] = {**geo(T), "groups": {g: geo(ts) for g, ts in G.items()}}
        R["did"][rt] = {"per_task": did, "sum": {"all": dsum(T), **{g: dsum(ts) for g, ts in G.items()}}}
        R["rows"][rt] = [{"task": t, "group": group_of[t], **{f"ratio_{c}": ratio[c].get(t) for c in CONDS},
                          "did_rootfs_ms": dmed[t]["rootfs_ms"], "did_pin_ms": dmed[t]["pin_ms"]} for t in tasks]
        if sens_exclude:
            R["sensitivity"][rt] = {"all": geo(sens_T),
                                    **{g: geo([t for t in ts if t not in sens_exclude]) for g, ts in G.items()}}

    if base in rts:  # negative control: the base itself, where relocating the root should change ~nothing
        nc = {t: {"A_minus_B2": _xstats(within(base, t, "A", "B2")),
                  "A_minus_B1": _xstats(within(base, t, "A", "B1"))} for t in tasks}
        R["negative_control"] = {"runtime": base, "per_task_ms": nc,
                                 "sum_ms": {k: _sum(nc[t][k].get("median") for t in T)
                                            for k in ("A_minus_B2", "A_minus_B1")},
                                 "n_tasks": {k: sum(nc[t][k]["n"] > 0 for t in T)
                                             for k in ("A_minus_B2", "A_minus_B1")}}
    return R


def checks(rows: list[dict]) -> dict:
    """Per runtime: the first rep's check record, and whether every rep saw the same (pin_cpu, checks)."""
    by_rt = defaultdict(list)
    for r in sorted(rows, key=_key_rep):
        by_rt[r["runtime"]].append(r)
    out = {}
    for rt, rs in by_rt.items():
        sig = lambda r: (r.get("pin_cpu"), r.get("checks"), r.get("error"))  # noqa: E731
        diff = [r.get("rep") for r in rs[1:] if sig(r) != sig(rs[0])]
        out[rt] = {**{k: rs[0].get(k) for k in ("rep", "pin_cpu", "checks")},
                   **({"error": rs[0]["error"]} if "error" in rs[0] else {}),
                   "n_reps": len(rs), "consistent": not diff, "differing_reps": diff}
    return out


def write_md(R: dict, path: pathlib.Path) -> None:
    base, G = R["base"], R["groups"]
    fmt_num = lambda v, nd=2: "—" if v is None else f"{v:.{nd}f}" + (" †" if v < 0 else "")  # noqa: E731
    fmt_ratio = lambda v: "—" if v is None else f"{v:.2f}×"  # noqa: E731

    def n_cell(ge):
        n = sorted(set(ge["n_tasks"].values()))
        s = ge["n_share"]
        return "/".join(map(str, n)) + f" ({s['rootfs']}/{s['b1']}/{s['pin']})"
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
          "| Runtime | Group | n (shares) | A | B1 | B2 | B2p | rootfs share | B1 share | pin share "
          "| Σ DiD rootfs ms | Σ DiD pin ms |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for rt, e in R["geomean"].items():
        S = R["did"][rt]["sum"]
        for g, ge in [("all", e)] + list(e["groups"].items()):
            L.append(f"| `{rt}` | {g} | {n_cell(ge)} | " + " | ".join(fmt_ratio(ge[c]) for c in CONDS) +
                     f" | {fmt_num(ge['rootfs_share'])} | {fmt_num(ge['b1_share'])} | {fmt_num(ge['pin_share'])}"
                     f" | {fmt_num(S[g]['rootfs_ms'], 0)} | {fmt_num(S[g]['pin_ms'], 0)} |")
    L += ["", "Groups: " + "; ".join(f"{g} = " + (", ".join(f"`{t}`" for t in ts) or "—") for g, ts in G.items())]
    sens = R.get("sensitivity")
    if sens:
        ex = ", ".join(f"`{t}`" for t in sens["excluded"])
        L += ["", f"## Sensitivity: also excluding {ex}", "",
              "| Runtime | Group | n (shares) | A | B1 | B2 | B2p | rootfs share | B1 share | pin share |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for rt, gs in sens.items():
            if rt == "excluded":
                continue
            for g, ge in gs.items():
                L.append(f"| `{rt}` | {g} | {n_cell(ge)} | " + " | ".join(fmt_ratio(ge[c]) for c in CONDS) +
                         f" | {fmt_num(ge['rootfs_share'])} | {fmt_num(ge['b1_share'])} | {fmt_num(ge['pin_share'])} |")
    L += ["", "## Pass counts (all runs)", "", "| Runtime | " + " | ".join(CONDS) + " |", "|---|" + "---|" * len(CONDS)]
    for rt, p in R["pass"].items():
        L.append(f"| `{rt}` | " + " | ".join(f"{p[c]['pass']}/{p[c]['runs']}" for c in CONDS) + " |")
    L.append("")
    for e in R["errors"]:
        L.append(f"- Error: `{e['runtime']}` rep {e['rep']}: {str(e['error'])[-120:]!r}")
    nc = R.get("negative_control")
    if nc:
        L += ["", f"## Negative control (`{nc['runtime']}`, paired within each rep, ms)", "",
              f"- Σ over tasks of median (A − B2): {fmt_num(nc['sum_ms']['A_minus_B2'], 0)} "
              f"({nc['n_tasks']['A_minus_B2']} tasks)",
              f"- Σ over tasks of median (A − B1): {fmt_num(nc['sum_ms']['A_minus_B1'], 0)} "
              f"({nc['n_tasks']['A_minus_B1']} tasks)", ""]
    L += ["## Setup and checks", ""]
    for rt, s in R.get("setup", {}).items():
        if s.get("error"):
            L.append(f"- Setup `{rt}`: error {str(s['error'])[-200:]!r}")
        else:
            mk = s.get("mknod")
            mk = ", ".join(f"{k} {v}" for k, v in mk.items()) if isinstance(mk, dict) else "—" if mk is None else str(mk)
            lst = lambda v: "—" if v is None else (", ".join(f"`{i}`" for i in v) or "none")  # noqa: E731
            L.append(f"- Setup `{rt}`: mknod {mk}; etc_skipped {lst(s.get('etc_skipped'))}; "
                     f"missing {lst(s.get('missing'))}" + (" (reused root)" if s.get("reused") else ""))
    for rt, c in R.get("checks", {}).items():
        st_ = (f"consistent across {c['n_reps']} rep" + "s" * (c["n_reps"] != 1) if c["consistent"] else
               f"**differs from rep {c.get('rep')} in reps {', '.join(map(str, c['differing_reps']))}**")
        L.append(f"- Checks `{rt}` (rep {c.get('rep')}, pin CPU {c.get('pin_cpu')}; {st_}): "
                 + (f"error {str(c['error'])[-120:]!r}" if c.get("error") else f"`{json.dumps(c.get('checks'))}`"))
    for rt, rows in R["rows"].items():
        L += ["", f"### Per task, `{rt}` vs `{base}`: ratios per condition; DiD ms (see footnote)", "",
              "| Task | Group | A | B1 | B2 | B2p | DiD rootfs ms | DiD pin ms | base A − B2 ms |",
              "|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            b = (nc or {}).get("per_task_ms", {}).get(r["task"], {}).get("A_minus_B2", {}).get("median")
            L.append(f"| {r['task']} | {r['group']} | " + " | ".join(fmt_ratio(r[f'ratio_{c}']) for c in CONDS) +
                     f" | {fmt_num(r['did_rootfs_ms'], 0)} | {fmt_num(r['did_pin_ms'], 0)} | {fmt_num(b, 0)} |")
    L += ["", "† negative, reported as measured (not clamped). DiD rootfs = median_rep(rt A − rt B2) − "
          "median_rep(base A − base B2), each runtime paired within its own container; DiD pin likewise with "
          "B2 − B2p. Shares are (ln gA − ln gX) / ln gA of the geomeans, pin share = (ln gB2 − ln gB2p) / ln gA, "
          "each over the tasks with a ratio in every condition it uses. `n (shares)` lists the distinct "
          "per-condition task counts in a geomean, then the task counts behind the rootfs / B1 / pin shares.", ""]
    path.write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run", help="run directory under results/raw/ with relocate_agent.jsonl")
    ap.add_argument("--out", help="output directory (default: RUN_DIR/summary)")
    ap.add_argument("--exclude-task", action="append", default=[], metavar="TASK")
    ap.add_argument("--group", action="append", default=[], type=group, metavar="NAME=t1,t2,...")
    ap.add_argument("--sensitivity-exclude", action="append", default=[], metavar="TASK",
                    help="also report geomeans and shares with TASK removed (repeatable)")
    ap.add_argument("--base", default="runc-tmpfs")
    a = ap.parse_args()
    d = pathlib.Path(a.run)
    ag = load([d], "relocate_agent")
    if not ag:
        sys.exit(f"no relocate_agent.jsonl records in {d}")
    R = {"command": shlex.join(["results/analysis/relocate.py", *sys.argv[1:]]), "run": d.as_posix()}
    if (d / "host.json").exists():
        R["host"] = json.loads((d / "host.json").read_text())
    R.update(summarize(ag, a.base, a.exclude_task, dict(a.group), a.sensitivity_exclude))
    R["checks"] = checks(load([d], "relocate_check"))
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
