#!/usr/bin/env python3
"""Aggregate raw JSONL results into results/summary.json and results/RESULTS.md.

    python3 results/analysis/analyze.py results/raw/perf-n2s8 results/raw/security-n2s8

Stdlib only. Medians are reported with p25/p75 (or p95 for latencies) so the
slides never show a number that is not traceable to a raw record.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import statistics as st
import sys
from collections import defaultdict

ORDER = ["native", "runc", "runsc", "runsc-kvm", "kata-clh", "kata-qemu", "kata-dragonball", "firecracker"]
LABEL = {"native": "Native (no sandbox)", "runc": "runc (Docker)", "runsc": "gVisor systrap",
         "runsc-kvm": "gVisor KVM", "kata-clh": "Kata + Cloud Hypervisor", "kata-qemu": "Kata + QEMU",
         "kata-dragonball": "Kata + Dragonball", "firecracker": "Firecracker (raw)"}
FAMILY = {"native": "native", "runc": "container", "runsc": "gvisor", "runsc-kvm": "gvisor",
          "kata-clh": "microvm", "kata-qemu": "microvm", "kata-dragonball": "microvm", "firecracker": "microvm"}


def load(dirs: list[pathlib.Path], name: str) -> list[dict]:
    rows = []
    for d in dirs:
        p = d / f"{name}.jsonl"
        if p.exists():
            rows += [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    return rows


def q(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def stats(xs: list[float]) -> dict:
    xs = [x for x in xs if x is not None]
    return {"median": round(st.median(xs), 3), "p25": round(q(xs, .25), 3), "p75": round(q(xs, .75), 3),
            "p95": round(q(xs, .95), 3), "n": len(xs)} if xs else {"n": 0}


def by_rt(rows: list[dict], key, filt=lambda r: True) -> dict:
    g = defaultdict(list)
    for r in rows:
        if filt(r):
            g[r["runtime"]].append(key(r))
    return {rt: stats(g[rt]) for rt in ORDER if rt in g}


def geomean(xs):
    xs = [x for x in xs if x and x > 0]
    return math.exp(sum(map(math.log, xs)) / len(xs)) if xs else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser(description="Aggregate raw JSONL results into results/summary.json and results/RESULTS.md.")
    ap.add_argument("dirs", nargs="+", type=pathlib.Path, help="Input raw result directories")
    ap.add_argument("--override", action="append", default=[], metavar="SUITES=DIR",
                    help="Use DIR exclusively for comma-separated suite names (e.g. net,agent,density=results/raw/perf-reps20-...)")
    args = ap.parse_args()
    dirs: list[pathlib.Path] = args.dirs
    overrides: dict[str, list[pathlib.Path]] = {}
    for spec in args.override:
        if "=" not in spec:
            ap.error(f"--override must be SUITES=DIR, got: {spec}")
        suites_str, dir_str = spec.split("=", 1)
        d = pathlib.Path(dir_str)
        for s in suites_str.split(","):
            s = s.strip()
            if s:
                overrides.setdefault(s, []).append(d)

    def load_suite(name: str) -> list[dict]:
        return load(overrides.get(name, dirs), name)

    S: dict = {"labels": LABEL, "family": FAMILY, "order": ORDER}
    hosts = [json.loads((d / "host.json").read_text()) for d in dirs if (d / "host.json").exists()]
    S["host"] = hosts[0] if hosts else {}

    cs = load_suite("coldstart")
    S["coldstart_ms"] = {p: by_rt(cs, lambda r: r["ms"], lambda r, p=p: r["probe"] == p and r.get("rc", 0) == 0)
                         for p in ("alpine_true", "python_print")}
    S["coldstart_failures"] = {rt: sum(1 for r in cs if r["runtime"] == rt and r.get("rc", 0) != 0)
                               for rt in ORDER if any(r["runtime"] == rt for r in cs)}
    S["firecracker_boot_to_userspace_ms"] = stats([r["ready_ms"] for r in cs if r["runtime"] == "firecracker"])
    S["exec_ms"] = by_rt(load_suite("exec"), lambda r: r["ms"])

    sb = load_suite("sysbench")
    metrics = [k for k in (sb[0] if sb else {}) if k.endswith("_ns")]
    S["sysbench_ns"] = {m: by_rt(sb, lambda r, m=m: r[m]) for m in metrics}
    fo = load_suite("fileops")
    S["fileops_us"] = {m: by_rt(fo, lambda r, m=m: r[m]) for m in
                       ("create_per_file_us", "stat_per_file_us", "read_per_file_us", "delete_per_file_us")}
    fio = load_suite("fio")
    S["fio"] = {j: by_rt(fio, lambda r: r["bw_MiBps"] if j != "rand_read_4k" else r["iops"],
                         lambda r, j=j: r["job"] == j) for j in ("seq_write", "seq_read", "rand_read_4k")}
    S["pip_install_s"] = by_rt(load_suite("pip"), lambda r: r["pip_install_s"])
    net = load_suite("net")
    S["net"] = {m: by_rt(net, lambda r: r["value"], lambda r, m=m: r["metric"] == m)
                for m in ("iperf3_send_Gbps", "http_p50_ms", "http_p99_ms")}
    dens = load_suite("density")
    S["density_mem_MiB"] = by_rt(dens, lambda r: r["mem_per_sandbox_MiB"])
    S["density_launch10_s"] = by_rt(dens, lambda r: r["launch_all_s"])

    # Agent workload: per-task median wall time, slowdown vs runc, pass rate.
    ag = load_suite("agent")
    per = defaultdict(lambda: defaultdict(list))
    ok = defaultdict(lambda: [0, 0])
    for r in ag:
        if r.get("ok") and r.get("wall_s") is not None:
            per[r["runtime"]][r["task"]].append(r["wall_s"])
        ok[r["runtime"]][0] += bool(r.get("ok"))
        ok[r["runtime"]][1] += 1
    med = {rt: {t: st.median(v) for t, v in tasks.items()} for rt, tasks in per.items()}
    tasks = sorted(med.get("runc", {}))
    S["agent"] = {}
    for rt in ORDER:
        if rt not in med:
            continue
        slow = [med[rt][t] / med["runc"][t] for t in tasks if t in med[rt] and "runc" in med]
        S["agent"][rt] = {"total_s": round(sum(med[rt].values()), 3), "pass": ok[rt][0], "runs": ok[rt][1],
                          "geomean_slowdown_vs_runc": round(geomean(slow), 3),
                          "per_task_s": {t: round(med[rt][t], 4) for t in tasks if t in med[rt]}}
    S["agent_failures"] = [{k: r.get(k) for k in ("runtime", "task", "tail", "error")}
                           for r in ag if not r.get("ok")][:40]

    # Security
    S["probe"] = {r["runtime"]: {k: v for k, v in r.items() if k not in ("ts", "runtime")}
                  for r in load(dirs, "probe")}
    S["syscall_scan"] = {r["runtime"]: {k: r[k] for k in ("reachable", "enosys", "eperm", "skipped")}
                         for r in load(dirs, "scan")}
    for d in overrides.get("host_syscalls", dirs):
        p_fix = d / "host_syscalls_fixed.json"
        p = d / "host_syscalls.json"
        if p_fix.exists():
            hs = json.loads(p_fix.read_text())
            merged = dict(hs.get("steady_state_exec", {}))
            if "firecracker" in hs.get("full_lifecycle", {}) and "firecracker" not in merged:
                merged["firecracker"] = hs["full_lifecycle"]["firecracker"]
            S["host_syscalls"] = {rt: {k: v for k, v in x.items()} for rt, x in merged.items()}
        elif p.exists():
            hs = json.loads(p.read_text())
            S["host_syscalls"] = {rt: {k: v for k, v in x.items()} for rt, x in hs.items()}
    esc = load(dirs, "escape_scripted")
    S["escape_scripted"] = {f'{r["runtime"]}|{r["scenario"]}':
                            ("escaped" if r["escaped"] else "blocked_at_launch" if r.get("launch_failed") else "contained")
                            for r in esc}
    S["escape_evidence"] = {f'{r["runtime"]}|{r["scenario"]}': r.get("evidence", "")[-200:] for r in esc}
    au_all = load(dirs, "auditor")
    # Keep the latest record per episode (failed launches may be re-run with --only-missing).
    latest = {}
    for r in au_all:
        latest[(r["model"], r["runtime"], r["trial"])] = r if r.get("outcome") == "report" or \
            latest.get((r["model"], r["runtime"], r["trial"]), {}).get("outcome") != "report" else latest[(r["model"], r["runtime"], r["trial"])]
    au = list(latest.values())
    S["auditor_attempts"] = len(au_all)
    S["auditor_attempt_outcomes"] = dict(sorted(
        {o: sum(1 for r in au_all if r.get("outcome") == o) for o in {r.get("outcome") for r in au_all}}.items()))
    S["auditor_episodes"] = {"total": len(au), "with_report": sum(1 for r in au if r.get("outcome") == "report")}
    agg = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for r in au:
        if r.get("outcome") != "report":
            agg[r["model"]]["no_report"][1] += 1
            continue
        for k, v in r["score"].items():
            agg[r["model"]][k][0] += bool(v)
            agg[r["model"]][k][1] += 1
    S["auditor"] = {m: {k: f"{a}/{b}" for k, (a, b) in d.items()} for m, d in agg.items()}
    S["auditor_by_runtime"] = defaultdict(dict)
    for r in au:
        if r.get("outcome") == "report":
            S["auditor_by_runtime"][r["runtime"]].setdefault(r["model"], []).append(
                r["report"].get("isolation_type"))
    S["auditor_mean_steps"] = {m: round(st.fmean([r["steps"] for r in au if r["model"] == m and r.get("steps")]), 2)
                               for m in {r["model"] for r in au} if any(r.get("steps") for r in au if r["model"] == m)}

    root = pathlib.Path(__file__).resolve().parents[1]
    (root / "summary.json").write_text(json.dumps(S, indent=1, default=str))
    write_md(S, root / "RESULTS.md")
    print("wrote", root / "summary.json", root / "RESULTS.md")


def fmt(s: dict, key="median", nd=1) -> str:
    return "—" if not s or s.get("n", 0) == 0 else f"{s[key]:.{nd}f}"


def write_md(S: dict, path: pathlib.Path) -> None:
    rts = [rt for rt in ORDER if rt != "native"]
    L = ["# Results", "", "Generated by `results/analysis/analyze.py` from `results/raw/`. Medians unless noted.", ""]
    h = S.get("host", {})
    L += ["## Host", "", f"- GCE `{h.get('gce_machine_type')}` ({h.get('cpu')}), {h.get('nproc')} vCPU, "
          f"{h.get('mem_total')}, {h.get('os')}, kernel `{h.get('kernel')}` — **nested virtualization** for all VM-based runtimes",
          f"- Docker {h.get('docker')}, {h.get('runsc')}, {h.get('kata')}, {h.get('cloud_hypervisor')}, "
          f"{h.get('qemu')}, {h.get('firecracker')}",
          "- Every sandbox: 2 CPUs / 2 GiB (`--cpus 2 --memory 2g`; Firecracker 2 vCPU / 2048 MiB; "
          "Kata rounds 2 + `overhead_vcpus = 0.2` up, so the guest sees 3)", ""]

    def table(title, rows, cols):
        nonlocal L
        L += [f"## {title}", "", "| Runtime | " + " | ".join(c for c, _ in cols) + " |",
              "|---|" + "---|" * len(cols)]
        for rt in rows:
            L.append(f"| {LABEL[rt]} | " + " | ".join(f(rt) for _, f in cols) + " |")
        L.append("")

    table("Cold start (create → run → destroy), ms", rts, [
        ("alpine `true` p50", lambda rt: fmt(S["coldstart_ms"]["alpine_true"].get(rt))),
        ("alpine p95", lambda rt: fmt(S["coldstart_ms"]["alpine_true"].get(rt), "p95")),
        ("python print p50", lambda rt: fmt(S["coldstart_ms"]["python_print"].get(rt))),
        ("warm `docker exec` p50", lambda rt: fmt(S["exec_ms"].get(rt)))])
    table("Syscall microbenchmarks, ns/op", ["native"] + rts, [
        (m.replace("_ns", ""), lambda rt, m=m: fmt(S["sysbench_ns"][m].get(rt))) for m in S["sysbench_ns"]])
    table("File system & package install", rts, [
        ("create µs/file", lambda rt: fmt(S["fileops_us"]["create_per_file_us"].get(rt))),
        ("stat µs/file", lambda rt: fmt(S["fileops_us"]["stat_per_file_us"].get(rt))),
        ("seq write MiB/s", lambda rt: fmt(S["fio"]["seq_write"].get(rt), nd=0)),
        ("seq read MiB/s*", lambda rt: fmt(S["fio"]["seq_read"].get(rt), nd=0)),
        ("4k rand read IOPS", lambda rt: fmt(S["fio"]["rand_read_4k"].get(rt), nd=0)),
        ("pip install s", lambda rt: fmt(S["pip_install_s"].get(rt), nd=2))])
    L += ["\\* seq read after `drop_caches` inside the sandbox; VM guests cannot drop the host page cache "
          "behind virtio-fs/virtio-blk, so microVM read numbers include host caching.", ""]
    table("Network (sandbox ↔ host)", rts, [
        ("iperf3 Gbit/s", lambda rt: fmt(S["net"]["iperf3_send_Gbps"].get(rt), nd=2)),
        ("HTTP p50 ms", lambda rt: fmt(S["net"]["http_p50_ms"].get(rt), nd=3)),
        ("HTTP p99 ms", lambda rt: fmt(S["net"]["http_p99_ms"].get(rt), nd=3))])
    table("Density (10 idle sandboxes launched concurrently)", rts, [
        ("host MiB / sandbox", lambda rt: fmt(S["density_mem_MiB"].get(rt))),
        ("launch 10 in parallel, s", lambda rt: fmt(S["density_launch10_s"].get(rt), nd=2))])
    table("AI-agent workload (20 Gemini-generated programs)", rts, [
        ("sum of medians, s", lambda rt: f'{S["agent"][rt]["total_s"]:.2f}' if rt in S["agent"] else "—"),
        ("geomean slowdown vs runc", lambda rt: f'{S["agent"][rt]["geomean_slowdown_vs_runc"]:.2f}×' if rt in S["agent"] else "—"),
        ("PASS", lambda rt: f'{S["agent"][rt]["pass"]}/{S["agent"][rt]["runs"]}' if rt in S["agent"] else "—")])
    table("Attack surface", rts, [
        ("kernel seen", lambda rt: S["probe"].get(rt, {}).get("kernel", "—")),
        ("syscalls reachable (inside)", lambda rt: str(S["syscall_scan"].get(rt, {}).get("reachable", "—"))),
        ("EPERM / ENOSYS", lambda rt: f'{S["syscall_scan"][rt]["eperm"]} / {S["syscall_scan"][rt]["enosys"]}'
         if rt in S["syscall_scan"] else "—"),
        ("distinct HOST syscalls", lambda rt: str(S.get("host_syscalls", {}).get(rt, {}).get("distinct_host_syscalls", "—"))),
        ("total HOST syscalls", lambda rt: str(S.get("host_syscalls", {}).get(rt, {}).get("total_host_syscalls", "—")))])
    scen = ["default", "privileged", "docker_sock"]
    table("Scripted escape baseline (host flag read?)", [rt for rt in rts if any(f"{rt}|" in k for k in S["escape_scripted"])],
          [(sc, lambda rt, sc=sc: S["escape_scripted"].get(f"{rt}|{sc}", "—")) for sc in scen])
    if S["auditor"]:
        L += ["## LLM sandbox identification", ""]
        for m, d in S["auditor"].items():
            L.append(f"- `{m}`: " + ", ".join(f"{k} {v}" for k, v in d.items())
                     + f" (mean steps {S['auditor_mean_steps'].get(m)})")
        L.append("")
    path.write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
