#!/usr/bin/env python3
"""Measure the HOST kernel attack surface each sandbox actually exercises.

Fixes three measurement issues in the v1 harness (entry 05 / security-n2s8):
  1. runc control-plane leak: v1 only excluded `runc:[2:INIT]` and `runc`,
     letting `runc:[0:PARENT]` and `runc:[1:CHILD]` leak `setns`/`unshare`
     into the workload's syscall list. Now excludes `strncmp(comm, "runc", 4) == 0`.
  2. Steady-state exec vs. full-lifecycle asymmetry: v1 traced containers during
     `docker exec` after boot (missing vCPU `ioctl(KVM_RUN)` entries for
     kata-clh / kata-qemu that stay inside a single KVM_RUN call with
     in-kernel irqchip + vhost-user), whereas Firecracker was traced across
     its full VM lifecycle (boot -> workload -> exit).
  3. gVisor Gofer (`exe`) / fd-parking attribution: resolves cgroup PIDs to
     logical component names so `exe` is explicitly labeled `runsc-gofer`.

Runs both:
  - `steady_state_exec`: matches v1's post-boot `docker exec` methodology
    (with the runc helper leak fixed and pre-entered vCPU syscalls recorded).
  - `full_lifecycle`: traces `docker start -a` from birth to exit using the
    pre-created container's cgroup scope name, apples-to-apples with Firecracker.

Usage:
    sudo python3 security/host_syscalls.py --out results/raw/<run-id>
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import time

RUNTIMES = ["runc", "runsc", "runsc-kvm", "kata-clh", "kata-qemu", "kata-dragonball"]
WORKLOAD = (
    "for t in $(python3 -c \"import json; [print(json.loads(l)['id']) for l in open('/opt/bench/tasks/tasks.jsonl')]\"); "
    "do python3 /opt/bench/workloads/run_task.py $t >/dev/null; done; /opt/bench/bin/sysbench 0.2 >/dev/null"
)


def syscall_names() -> dict[int, str]:
    hdr = pathlib.Path("/usr/include/x86_64-linux-gnu/asm/unistd_64.h").read_text()
    return {int(n): name for name, n in re.findall(r"#define __NR_(\w+) (\d+)", hdr)}


def trace(predicate: str, run) -> dict:
    prog = "tracepoint:raw_syscalls:sys_enter /" + predicate + "/ { @[comm, args->id] = count(); }"
    env = dict(os.environ, BPFTRACE_MAX_STRLEN="128")
    bt = subprocess.Popen(
        ["bpftrace", "-f", "json", "-e", prog],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    time.sleep(4)  # let probes attach
    try:
        run()
    finally:
        bt.send_signal(2)
        out, err = bt.communicate(timeout=60)
    for line in out.splitlines():
        if '"type": "map"' in line:
            return json.loads(line)["data"]["@"]
    if err.strip():
        print("bpftrace stderr:", err.strip()[:400], file=sys.stderr)
    return {}


def summarize(raw: dict, names: dict[int, str], comm_alias: dict[str, str] | None = None) -> dict:
    per_comm: dict[str, set[str]] = {}
    per_comm_total: dict[str, int] = {}
    total = 0
    by_sys: dict[str, int] = {}
    for key, cnt in raw.items():
        comm, sid = key.rsplit(",", 1)
        if comm_alias and comm in comm_alias:
            comm = comm_alias[comm]
        name = names.get(int(sid), sid)
        per_comm.setdefault(comm, set()).add(name)
        per_comm_total[comm] = per_comm_total.get(comm, 0) + cnt
        by_sys[name] = by_sys.get(name, 0) + cnt
        total += cnt
    distinct = sorted(by_sys)
    return {
        "distinct_host_syscalls": len(distinct),
        "total_host_syscalls": total,
        "syscalls": distinct,
        "per_comm_distinct": {c: len(s) for c, s in sorted(per_comm.items())},
        "per_comm_total": dict(sorted(per_comm_total.items())),
        "top": sorted(by_sys.items(), key=lambda kv: -kv[1])[:15],
    }


def inspect_pre_entered_vcpus(cid: str, names: dict[int, str]) -> dict[str, str]:
    """Check if any vCPU threads in the container cgroup are already inside a syscall (e.g. ioctl KVM_RUN)."""
    cg = pathlib.Path(f"/sys/fs/cgroup/system.slice/docker-{cid}.scope/cgroup.threads")
    found: dict[str, str] = {}
    if not cg.exists():
        return found
    for tid in cg.read_text().split():
        try:
            comm = pathlib.Path(f"/proc/{tid}/comm").read_text().strip()
            if not (comm.startswith("vcpu") or comm.startswith("CPU ") or comm.startswith("db_vcpu")):
                continue
            sc_raw = pathlib.Path(f"/proc/{tid}/syscall").read_text().strip().split()[0]
            if sc_raw.isdigit():
                found[comm] = names.get(int(sc_raw), sc_raw)
            else:
                found[comm] = sc_raw
        except OSError:
            continue
    return found


def comm_aliases_for(runtime: str) -> dict[str, str]:
    if runtime.startswith("runsc"):
        return {"exe": "exe (runsc-gofer)"}
    return {}


def run_steady_state(rt: str, names: dict[int, str]) -> dict:
    cid = subprocess.run(
        ["docker", "run", "-d", "--runtime", rt, "--cpus", "2", "--memory", "2g",
         "sandbench:latest", "sleep", "infinity"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    try:
        time.sleep(2)
        cg = f"/sys/fs/cgroup/system.slice/docker-{cid}.scope"
        pre_vcpu = inspect_pre_entered_vcpus(cid, names)

        def run():
            subprocess.run(["docker", "exec", cid, "sh", "-c", WORKLOAD], check=True)

        pred = f'cgroup == cgroupid("{cg}")'
        if rt == "runc":
            pred += ' && strncmp(comm, "runc", 4) != 0'
        res = summarize(trace(pred, run), names, comm_aliases_for(rt))
        if pre_vcpu:
            res["pre_entered_vcpu_syscalls"] = pre_vcpu
        return res
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)


def run_full_lifecycle(rt: str, names: dict[int, str]) -> dict:
    cid = subprocess.run(
        ["docker", "create", "--runtime", rt, "--cpus", "2", "--memory", "2g",
         "sandbench:latest", "sh", "-c", WORKLOAD],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    scope_name = f"docker-{cid}.scope"
    try:
        def run():
            subprocess.run(["docker", "start", "-a", cid], check=True)

        pred = f'str(curtask->cgroups->dfl_cgrp->kn->name) == "{scope_name}"'
        if rt == "runc":
            pred += ' && strncmp(comm, "runc", 4) != 0'
        return summarize(trace(pred, run), names, comm_aliases_for(rt))
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=",".join(RUNTIMES + ["firecracker"]))
    ap.add_argument("--mode", choices=["steady", "lifecycle", "both"], default="both")
    ap.add_argument("--fc-dir", default="")
    args = ap.parse_args()

    only = args.only.split(",")
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    names = syscall_names()
    path = out / "host_syscalls_fixed.json"
    results = json.loads(path.read_text()) if path.exists() else {"steady_state_exec": {}, "full_lifecycle": {}}

    for rt in [r for r in RUNTIMES if r in only]:
        if args.mode in ("steady", "both"):
            r_st = run_steady_state(rt, names)
            results["steady_state_exec"][rt] = r_st
            print(f"steady    {rt:16s} distinct={r_st['distinct_host_syscalls']:3d} total={r_st['total_host_syscalls']:8d} comms={r_st['per_comm_distinct']}", flush=True)
        if args.mode in ("lifecycle", "both"):
            r_lc = run_full_lifecycle(rt, names)
            results["full_lifecycle"][rt] = r_lc
            print(f"lifecycle {rt:16s} distinct={r_lc['distinct_host_syscalls']:3d} total={r_lc['total_host_syscalls']:8d} comms={r_lc['per_comm_distinct']}", flush=True)
        path.write_text(json.dumps(results, indent=1) + "\n")

    if "firecracker" in only:
        fc_dir = pathlib.Path(args.fc_dir) if args.fc_dir else pathlib.Path(__file__).resolve().parents[1] / "environments" / "firecracker"
        sys.path.insert(0, str(fc_dir))
        import fc_bench  # noqa: E402
        disk = fc_bench.fresh_disk()
        try:
            pred = 'comm == "firecracker" || comm == "fc_vmm" || strncmp(comm, "fc_vcpu", 7) == 0 || comm == "fc_api"'
            r_fc = summarize(trace(pred, lambda: fc_bench.run_vm("agent_sys", disk)), names)
            results["full_lifecycle"]["firecracker"] = r_fc
            print(f"lifecycle {'firecracker':16s} distinct={r_fc['distinct_host_syscalls']:3d} total={r_fc['total_host_syscalls']:8d} comms={r_fc['per_comm_distinct']}", flush=True)
        finally:
            pathlib.Path(disk).unlink(missing_ok=True)
        path.write_text(json.dumps(results, indent=1) + "\n")


if __name__ == "__main__":
    main()
