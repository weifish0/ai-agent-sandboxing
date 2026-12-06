#!/usr/bin/env python3
"""Summarize one-variable-at-a-time ablation runs (storage path, vCPU sizing, gVisor overlay).

    python3 results/analysis/ablation.py [--out DIR] [--exclude-task TASK ...] [--per-command TASK=N ...] \
        results/raw/<ablation-run> [more runs...]

Writes ablation.json and ABLATION.md into --out (default: results/). Kept separate from analyze.py so the
headline summary.json / RESULTS.md (built from perf-n2s8) is not touched. Slowdowns are computed against the
runc rows *of the same run*, never against an older campaign. Reuses analyze.py's statistics helpers.

Options that only affect the residual section (runs with residual.jsonl / residual_agent.jsonl):
  --exclude-task TASK   repeatable. In addition to the full-set tier 2 numbers, also report the tier 2 geomeans
                        vs the base and the log share of the gap, (ln gA - ln gB) / ln gA, over the task set
                        minus every named task (key "excluding").
  --per-command TASK=N  repeatable. For a task that runs N commands, report the B-condition gap per command,
                        (rt_B - base_B) / N, in ms (key "per_command_B_gap_ms"), next to tier 1 sh H-a.
Residual numbers are computed at full precision and rounded only when written (3 dp in JSON, 4 dp for
per-task medians). Tier 2 timings use passing runs (ok=True) only; pass counts include every run.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analyze import geomean, load, q, stats  # noqa: E402

# Preferred row order; any other runtime found in the data is appended after these.
ORDER = ["runc", "runc-tmpfs", "runc-hostvol",
         "kata-clh", "kata-clh-tmpfs", "kata-clh-fs-always", "kata-clh-fs-always-tmpfs", "kata-clh-blkvol",
         "kata-clh-2vcpu", "kata-dragonball-tmpfs",
         "runsc", "runsc-overlay-memory", "runsc-overlay-none",
         "firecracker"]
WHAT = {"runc": "baseline (overlay2 rootfs)", "runc-tmpfs": "/work + /tmp on tmpfs",
        "runc-hostvol": "/work + /tmp bind-mounted host dirs (ext4)",
        "kata-clh": "baseline (virtio-fs, cache=auto)", "kata-clh-tmpfs": "/work + /tmp on guest tmpfs",
        "kata-clh-fs-always": "virtio-fs cache=always",
        "kata-clh-fs-always-tmpfs": "virtio-fs cache=always + /work, /tmp on guest tmpfs",
        "kata-dragonball-tmpfs": "Dragonball VMM (built-in virtio-fs) + /work, /tmp on guest tmpfs",
        "kata-clh-blkvol": "/work + /tmp on virtio-blk ext4 (direct volume)",
        "kata-clh-2vcpu": "overhead_vcpus=0: guest sees 2 vCPUs",
        "runsc": "baseline (overlay2 root:self, /tmp tmpfs)", "runsc-overlay-memory": "overlay2 root:memory",
        "runsc-overlay-none": "overlay2 none (gofer rootfs)", "firecracker": "raw Firecracker, virtio-blk"}
# residual suite (benchmarks/workloads/residual_probe.py): A = rootfs, B = copy on /tmp/mini (guest tmpfs).
RES_BASE = "runc-tmpfs"
RES_METRICS = ["py_bare_ms", "py_start_ms", "py_import_ms", "sh_mode0_ms", "sh_mode1_ms", "sh_mode2_ms",
               "sh_mode3_ms", "exec_true_ms", "open_close_us"]


def by_rt(rows, key, filt=lambda r: True) -> dict:
    g = defaultdict(list)
    for r in rows:
        if filt(r):
            g[r["runtime"]].append(key(r))
    return {rt: stats(v) for rt, v in g.items()}


def per_command(spec: str) -> tuple[str, int]:
    task, _, n = spec.partition("=")
    if not task or not n.isdigit() or int(n) <= 0:
        raise argparse.ArgumentTypeError(f"expected TASK=N with N > 0, got {spec!r}")
    return task, int(n)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("runs", nargs="+", help="run directories under results/raw/")
    ap.add_argument("--out", default=str(pathlib.Path(__file__).resolve().parents[1]),
                    help="output directory for ablation.json and ABLATION.md (default: results/)")
    ap.add_argument("--exclude-task", action="append", default=[], metavar="TASK")
    ap.add_argument("--per-command", action="append", default=[], type=per_command, metavar="TASK=N")
    a = ap.parse_args()
    dirs = [pathlib.Path(d) for d in a.runs]
    opts = "".join(f" --exclude-task {t}" for t in a.exclude_task) + \
        "".join(f" --per-command {t}={n}" for t, n in a.per_command)
    S: dict = {"runs": [d.as_posix() for d in dirs],
               "hosts": [json.loads((d / "host.json").read_text()) for d in dirs if (d / "host.json").exists()]}
    sb = load(dirs, "sysbench")
    S["sysbench_ns"] = {m: by_rt(sb, lambda r, m=m: r.get(m), lambda r, m=m: m in r)
                        for m in ("getpid_ns", "open_close_ns", "stat_ns", "read_4k_ns", "fork_wait_ns",
                                  "pipe_pingpong_ns", "mmap_touch_1MiB_ns")}
    fo = load(dirs, "fileops")
    S["fileops_us"] = {m: by_rt(fo, lambda r, m=m: r[m]) for m in
                       ("create_per_file_us", "stat_per_file_us", "read_per_file_us", "delete_per_file_us")}
    fio = load(dirs, "fio")
    S["fio"] = {j: by_rt(fio, lambda r, j=j: r["iops"] if j == "rand_read_4k" else r["bw_MiBps"],
                         lambda r, j=j: r["job"] == j) for j in ("seq_write", "seq_read", "rand_read_4k")}
    S["pip_install_s"] = by_rt(load(dirs, "pip"), lambda r: r["pip_install_s"])
    cs = load(dirs, "coldstart")
    S["coldstart_ms"] = by_rt(cs, lambda r: r["ms"], lambda r: r.get("probe") == "alpine_true" and r.get("rc", 0) == 0)
    S["coldstart_python_print_ms"] = by_rt(cs, lambda r: r["ms"],
                                           lambda r: r.get("probe") == "python_print" and r.get("rc", 0) == 0)
    dens = load(dirs, "density")
    S["density_mem_MiB"] = by_rt(dens, lambda r: r["mem_per_sandbox_MiB"])
    S["density_launch10_s"] = by_rt(dens, lambda r: r["launch_all_s"])

    ag = load(dirs, "agent")
    per = defaultdict(lambda: defaultdict(list))
    ok = defaultdict(lambda: [0, 0])
    for r in ag:
        if r.get("wall_s") is not None:
            per[r["runtime"]][r["task"]].append(r["wall_s"])
        ok[r["runtime"]][0] += bool(r.get("ok"))
        ok[r["runtime"]][1] += 1
    med = {rt: {t: st.median(v) for t, v in ts.items()} for rt, ts in per.items()}
    base = med.get("runc", {})
    S["agent"] = {}
    for rt, m in med.items():
        slow = {t: m[t] / base[t] for t in m if t in base and base[t] > 0}
        S["agent"][rt] = {"total_s": round(sum(m.values()), 3), "pass": ok[rt][0], "runs": ok[rt][1],
                          "geomean_slowdown_vs_runc": round(geomean(list(slow.values())), 3) if slow else None,
                          "small_files_vs_runc": round(slow["small_files"], 2) if "small_files" in slow else None,
                          "per_task_s": {t: round(v, 4) for t, v in sorted(m.items())}}

    res, ra = load(dirs, "residual"), load(dirs, "residual_agent")
    if res or ra:  # key only present when the residual suite ran, so older runs regenerate byte-identically
        S["residual"] = residual(res, ra, a.exclude_task, dict(a.per_command))
    seen = {r["runtime"] for rows in (sb, fo, fio, cs, dens, ag, res, ra) for r in rows}
    S["order"] = [rt for rt in ORDER if rt in seen] + sorted(seen - set(ORDER) - {"native"})
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    J = dict(S)  # the residual section is kept exact in S (for the Markdown) and rounded only here
    if "residual" in J:
        J["residual"] = _rnd(J["residual"])
    (out / "ablation.json").write_text(json.dumps(J, indent=1, default=str), encoding="utf-8")
    write_md(S, out / "ABLATION.md", "results/analysis/ablation.py" + opts)
    print("wrote", out / "ablation.json", out / "ABLATION.md")


def _med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def _sub(a, b):
    return None if a is None or b is None else a - b


def _xstats(xs) -> dict:
    """analyze.stats() without the rounding (same keys); _rnd() rounds it to the same 3 dp on output."""
    xs = [x for x in xs if x is not None]
    return {"median": st.median(xs), "p25": q(xs, .25), "p75": q(xs, .75), "p95": q(xs, .95),
            "n": len(xs)} if xs else {"n": 0}


FOUR_DP = {"per_task_s"}  # raw wall_s has 4 dp; keep it


def _rnd(o, nd=3):
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, dict):
        return {k: _rnd(v, 4 if k in FOUR_DP else nd) for k, v in o.items()}
    if isinstance(o, list):
        return [_rnd(v, nd) for v in o]
    return o


def _gm(xs):
    return geomean(xs) if xs else None


def _log_share(ga, gb):
    """(ln gA - ln gB) / ln gA: the part of the A slowdown, in log terms, that B removes."""
    if not ga or not gb or ga <= 0 or gb <= 0 or math.log(ga) == 0:
        return None
    return (math.log(ga) - math.log(gb)) / math.log(ga)


def residual(res: list[dict], ra: list[dict], exclude: list[str] | None = None,
             per_cmd: dict[str, int] | None = None) -> dict:
    """Same-session double differences against RES_BASE. Negative components are reported as is and listed
    under "negative"; nothing is clamped or used to correct another number. Values are exact here; the
    caller rounds them (_rnd) when writing JSON."""
    exclude, per_cmd = list(exclude or []), dict(per_cmd or {})
    R: dict = {"base": RES_BASE, "tier1": {}, "pingpong": {}, "tier2": {}, "negative": []}
    if exclude:
        R["exclude_tasks"] = exclude
    if per_cmd:
        R["per_command"] = per_cmd
    neg = lambda label, v: R["negative"].append(f"{label}={round(v, 3)}") if v is not None and v < 0 else None  # noqa: E731
    res = [r for r in res if "error" not in r]
    rts = sorted({r["runtime"] for r in res})
    for rt in rts:
        rows = [r for r in res if r["runtime"] == rt]
        R["tier1"][rt] = {m: {"A": _xstats([r.get(f"{m}_A") for r in rows]),
                              "B": _xstats([r.get(f"{m}_B") for r in rows]),
                              "A_minus_B": _xstats([_sub(r.get(f"{m}_A"), r.get(f"{m}_B")) for r in rows])}
                          for m in RES_METRICS}
        R["tier1"][rt]["failures"] = sum(r.get("failures", 0) for r in rows)
        R["pingpong"][rt] = {"same_us": _xstats([r.get("pingpong_same_cpu_us") for r in rows]),
                             "cross_us": _xstats([r.get("pingpong_cross_cpu_us") for r in rows]),
                             "cross_minus_same_us": _xstats([_sub(r.get("pingpong_cross_cpu_us"),
                                                                  r.get("pingpong_same_cpu_us")) for r in rows]),
                             "errors": sorted({r["pingpong_error"] for r in rows if r.get("pingpong_error")})}
    T, P = R["tier1"], R["pingpong"]
    med = lambda s: s.get("median") if s else None  # noqa: E731
    for rt in rts:
        if rt == RES_BASE or RES_BASE not in T:
            continue
        for m in RES_METRICS:
            d = {"H_a": _sub(med(T[rt][m]["A_minus_B"]), med(T[RES_BASE][m]["A_minus_B"])),
                 "nonrootfs": _sub(med(T[rt][m]["B"]), med(T[RES_BASE][m]["B"]))}
            T[rt][m]["vs_base"] = d
            for k, v in d.items():
                neg(f"tier1 {rt} {m} {k}", v)
        P[rt]["cross_minus_same_vs_base_us"] = _sub(med(P[rt]["cross_minus_same_us"]),
                                                    med(P.get(RES_BASE, {}).get("cross_minus_same_us")))
        neg(f"pingpong {rt} cross_minus_same_vs_base_us", P[rt]["cross_minus_same_vs_base_us"])

    ra = [r for r in ra if "error" not in r]
    good = lambda r: bool(r.get("ok")) and r.get("wall_s") is not None  # noqa: E731
    walls, reps = defaultdict(list), defaultdict(lambda: {"A": [], "B": []})
    ok = defaultdict(lambda: [0, 0])
    for r in ra:
        if good(r):  # timings use passing runs only; a fast crash must not look like a fast run
            walls[(r["runtime"], r["cond"], r["task"])].append(r["wall_s"])
        reps[(r["runtime"], r["task"], r.get("rep"))][r["cond"]].append(r)
        ok[(r["runtime"], r["cond"])][0] += bool(r.get("ok"))
        ok[(r["runtime"], r["cond"])][1] += 1
    paired = defaultdict(list)  # (rt, task) -> per-rep A - B, both runs passing (same pairing as tier 1)
    for (rt, t, _), v in reps.items():
        paired[(rt, t)] += [a["wall_s"] - b["wall_s"] for a, b in zip(v["A"], v["B"]) if good(a) and good(b)]
    m2 = {k: _med(v) for k, v in walls.items()}
    tasks = sorted({r["task"] for r in ra})
    kept = [t for t in tasks if t not in exclude]
    for t in exclude:
        if t not in tasks:
            print(f"warning: --exclude-task {t}: no such task in the tier 2 data", file=sys.stderr)
    base = {c: {t: m2.get((RES_BASE, c, t)) for t in tasks} for c in "AB"}
    for rt in sorted({r["runtime"] for r in ra}):
        cur = {c: {t: m2.get((rt, c, t)) for t in tasks} for c in "AB"}
        e: dict = {"prefix_B": sorted({r.get("prefix_B") for r in ra if r["runtime"] == rt and r.get("prefix_B")}),
                   "outside_maps_B": sorted({p for r in ra if r["runtime"] == rt for p in r.get("outside_maps_B") or []})}
        slow = {c: {t: cur[c][t] / base[c][t] for t in tasks if cur[c][t] and base[c][t]} for c in "AB"}
        for c in "AB":
            vals = [v for v in cur[c].values() if v is not None]
            e[f"total_s_{c}"] = sum(vals) if vals else None
            e[f"pass_{c}"], e[f"runs_{c}"] = ok[(rt, c)]
            e[f"geomean_vs_base_{c}"] = _gm(list(slow[c].values()))
        e["per_task_s"] = {t: {"A": cur["A"][t], "B": cur["B"][t]} for t in tasks}
        if rt != RES_BASE and any(base["A"].values()):
            did = {t: _sub(_med(paired[(rt, t)]), _med(paired[(RES_BASE, t)])) for t in tasks}
            gap = {t: _sub(cur["A"][t], base["A"][t]) for t in tasks}
            both = [t for t in tasks if did[t] is not None and gap[t] is not None]
            e["did_s"] = did    # median_rep(rt_A - rt_B) - median_rep(base_A - base_B): rootfs-loading share
            e["gap_s"] = gap    # rt_A - base_A (medians): the whole per-task gap
            e["sum_tasks_n"] = len(both)  # sums and share use only tasks where both did_s and gap_s exist
            e["did_sum_s"] = sum(did[t] for t in both) if both else None
            e["gap_sum_s"] = sum(gap[t] for t in both) if both else None
            e["did_share_of_gap"] = e["did_sum_s"] / e["gap_sum_s"] if both and e["gap_sum_s"] else None
            for t, v in did.items():
                neg(f"tier2 {rt} {t} did_s", v)
            for k in ("gap_sum_s", "did_sum_s", "did_share_of_gap"):
                neg(f"tier2 {rt} {k}", e[k])
            e["log_share_of_gap"] = _log_share(e["geomean_vs_base_A"], e["geomean_vs_base_B"])
            neg(f"tier2 {rt} log_share_of_gap", e["log_share_of_gap"])
            if exclude:
                x = {"tasks": exclude, "n_tasks": len(kept)}
                for c in "AB":
                    x[f"geomean_vs_base_{c}"] = _gm([slow[c][t] for t in kept if t in slow[c]])
                x["log_share_of_gap"] = _log_share(x["geomean_vs_base_A"], x["geomean_vs_base_B"])
                neg(f"tier2 {rt} excluding log_share_of_gap", x["log_share_of_gap"])
                e["excluding"] = x
            if per_cmd:
                e["per_command_B_gap_ms"] = {
                    t: {"commands": n, "gap_ms": None if (g := _sub(cur["B"].get(t), base["B"].get(t))) is None
                        else g / n * 1e3} for t, n in per_cmd.items()}
                for t, v in e["per_command_B_gap_ms"].items():
                    neg(f"tier2 {rt} {t} per_command_B_gap_ms", v["gap_ms"])
        R["tier2"][rt] = e
    return R


def fmt(s, key="median", nd=1) -> str:
    return "—" if not s or s.get("n", 0) == 0 else f"{s[key]:.{nd}f}"


def write_md(S: dict, path: pathlib.Path, gen: str = "results/analysis/ablation.py") -> None:
    L = ["# Ablation results", "",
         f"Generated by `{gen}` from " + ", ".join(f"`{r}`" for r in S["runs"]) +
         ". Medians (n per cell in `ablation.json`). Each variant changes one setting relative to its baseline; "
         "slowdowns are against runc **from the same run**.", ""]
    for h in S["hosts"]:
        L.append(f"- Host: GCE `{h.get('gce_machine_type')}`, kernel `{h.get('kernel')}`, {h.get('kata')}, "
                 f"{h.get('runsc')}, commit `{str(h.get('git_commit'))[:10]}`")
    L.append("")

    def table(title, cols):
        rows = [rt for rt in S["order"] if any(f(rt) != "—" for _, f in cols)]
        if not rows:
            return
        L.extend([f"## {title}", "", "| Runtime | Change | " + " | ".join(c for c, _ in cols) + " |",
                  "|---|---|" + "---|" * len(cols)])
        for rt in rows:
            L.append(f"| `{rt}` | {WHAT.get(rt, '')} | " + " | ".join(f(rt) for _, f in cols) + " |")
        L.append("")

    F, SB = S["fileops_us"], S["sysbench_ns"]
    table("File metadata (fileops, µs per file) and syscalls (ns/op)", [
        ("create", lambda rt: fmt(F["create_per_file_us"].get(rt))),
        ("stat", lambda rt: fmt(F["stat_per_file_us"].get(rt))),
        ("read", lambda rt: fmt(F["read_per_file_us"].get(rt))),
        ("delete", lambda rt: fmt(F["delete_per_file_us"].get(rt))),
        ("open_close ns*", lambda rt: fmt(SB["open_close_ns"].get(rt), nd=0)),
        ("stat ns*", lambda rt: fmt(SB["stat_ns"].get(rt), nd=0))])
    table("fio and pip install", [
        ("seq write MiB/s", lambda rt: fmt(S["fio"]["seq_write"].get(rt), nd=0)),
        ("seq read MiB/s", lambda rt: fmt(S["fio"]["seq_read"].get(rt), nd=0)),
        ("4k rand read IOPS", lambda rt: fmt(S["fio"]["rand_read_4k"].get(rt), nd=0)),
        ("pip install s", lambda rt: fmt(S["pip_install_s"].get(rt), nd=2))])
    A = S["agent"]
    table("AI-agent workload (20 programs)", [
        ("sum of medians s", lambda rt: f"{A[rt]['total_s']:.2f}" if rt in A else "—"),
        ("geomean vs runc", lambda rt: f"{A[rt]['geomean_slowdown_vs_runc']:.2f}×"
         if rt in A and A[rt]["geomean_slowdown_vs_runc"] else "—"),
        ("small_files vs runc", lambda rt: f"{A[rt]['small_files_vs_runc']:.2f}×"
         if rt in A and A[rt]["small_files_vs_runc"] else "—"),
        ("PASS", lambda rt: f"{A[rt]['pass']}/{A[rt]['runs']}" if rt in A else "—")])
    table("Cold start and density", [
        ("alpine `true` p50 ms", lambda rt: fmt(S["coldstart_ms"].get(rt))),
        ("alpine p95 ms", lambda rt: fmt(S["coldstart_ms"].get(rt), "p95")),
        ("python print p50 ms", lambda rt: fmt(S["coldstart_python_print_ms"].get(rt))),
        ("launch 10 concurrent s", lambda rt: fmt(S["density_launch10_s"].get(rt), nd=3)),
        ("host MiB / idle sandbox", lambda rt: fmt(S["density_mem_MiB"].get(rt)))])
    if SB["open_close_ns"] or SB["stat_ns"]:  # the footnote belongs to the "ns*" columns above
        L += ["\\* `sysbench` opens and stats `/etc/hostname`, a file Docker bind-mounts from the host, so it is "
              "shared with the guest even when `/work` and `/tmp` move to tmpfs or a block volume.", ""]
    if "residual" in S:
        residual_md(S, L, table)
    path.write_text("\n".join(L), encoding="utf-8")


def residual_md(S: dict, L: list, table) -> None:
    R, SB = S["residual"], S["sysbench_ns"]
    T, P, T2, base = R["tier1"], R["pingpong"], R["tier2"], R["base"]
    neg = lambda v, nd=2: "—" if v is None else f"{v:.{nd}f}" + (" †" if v < 0 else "")  # noqa: E731
    short = {"py_bare_ms": "py -I -S", "py_start_ms": "py start", "py_import_ms": "py import",
             "sh_mode0_ms": "sh 0", "sh_mode1_ms": "sh 1", "sh_mode2_ms": "sh 2", "sh_mode3_ms": "sh 3",
             "exec_true_ms": "exec true", "open_close_us": "open_close µs"}

    def ab(rt, m):
        t = T.get(rt, {}).get(m)
        return "—" if not t or not t["A"].get("n") else f"{fmt(t['A'], nd=2)} / {fmt(t['B'], nd=2)}"

    def vs(rt, m, k):
        return neg(T.get(rt, {}).get(m, {}).get("vs_base", {}).get(k))
    table("Residual tier 1: rootfs (A) / mini root on /tmp (B), ms unless noted (chroot in both)",
          [(short[m], lambda rt, m=m: ab(rt, m)) for m in RES_METRICS])
    table(f"Residual tier 1: H-a = (A−B) − (A−B of `{base}`), ms unless noted",
          [(short[m], lambda rt, m=m: vs(rt, m, "H_a")) for m in RES_METRICS])
    table(f"Residual tier 1: non-rootfs part = B − B of `{base}`, ms unless noted",
          [(short[m], lambda rt, m=m: vs(rt, m, "nonrootfs")) for m in RES_METRICS])
    hb = [("same CPU", lambda rt: fmt(P.get(rt, {}).get("same_us"), nd=2)),
          ("cross CPU", lambda rt: fmt(P.get(rt, {}).get("cross_us"), nd=2)),
          ("cross − same", lambda rt: fmt(P.get(rt, {}).get("cross_minus_same_us"), nd=2)),
          (f"vs `{base}`", lambda rt: neg(P.get(rt, {}).get("cross_minus_same_vs_base_us")))]
    sbcols = [(c, lambda rt, m=m: fmt(SB[m].get(rt), nd=0)) for c, m in
              (("sysbench pingpong ns", "pipe_pingpong_ns"), ("sysbench mmap 1 MiB ns", "mmap_touch_1MiB_ns")) if SB[m]]
    table("Residual H-b: pinned pipe ping-pong, µs per round trip" +
          (" (sysbench columns: unpinned, same run dirs)" if sbcols else ""), hb + sbcols)
    g = lambda rt, k, f: f(T2[rt][k]) if rt in T2 and T2[rt].get(k) is not None else "—"  # noqa: E731
    ntask = max((len(e["per_task_s"]) for e in T2.values()), default=0)
    table(f"Residual tier 2: {ntask} agent tasks, A = rootfs python3, B = /tmp/mini python3 (no chroot); "
          "timings from passing runs only", [
              ("sum A s", lambda rt: g(rt, "total_s_A", lambda v: f"{v:.2f}")),
              ("sum B s", lambda rt: g(rt, "total_s_B", lambda v: f"{v:.2f}")),
              (f"geomean A vs `{base}`", lambda rt: g(rt, "geomean_vs_base_A", lambda v: f"{v:.2f}×")),
              (f"geomean B vs `{base}`", lambda rt: g(rt, "geomean_vs_base_B", lambda v: f"{v:.2f}×")),
              ("log share", lambda rt: g(rt, "log_share_of_gap", neg)),
              ("Σ gap s", lambda rt: g(rt, "gap_sum_s", neg)),
              ("Σ H-a s", lambda rt: g(rt, "did_sum_s", neg)),
              ("H-a share", lambda rt: g(rt, "did_share_of_gap", neg)),
              ("PASS A", lambda rt: f"{T2[rt]['pass_A']}/{T2[rt]['runs_A']}" if rt in T2 else "—"),
              ("PASS B", lambda rt: f"{T2[rt]['pass_B']}/{T2[rt]['runs_B']}" if rt in T2 else "—")])
    if R.get("exclude_tasks"):
        x = lambda rt, k, f: f(T2[rt]["excluding"][k]) if T2.get(rt, {}).get("excluding", {}).get(k) is not None else "—"  # noqa: E731
        table("Residual tier 2 excluding " + ", ".join(f"`{t}`" for t in R["exclude_tasks"]) +
              f" ({ntask - len(R['exclude_tasks'])} tasks)", [
                  (f"geomean A vs `{base}`", lambda rt: x(rt, "geomean_vs_base_A", lambda v: f"{v:.2f}×")),
                  (f"geomean B vs `{base}`", lambda rt: x(rt, "geomean_vs_base_B", lambda v: f"{v:.2f}×")),
                  ("log share", lambda rt: x(rt, "log_share_of_gap", neg))])
    for t, n in R.get("per_command", {}).items():
        pc = lambda rt, t=t: neg(T2.get(rt, {}).get("per_command_B_gap_ms", {}).get(t, {}).get("gap_ms"))  # noqa: E731
        table(f"Residual: tier 2 B gap per command of `{t}` ({n} commands) vs tier 1 sh H-a, ms", [
            (f"`{t}` (B − B of `{base}`) / {n}", pc)] +
            [(f"tier 1 {short[m]} H-a", lambda rt, m=m: vs(rt, m, "H_a")) for m in RES_METRICS if m.startswith("sh_")])
    rts = [rt for rt in S["order"] if "did_s" in T2.get(rt, {})]
    if rts:
        tasks = sorted(next(iter(T2[rt]["did_s"] for rt in rts)))
        L.extend([f"### Tier 2 per-task H-a, ms: median over reps of (A−B) − the same for `{base}`", "",
                  "| Task | " + " | ".join(f"`{rt}`" for rt in rts) + " |", "|---|" + "---|" * len(rts)])
        for t in tasks:
            L.append(f"| {t} | " + " | ".join(neg(None if T2[rt]["did_s"].get(t) is None
                                                    else T2[rt]["did_s"][t] * 1e3, 0) for rt in rts) + " |")
        L.append("")
    L += ["† negative component, reported as measured (not clamped, not used to correct other numbers). "
          "Log share = (ln gA − ln gB) / ln gA of the tier 2 geomeans. Tier 2 B does not chroot, so some rootfs "
          "reads remain: `subprocess` with `shell=True` always execs the rootfs `/bin/sh`, a task that passes its "
          "own `env` drops `LD_LIBRARY_PATH` for its children (they load libc from the rootfs), and `/etc` lookups "
          "(e.g. tarfile's pwd/grp calls) read the rootfs. H-a from tier 2 is therefore a lower bound.", ""]

if __name__ == "__main__":
    main()
