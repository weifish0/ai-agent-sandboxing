#!/usr/bin/env python3
"""Measure the HOST kernel attack surface each sandbox actually exercises.

While the same agent workload runs inside a sandbox, bpftrace counts every
syscall that reaches the host kernel from that sandbox's cgroup (runc: the
workload itself; gVisor: Sentry + Gofer; Kata: VMM + virtiofsd + shim) or from
the Firecracker process. Fewer distinct host syscalls = smaller reachable
host-kernel surface (the metric gVisor and Firecracker are designed around).

    sudo python3 security/host_syscalls.py --out results/raw/<run-id>
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "environments" / "firecracker"))

RUNTIMES = ["runc", "runsc", "runsc-kvm", "kata-clh", "kata-qemu", "kata-dragonball"]
WORKLOAD = "for t in $(python3 -c \"import json; [print(json.loads(l)['id']) for l in open('/opt/bench/tasks/tasks.jsonl')]\"); " \
           "do python3 /opt/bench/workloads/run_task.py $t >/dev/null; done; /opt/bench/bin/sysbench 0.2 >/dev/null"


def syscall_names() -> dict[int, str]:
    hdr = pathlib.Path("/usr/include/x86_64-linux-gnu/asm/unistd_64.h").read_text()
    return {int(n): name for name, n in re.findall(r"#define __NR_(\w+) (\d+)", hdr)}


def trace(predicate: str, run) -> dict:
    prog = ("tracepoint:raw_syscalls:sys_enter /" + predicate + "/ { @[comm, args->id] = count(); }")
    bt = subprocess.Popen(["bpftrace", "-f", "json", "-e", prog], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True)
    time.sleep(4)  # let probes attach
    run()
    bt.send_signal(2)
    out, _ = bt.communicate(timeout=60)
    for line in out.splitlines():
        if '"type": "map"' in line:
            return json.loads(line)["data"]["@"]
    return {}


def summarize(raw: dict, names: dict[int, str]) -> dict:
    per_comm: dict[str, set] = {}
    total = 0
    by_sys: dict[str, int] = {}
    for key, cnt in raw.items():
        comm, sid = key.rsplit(",", 1)
        name = names.get(int(sid), sid)
        per_comm.setdefault(comm, set()).add(name)
        by_sys[name] = by_sys.get(name, 0) + cnt
        total += cnt
    distinct = sorted(by_sys)
    return {"distinct_host_syscalls": len(distinct), "total_host_syscalls": total,
            "syscalls": distinct, "per_comm_distinct": {c: len(s) for c, s in per_comm.items()},
            "top": sorted(by_sys.items(), key=lambda kv: -kv[1])[:15]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=",".join(RUNTIMES + ["firecracker"]), help="comma list of runtimes")
    a = ap.parse_args()
    only = a.only.split(",")
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    names = syscall_names()
    path = out / "host_syscalls.json"
    results = json.loads(path.read_text()) if path.exists() else {}
    for rt in [r for r in RUNTIMES if r in only]:
        cid = subprocess.run(["docker", "run", "-d", "--runtime", rt, "--cpus", "2", "--memory", "2g",
                              "sandbench:latest", "sleep", "infinity"],
                             capture_output=True, text=True, check=True).stdout.strip()
        time.sleep(2)
        cg = f"/sys/fs/cgroup/system.slice/docker-{cid}.scope"

        def run():
            subprocess.run(["docker", "exec", cid, "sh", "-c", WORKLOAD], check=True)
        # Exclude Docker's own control-plane helpers that briefly join the cgroup for `exec`.
        pred = f'cgroup == cgroupid("{cg}") && comm != "runc:[2:INIT]" && comm != "runc"'
        results[rt] = summarize(trace(pred, run), names)
        print(rt, results[rt]["distinct_host_syscalls"], results[rt]["total_host_syscalls"], flush=True)
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)

    if "firecracker" in only:
        import fc_bench  # noqa: E402
        disk = fc_bench.fresh_disk()
        try:
            pred = 'comm == "firecracker" || comm == "fc_vmm" || strncmp(comm, "fc_vcpu", 7) == 0'
            # Same workload as the containers: the 20 agent programs + a short sysbench pass.
            results["firecracker"] = summarize(trace(pred, lambda: fc_bench.run_vm("agent_sys", disk)), names)
            print("firecracker", results["firecracker"]["distinct_host_syscalls"], flush=True)
        finally:
            pathlib.Path(disk).unlink()
    path.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
