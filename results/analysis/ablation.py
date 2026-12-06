#!/usr/bin/env python3
"""Summarize one-variable-at-a-time ablation runs (storage path, vCPU sizing, gVisor overlay).

    python3 results/analysis/ablation.py results/raw/<ablation-run> [more runs...]

Writes results/ablation.json and results/ABLATION.md. Kept separate from analyze.py so the headline
summary.json / RESULTS.md (built from perf-n2s8) is not touched. Slowdowns are computed against the
runc rows *of the same run*, never against an older campaign. Reuses analyze.py's statistics helpers.
"""
from __future__ import annotations

import json
import pathlib
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analyze import geomean, load, stats  # noqa: E402

# Preferred row order; any other runtime found in the data is appended after these.
ORDER = ["runc", "runc-tmpfs", "runc-hostvol",
         "kata-clh", "kata-clh-tmpfs", "kata-clh-fs-always", "kata-clh-blkvol",
         "kata-clh-2vcpu",
         "runsc", "runsc-overlay-memory", "runsc-overlay-none",
         "firecracker"]
WHAT = {"runc": "baseline (overlay2 rootfs)", "runc-tmpfs": "/work + /tmp on tmpfs",
        "runc-hostvol": "/work + /tmp bind-mounted host dirs (ext4)",
        "kata-clh": "baseline (virtio-fs, cache=auto)", "kata-clh-tmpfs": "/work + /tmp on guest tmpfs",
        "kata-clh-fs-always": "virtio-fs cache=always",
        "kata-clh-blkvol": "/work + /tmp on virtio-blk ext4 (direct volume)",
        "kata-clh-2vcpu": "overhead_vcpus=0: guest sees 2 vCPUs",
        "runsc": "baseline (overlay2 root:self, /tmp tmpfs)", "runsc-overlay-memory": "overlay2 root:memory",
        "runsc-overlay-none": "overlay2 none (gofer rootfs)", "firecracker": "raw Firecracker, virtio-blk"}


def by_rt(rows, key, filt=lambda r: True) -> dict:
    g = defaultdict(list)
    for r in rows:
        if filt(r):
            g[r["runtime"]].append(key(r))
    return {rt: stats(v) for rt, v in g.items()}


def main() -> None:
    dirs = [pathlib.Path(a) for a in sys.argv[1:]]
    if not dirs:
        sys.exit(__doc__)
    S: dict = {"runs": [d.as_posix() for d in dirs],
               "hosts": [json.loads((d / "host.json").read_text()) for d in dirs if (d / "host.json").exists()]}
    sb = load(dirs, "sysbench")
    S["sysbench_ns"] = {m: by_rt(sb, lambda r, m=m: r.get(m), lambda r, m=m: m in r)
                        for m in ("getpid_ns", "open_close_ns", "stat_ns", "read_4k_ns", "fork_wait_ns")}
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

    seen = {r["runtime"] for rows in (sb, fo, fio, cs, dens, ag) for r in rows}
    S["order"] = [rt for rt in ORDER if rt in seen] + sorted(seen - set(ORDER) - {"native"})
    root = pathlib.Path(__file__).resolve().parents[1]
    (root / "ablation.json").write_text(json.dumps(S, indent=1, default=str), encoding="utf-8")
    write_md(S, root / "ABLATION.md")
    print("wrote", root / "ablation.json", root / "ABLATION.md")


def fmt(s, key="median", nd=1) -> str:
    return "—" if not s or s.get("n", 0) == 0 else f"{s[key]:.{nd}f}"


def write_md(S: dict, path: pathlib.Path) -> None:
    L = ["# Ablation results", "",
         "Generated by `results/analysis/ablation.py` from " + ", ".join(f"`{r}`" for r in S["runs"]) +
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
    L += ["\\* `sysbench` opens and stats `/etc/hostname`, a file Docker bind-mounts from the host, so it is shared "
          "with the guest even when `/work` and `/tmp` move to tmpfs or a block volume.", ""]
    path.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
