#!/usr/bin/env python3
"""Run sandbench workloads inside raw Firecracker microVMs and time the lifecycle.

Timing points (host monotonic clock):
  spawn -> FC_USERSPACE_READY  : VMM start + kernel boot + init to user space
  spawn -> process exit        : full create-run-destroy, comparable to `docker run --rm`
Usage: sudo python3 environments/firecracker/fc_bench.py --out results/raw/<run-id>
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import pathlib
import subprocess
import tempfile
import threading
import time

FC = "/srv/fc"
VCPUS, MEM_MIB = 2, 2048  # same envelope as --cpus 2 --memory 2g for containers
BOOT_ARGS = "console=ttyS0 reboot=k panic=1 pci=off i8042.noaux i8042.nomux i8042.nopnp i8042.dumbkbd quiet init=/fc-init"
TAP, HOST_IP, GUEST_IP = "fctap0", "172.30.0.1", "172.30.0.2"


def config(cmd: str, work_disk: str | None, net: bool) -> dict:
    args = f"{BOOT_ARGS} fc_cmd={cmd}"
    if net:
        args += f" fc_ip={GUEST_IP} fc_host={HOST_IP}"
    drives = [{"drive_id": "rootfs", "path_on_host": f"{FC}/rootfs.ext4",
               "is_root_device": True, "is_read_only": True}]
    if work_disk:
        drives.append({"drive_id": "work", "path_on_host": work_disk,
                       "is_root_device": False, "is_read_only": False})
    cfg = {"boot-source": {"kernel_image_path": f"{FC}/vmlinux", "boot_args": args},
           "drives": drives,
           "machine-config": {"vcpu_count": VCPUS, "mem_size_mib": MEM_MIB}}
    if net:
        cfg["network-interfaces"] = [{"iface_id": "eth0", "host_dev_name": TAP,
                                      "guest_mac": "06:00:AC:1E:00:02"}]
    return cfg


def run_vm(cmd: str, work_disk: str | None = None, net: bool = False, timeout: float = 900) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(config(cmd, work_disk, net), f)
    t0 = time.perf_counter()
    p = subprocess.Popen(["firecracker", "--no-api", "--config-file", f.name, "--level", "Error"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ready = None
    in_cmd, buf = False, []
    for line in p.stdout:
        line = line.strip()
        if "FC_USERSPACE_READY" in line and ready is None:
            ready = (time.perf_counter() - t0) * 1e3
        elif "FC_CMD_BEGIN" in line:
            in_cmd = True
        elif "FC_CMD_END" in line:
            in_cmd = False
        elif in_cmd:
            buf.append(line)
        if time.perf_counter() - t0 > timeout:
            p.kill()
            break
    p.wait()
    os.unlink(f.name)
    payload, text, dec, i = [], "\n".join(buf), json.JSONDecoder(), 0
    while (i := text.find("{", i)) != -1:  # pull every JSON object out of the console text
        try:
            obj, end = dec.raw_decode(text, i)
            payload.append(obj)
            i = end
        except json.JSONDecodeError:
            i += 1
    return {"ready_ms": ready, "total_ms": (time.perf_counter() - t0) * 1e3,
            "rc": p.returncode, "payload": payload}


def fresh_disk(size="2G") -> str:
    path = tempfile.mktemp(suffix=".ext4", dir="/var/tmp")
    subprocess.run(["truncate", "-s", size, path], check=True)
    subprocess.run(["mkfs.ext4", "-q", "-F", path], check=True)
    return path


def write(out: pathlib.Path, suite: str, rec: dict) -> None:
    rec = {"ts": time.time(), "runtime": "firecracker", **rec}
    with (out / f"{suite}.jsonl").open("a") as f:
        f.write(json.dumps(rec) + "\n")
    print(suite, json.dumps(rec)[:220], flush=True)


def setup_tap() -> None:
    subprocess.run(f"ip link del {TAP} 2>/dev/null; ip tuntap add {TAP} mode tap && "
                   f"ip addr add {HOST_IP}/30 dev {TAP} && ip link set {TAP} up", shell=True, check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--suites", default="coldstart,micro,network,agent,security,density")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    suites = a.suites.split(",")

    if "coldstart" in suites:
        for rep in range(a.reps * 4):
            for probe, cmd in (("alpine_true", "true"), ("python_print", "python_print")):
                r = run_vm(cmd)
                write(out, "coldstart", {"probe": probe, "rep": rep, "ms": r["total_ms"],
                                         "ready_ms": r["ready_ms"], "rc": r["rc"]})
    if "micro" in suites:
        for rep in range(a.reps):
            r = run_vm("sysbench")
            write(out, "sysbench", {"rep": rep, **r["payload"][0]})
            disk = fresh_disk()
            try:
                write(out, "fileops", {"rep": rep, **run_vm("fileops", disk)["payload"][0]})
                for job in run_vm("fio", disk)["payload"]:
                    write(out, "fio", {"rep": rep, **job})
                write(out, "pip", {"rep": rep, **run_vm("pip", disk)["payload"][0]})
            finally:
                os.unlink(disk)
    if "network" in suites:
        setup_tap()
        www = pathlib.Path("/tmp/www")
        www.mkdir(exist_ok=True)
        (www / "small.json").write_text(json.dumps({"ok": True, "pad": "x" * 1000}))
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(www))
        handler.log_message = lambda *x: None
        srv = http.server.ThreadingHTTPServer((HOST_IP, 8088), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        iperf = subprocess.Popen(["iperf3", "-s", "-B", HOST_IP], stdout=subprocess.DEVNULL)
        time.sleep(1)
        try:
            for rep in range(a.reps):
                for res in run_vm("net", net=True)["payload"]:
                    for k, v in res.items():
                        write(out, "net", {"rep": rep, "metric": k, "value": v})
        finally:
            iperf.terminate()
            srv.shutdown()
    if "agent" in suites:
        for rep in range(max(1, a.reps // 2)):
            disk = fresh_disk()
            try:
                for res in run_vm("agent", disk)["payload"]:
                    write(out, "agent", {"rep": rep, **res})
            finally:
                os.unlink(disk)
    if "security" in suites:
        write(out, "probe", run_vm("probe")["payload"][0])
        write(out, "scan", run_vm("scan")["payload"][0])
    if "density" in suites:
        n = 10
        for rep in range(max(1, a.reps // 2)):
            subprocess.run("sync; echo 3 > /proc/sys/vm/drop_caches", shell=True)
            time.sleep(3)
            before = int(next(l for l in open("/proc/meminfo") if l.startswith("MemAvailable")).split()[1])
            t = time.perf_counter()
            procs = []
            for _ in range(n):
                with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                    json.dump(config("idle", None, False), f)
                procs.append(subprocess.Popen(["firecracker", "--no-api", "--config-file", f.name],
                                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
            for p in procs:  # wait until every guest reached user space
                for line in p.stdout:
                    if "FC_CMD_END" in line:
                        break
            launch = time.perf_counter() - t
            time.sleep(10)
            after = int(next(l for l in open("/proc/meminfo") if l.startswith("MemAvailable")).split()[1])
            write(out, "density", {"rep": rep, "n": n, "launch_all_s": launch,
                                   "mem_per_sandbox_MiB": (before - after) / n / 1024})
            for p in procs:
                p.kill()
                p.wait()
            time.sleep(3)


if __name__ == "__main__":
    main()
