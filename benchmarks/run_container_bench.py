#!/usr/bin/env python3
"""Benchmark every Docker-registered sandbox runtime with identical workloads.

Run as root on the lab host from the repo root:
    sudo python3 benchmarks/run_container_bench.py --out results/raw/<run-id>
Each suite appends JSON lines to <out>/<suite>.jsonl. Runtimes are interleaved
(round-robin per repetition) so slow host drift does not bias one runtime.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import random
import subprocess
import threading
import time
import http.server
import functools

RUNTIMES = ["runc", "runsc", "runsc-kvm", "kata-clh", "kata-qemu", "kata-dragonball"]
IMAGE = "sandbench:latest"
LIMITS = ["--cpus", "2", "--memory", "2g"]  # same resource envelope for every runtime
HOST_IP = "172.17.0.1"                       # docker0 gateway

# Ablation variants that differ from a registered runtime only in `docker run` flags.
# label -> (Docker runtime, extra args). Any other label is used as the runtime name itself.
# The scratch dirs the workloads write to (/work: micro suites, /tmp: agent tasks) move to tmpfs, which takes
# the shared root filesystem (overlay2 / virtio-fs / gofer) out of the I/O path. Applied identically to runc and Kata.
TMPFS = ["--tmpfs", "/work:rw,exec,size=1g", "--tmpfs", "/tmp:rw,exec,size=1g"]
# Same two dirs bind-mounted from /var/lib/sandbench/dv/{work,tmp}. For Kata, environments/kata/direct-volume.sh
# turns these into virtio-blk ext4 disks mounted in the guest (no virtio-fs); runc sees the plain host directory.
DV = "/var/lib/sandbench/dv"   # must match ROOT in environments/kata/direct-volume.sh
BLKVOL = ["-v", f"{DV}/work:/work", "-v", f"{DV}/tmp:/tmp"]
VARIANTS = {
    "runc-tmpfs": ("runc", TMPFS),
    "kata-clh-tmpfs": ("kata-clh", TMPFS),
    "runc-hostvol": ("runc", BLKVOL),
    "kata-clh-blkvol": ("kata-clh", BLKVOL),
    "kata-clh-fs-always-tmpfs": ("kata-clh-fs-always", TMPFS),
    "kata-dragonball-tmpfs": ("kata-dragonball", TMPFS),
}
PROBE = pathlib.Path(__file__).resolve().parent / "workloads" / "residual_probe.py"  # fed over stdin


def rt_args(label: str) -> list[str]:
    rt, extra = VARIANTS.get(label, (label, []))
    return ["--runtime", rt, *extra]


def sh(cmd: list[str], check=True, timeout=600, input: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=check, timeout=timeout, input=input)


class Out:
    def __init__(self, root: pathlib.Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def write(self, suite: str, rec: dict) -> None:
        rec = {"ts": time.time(), **rec}
        with (self.root / f"{suite}.jsonl").open("a") as f:
            f.write(json.dumps(rec) + "\n")
        print(suite, json.dumps(rec)[:200], flush=True)


def start(rt: str, *extra: str, image=IMAGE, cmd=("sleep", "infinity")) -> str:
    return sh(["docker", "run", "-d", *rt_args(rt), *LIMITS, *extra, image, *cmd]).stdout.strip()


def rm(cid: str) -> None:
    sh(["docker", "rm", "-f", cid], check=False)


def dexec(cid: str, *cmd: str, timeout=600, input: str | None = None) -> str:
    return sh(["docker", "exec", *(["-i"] if input is not None else []), cid, *cmd],
              timeout=timeout, input=input).stdout


def last_json(text: str) -> dict:
    for line in reversed(text.strip().splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    raise ValueError(f"no JSON in output: {text[-300:]}")


# ---------------------------------------------------------------- suites ----
def suite_coldstart(out: Out, reps: int) -> None:
    """End-to-end `docker run --rm` latency: create sandbox, run, tear down."""
    probes = {"alpine_true": ("alpine:3.20", ["true"]),
              "python_print": (IMAGE, ["python3", "-c", "print('hi')"])}
    for rep in range(reps):
        order = RUNTIMES[:]
        random.shuffle(order)
        for rt in order:
            for name, (img, cmd) in probes.items():
                t = time.perf_counter()
                p = sh(["docker", "run", "--rm", *rt_args(rt), *LIMITS, img, *cmd], check=False)
                out.write("coldstart", {"runtime": rt, "probe": name, "rep": rep,
                                        "ms": (time.perf_counter() - t) * 1e3, "rc": p.returncode})


def suite_exec(out: Out, reps: int) -> None:
    """`docker exec` latency into a warm sandbox (agent running many tool calls)."""
    for rt in RUNTIMES:
        cid = start(rt)
        try:
            dexec(cid, "true")
            for rep in range(reps):
                t = time.perf_counter()
                dexec(cid, "true")
                out.write("exec", {"runtime": rt, "rep": rep, "ms": (time.perf_counter() - t) * 1e3})
        finally:
            rm(cid)


def suite_micro(out: Out, reps: int) -> None:
    """Syscall microbench, file metadata ops, fio, pip install: in a warm sandbox."""
    for rep in range(reps):
        res = last_json(sh(["/opt/bench-host/sysbench"]).stdout)
        out.write("sysbench", {"runtime": "native", "rep": rep, **res})
    for rt in RUNTIMES:
        cid = start(rt)
        try:
            for rep in range(reps):
                res = last_json(dexec(cid, "/opt/bench/bin/sysbench"))
                out.write("sysbench", {"runtime": rt, "rep": rep, **res})
                res = last_json(dexec(cid, "python3", "/opt/bench/workloads/fileops.py", "5000"))
                out.write("fileops", {"runtime": rt, "rep": rep, **res})
                for job, args in {
                    "seq_write": ["--rw=write", "--bs=1M", "--size=512M", "--end_fsync=1"],
                    "seq_read": ["--rw=read", "--bs=1M", "--size=512M"],
                    "rand_read_4k": ["--rw=randread", "--bs=4k", "--size=512M", "--time_based", "--runtime=10"],
                }.items():
                    if job == "seq_read":  # drop the guest/page cache effect as far as each sandbox allows
                        dexec(cid, "sh", "-c", "sync; echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || true")
                    raw = dexec(cid, "fio", "--name=" + job, "--filename=/work/fio.dat", "--ioengine=psync",
                                "--output-format=json", *args)
                    j = json.loads(raw[raw.index("{"):])["jobs"][0]
                    side = j["write"] if "write" in job else j["read"]
                    out.write("fio", {"runtime": rt, "rep": rep, "job": job,
                                      "bw_MiBps": side["bw_bytes"] / 2**20, "iops": side["iops"]})
                dexec(cid, "rm", "-f", "/work/fio.dat")
                dexec(cid, "rm", "-rf", "/work/venv")
                res = last_json(dexec(cid, "sh", "/opt/bench/workloads/pip_install.sh"))
                out.write("pip", {"runtime": rt, "rep": rep, **res})
        finally:
            rm(cid)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def suite_network(out: Out, reps: int) -> None:
    """iperf3 throughput and HTTP request latency between sandbox and host."""
    www = pathlib.Path("/tmp/www")
    www.mkdir(exist_ok=True)
    (www / "small.json").write_text(json.dumps({"ok": True, "pad": "x" * 1000}))
    srv = http.server.ThreadingHTTPServer((HOST_IP, 8088), functools.partial(_Quiet, directory=str(www)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    iperf = subprocess.Popen(["iperf3", "-s", "-B", HOST_IP], stdout=subprocess.DEVNULL)
    time.sleep(1)
    try:
        for rt in RUNTIMES:
            cid = start(rt)
            try:
                for rep in range(reps):
                    j = json.loads(dexec(cid, "iperf3", "-c", HOST_IP, "-t", "5", "-J"))
                    out.write("net", {"runtime": rt, "rep": rep, "metric": "iperf3_send_Gbps",
                                      "value": j["end"]["sum_sent"]["bits_per_second"] / 1e9})
                    res = last_json(dexec(cid, "python3", "/opt/bench/workloads/http_latency.py",
                                          f"http://{HOST_IP}:8088/small.json", "300"))
                    for k, v in res.items():
                        out.write("net", {"runtime": rt, "rep": rep, "metric": k, "value": v})
            finally:
                rm(cid)
    finally:
        iperf.terminate()
        srv.shutdown()


def suite_agent(out: Out, reps: int) -> None:
    """Gemini-generated agent programs: wall time + PASS (compatibility)."""
    tasks = [json.loads(l)["id"] for l in open("agent/tasks/tasks.jsonl") if l.strip()]
    for rt in RUNTIMES:
        cid = start(rt)
        try:
            for rep in range(reps):
                for tid in tasks:
                    try:
                        res = last_json(dexec(cid, "python3", "/opt/bench/workloads/run_task.py", tid, timeout=400))
                    except Exception as e:  # noqa: BLE001 - record the failure, keep going
                        res = {"task": tid, "ok": False, "wall_s": None, "error": str(e)[-300:]}
                    out.write("agent", {"runtime": rt, "rep": rep, **res})
        finally:
            rm(cid)


def _err(e: Exception) -> str:
    return (getattr(e, "stderr", None) or str(e))[-500:]


def probe(src: str, cid: str, *args: str, timeout: int) -> dict:
    """Run workloads/residual_probe.py (source text src, fed over stdin) in cid; return its JSON line."""
    return last_json(dexec(cid, "python3", "-", *args, input=src, timeout=timeout))


def suite_residual(out: Out, reps: int) -> None:
    """Attribute the Kata residual (H-a rootfs loading, H-b cross-vCPU wakeups) inside one warm sandbox.

    workloads/residual_probe.py builds /tmp/mini once, then tier1 (chroot A=/ vs B=/tmp/mini) runs every
    rep and tier2 (20 agent tasks, rootfs python3 vs mini python3) every second rep, like suite_agent.
    """
    src = PROBE.read_text()
    for rt in RUNTIMES:
        cid = start(rt)
        try:
            try:
                out.write("residual_setup", {"runtime": rt, **probe(src, cid, "--mode", "setup", timeout=900)})
            except Exception as e:  # noqa: BLE001 - without the mini root neither tier means anything
                out.write("residual_setup", {"runtime": rt, "error": _err(e)})
                continue
            for rep in range(reps):
                try:
                    res = probe(src, cid, "--mode", "tier1", "--rep", str(rep), timeout=1800)
                except Exception as e:  # noqa: BLE001 - record the failure, keep going
                    res = {"error": _err(e)}
                out.write("residual", {"runtime": rt, "rep": rep, **res})
            for rep in range(max(1, reps // 2)):
                try:
                    res = probe(src, cid, "--mode", "tier2", "--rep", str(rep), timeout=3600)
                except Exception as e:  # noqa: BLE001
                    out.write("residual_agent", {"runtime": rt, "rep": rep, "error": _err(e)})
                    continue
                for r in res.pop("records"):
                    out.write("residual_agent", {"runtime": rt, "rep": rep, **r,
                                                 "prefix_B": res["prefix_B"], "outside_maps_B": res["outside_maps_B"]})
        finally:
            rm(cid)


ROOT_2 = ("--root", "/tmp/mini2")  # relocate's own mini root; residual keeps the default /tmp/mini


def suite_relocate(out: Out, reps: int) -> None:
    """Close the tier2 B leaks with a chroot, and test cross-vCPU wakeups by pinning (Log 16).

    Builds its own /tmp/mini2 (suite_residual's /tmp/mini plus /etc, /tmp, /dev/shm and device nodes, so
    the Log 14 mini root stays as it was; B1 uses it without chroot), then every rep
    runs residual_probe.py --mode tier2x: 20 agent tasks x {A rootfs, B1 tier2 B, B2 chroot mini, B2p B2 pinned}.
    """
    src = PROBE.read_text()
    for rt in RUNTIMES:
        cid = start(rt)
        try:
            try:
                out.write("relocate_setup", {"runtime": rt, **probe(src, cid, "--mode", "setup", *ROOT_2, timeout=900)})
            except Exception as e:  # noqa: BLE001 - without the mini root no condition but A means anything
                out.write("relocate_setup", {"runtime": rt, "error": _err(e)})
                continue
            for rep in range(reps):
                try:
                    res = probe(src, cid, "--mode", "tier2x", "--rep", str(rep), *ROOT_2, timeout=3600)
                except Exception as e:  # noqa: BLE001 - record the failure, keep going
                    out.write("relocate_agent", {"runtime": rt, "rep": rep, "error": _err(e)})
                    continue
                for r in res["records"]:
                    out.write("relocate_agent", {"runtime": rt, "rep": rep, "pin_cpu": res["pin_cpu"], **r})
                out.write("relocate_check", {"runtime": rt, "rep": rep, "pin_cpu": res["pin_cpu"],
                                             "checks": res["checks"]})
        finally:
            rm(cid)


def mem_available_kib() -> int:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable"):
            return int(line.split()[1])
    raise RuntimeError


def suite_density(out: Out, reps: int, n: int = 10) -> None:
    """Host memory consumed per idle sandbox, and time to launch n concurrently."""
    shared = [rt for rt in RUNTIMES if VARIANTS.get(rt, (rt, []))[1] == BLKVOL]
    if shared:
        raise SystemExit(f"density cannot run {', '.join(shared)}: BLKVOL variants share one host volume "
                         f"(for Kata, one loop-backed ext4 image that {n} guests cannot mount at once)")
    for rep in range(reps):
        for rt in RUNTIMES:
            sh(["sync"])
            subprocess.run(["sh", "-c", "echo 3 > /proc/sys/vm/drop_caches"])
            time.sleep(3)
            before = mem_available_kib()
            t = time.perf_counter()
            ids: list[str] = []
            lock = threading.Lock()

            def one():
                cid = start(rt, image="alpine:3.20")
                with lock:
                    ids.append(cid)
            ths = [threading.Thread(target=one) for _ in range(n)]
            [th.start() for th in ths]
            [th.join() for th in ths]
            launch_s = time.perf_counter() - t
            time.sleep(10)
            after = mem_available_kib()
            out.write("density", {"runtime": rt, "rep": rep, "n": n, "launch_all_s": launch_s,
                                  "mem_per_sandbox_MiB": (before - after) / n / 1024})
            for cid in ids:
                rm(cid)
            time.sleep(3)


def suite_security(out: Out, reps: int) -> None:
    """Inside view: what kernel/devices/privileges are visible; which syscalls are reachable."""
    for rt in RUNTIMES:
        cid = start(rt)
        try:
            out.write("probe", {"runtime": rt, **last_json(dexec(cid, "sh", "/opt/bench/workloads/probe.sh"))})
            out.write("scan", {"runtime": rt, **last_json(dexec(cid, "/opt/bench/bin/syscall_scan"))})
        finally:
            rm(cid)


SUITES = {"coldstart": suite_coldstart, "exec": suite_exec, "micro": suite_micro,
          "network": suite_network, "agent": suite_agent, "density": suite_density,
          "security": suite_security, "residual": suite_residual, "relocate": suite_relocate}
OPT_IN = ("residual", "relocate")  # attribution experiments: only run when named in --suites


def host_specs() -> dict:
    def q(cmd):
        return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()
    return {"cpu": q("lscpu | grep 'Model name' | cut -d: -f2 | xargs"), "nproc": os.cpu_count(),
            "mem_total": q("grep MemTotal /proc/meminfo | awk '{print $2\" kB\"}'"),
            "os": q(". /etc/os-release; echo $PRETTY_NAME"), "kernel": q("uname -r"),
            "docker": q("docker version --format '{{.Server.Version}}'"),
            "runsc": q("runsc --version | head -1"),
            "kata": q("/opt/kata/runtime-rs/bin/containerd-shim-kata-v2 --version 2>&1 | head -1"),
            "cloud_hypervisor": q("/opt/kata/bin/cloud-hypervisor --version"),
            "qemu": q("/opt/kata/bin/qemu-system-x86_64 --version | head -1"),
            "firecracker": q("firecracker --version | head -1"),
            "gce_machine_type": q("curl -s -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/instance/machine-type | awk -F/ '{print $NF}'"),
            "nested_virtualization": True, "limits": LIMITS,
            "runtimes": RUNTIMES, "variants": {k: v for k, v in VARIANTS.items() if k in RUNTIMES},
            "docker_runtimes": q("docker info --format '{{json .Runtimes}}' | jq -c 'map_values(del(.status))'"),
            "git_commit": q("git rev-parse HEAD")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--suites", default=",".join(s for s in SUITES if s not in OPT_IN),
                    help="comma-separated, from: " + ", ".join(SUITES) +
                    " (default: all except the opt-in " + ", ".join(OPT_IN) + ")")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--runtimes", default=",".join(RUNTIMES))
    a = ap.parse_args()
    RUNTIMES[:] = a.runtimes.split(",")
    out = Out(pathlib.Path(a.out))
    # A second invocation into the same --out dir keeps the first host.json and records its own next to it.
    host = out.root / "host.json"
    if host.exists():
        host = out.root / f"host-{a.suites.replace(',', '+')}-{int(time.time())}.json"
    host.write_text(json.dumps(host_specs(), indent=2))
    reps = {"coldstart": a.reps * 4, "exec": a.reps * 6, "micro": a.reps, "network": a.reps,
            "agent": max(1, a.reps // 2), "density": max(1, a.reps // 2), "security": 1,
            "residual": a.reps, "relocate": a.reps}
    for name in a.suites.split(","):
        print(f"=== {name}", flush=True)
        SUITES[name](out, reps[name])


if __name__ == "__main__":
    main()
