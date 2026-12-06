#!/usr/bin/env python3
"""Run sandbench workloads inside raw Firecracker microVMs and time the lifecycle.

Timing points (host monotonic clock):
  spawn -> FC_USERSPACE_READY  : VMM start + kernel boot + init to user space
  spawn -> process exit        : full create-run-destroy, comparable to `docker run --rm`
Usage: sudo python3 environments/firecracker/fc_bench.py --out results/raw/<run-id>

--suites snapshot (opt-in, not in the default list): boot once with fc_cmd=snapwait, pause, take a Full
snapshot into /var/tmp/fcsnap/ (vmstate + 2 GiB mem file), then time reps*4 restores (File memory backend,
lazily mmap'd) up to the guest printing "hi". /var/tmp/fcsnap is left in place: delete it when done.
"""
from __future__ import annotations

import argparse
import functools
import http.client
import http.server
import json
import os
import pathlib
import queue
import socket
import subprocess
import tempfile
import threading
import time

FC = "/srv/fc"
VCPUS, MEM_MIB = 2, 2048  # same envelope as --cpus 2 --memory 2g for containers
BOOT_ARGS = "console=ttyS0 reboot=k panic=1 pci=off i8042.noaux i8042.nomux i8042.nopnp i8042.dumbkbd quiet init=/fc-init"
TAP, HOST_IP, GUEST_IP = "fctap0", "172.30.0.1", "172.30.0.2"
SNAP = "/var/tmp/fcsnap"
# Firecracker snapshot API (v1.x): method, path, body in one place so a smoke test can adjust them quickly.
SNAP_API = {
    "pause": ("PATCH", "/vm", {"state": "Paused"}),
    "create": ("PUT", "/snapshot/create", {"snapshot_type": "Full", "snapshot_path": f"{SNAP}/vmstate",
                                           "mem_file_path": f"{SNAP}/mem"}),
    "load": ("PUT", "/snapshot/load", {"snapshot_path": f"{SNAP}/vmstate",
                                       "mem_backend": {"backend_type": "File", "backend_path": f"{SNAP}/mem"},
                                       "resume_vm": True}),
}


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


class UnixHTTP(http.client.HTTPConnection):
    """HTTP over the Firecracker API Unix socket (stdlib only)."""
    def __init__(self, path: str, timeout: float = 120):
        super().__init__("localhost", timeout=timeout)
        self.unix_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.unix_path)


def api(sock: str, op: str) -> None:
    method, path, body = SNAP_API[op]
    c = UnixHTTP(sock)
    try:
        c.request(method, path, json.dumps(body), {"Content-Type": "application/json", "Accept": "application/json"})
        r = c.getresponse()
        text = r.read().decode(errors="replace")
    finally:
        c.close()
    if r.status >= 300:
        raise RuntimeError(f"{method} {path} -> HTTP {r.status}: {text}")


def spawn(sock: str, *extra: str) -> tuple[subprocess.Popen, queue.Queue]:
    """Start Firecracker with an API socket; a thread pumps its console lines into a queue."""
    if os.path.exists(sock):
        os.unlink(sock)
    p = subprocess.Popen(["firecracker", "--api-sock", sock, *extra, "--level", "Error"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    lines: queue.Queue = queue.Queue()

    def pump():
        for line in p.stdout:
            lines.put(line.strip())
        lines.put(None)
    threading.Thread(target=pump, daemon=True).start()
    return p, lines


def next_line(lines: queue.Queue, deadline: float, log: list) -> str:
    left = deadline - time.perf_counter()
    if left <= 0:
        raise TimeoutError("no console output before the deadline")
    try:
        line = lines.get(timeout=left)
    except queue.Empty:
        raise TimeoutError("no console output before the deadline") from None
    if line is None:
        raise EOFError("firecracker exited")
    log.append(line)
    return line


def wait_sock(sock: str, p: subprocess.Popen, deadline: float) -> None:
    while not os.path.exists(sock):
        if p.poll() is not None:
            raise EOFError(f"firecracker exited rc={p.returncode} before creating its API socket")
        if time.perf_counter() > deadline:
            raise TimeoutError("API socket did not appear")
        time.sleep(0.0005)


def stop(p: subprocess.Popen | None, kill: bool = False, grace: float = 10) -> tuple[int | None, bool]:
    """Wait for Firecracker to exit, killing it first if asked or after `grace` s. Returns (rc, killed by us)."""
    if p is None:  # spawn itself failed
        return None, False
    if kill:
        p.kill()
    try:
        return p.wait(timeout=grace), kill
    except subprocess.TimeoutExpired:
        p.kill()
        return p.wait(), True


def drain(lines: queue.Queue | None, log: list, wait: float = 2.0) -> None:
    """Append console lines that were never read (e.g. an error printed before the API socket existed) to log,
    until the pump thread reports EOF or `wait` s pass. Call it after stop(), on failures only."""
    if lines is None:
        return
    end = time.perf_counter() + wait
    while True:
        try:
            line = lines.get(timeout=max(0.0, end - time.perf_counter()))
        except queue.Empty:
            return
        if line is None:
            return
        log.append(line)


def cleanup(*paths: str | None) -> None:
    for path in paths:
        if path and os.path.exists(path):
            os.unlink(path)


def snapshot_create() -> dict:
    """Boot with fc_cmd=snapwait, pause at FC_SNAP_READY, write a Full snapshot. Errors are kept as results."""
    os.makedirs(SNAP, exist_ok=True)
    cleanup(f"{SNAP}/vmstate", f"{SNAP}/mem")
    sock, log, p, lines, cfg = f"/tmp/fcsnap-create-{os.getpid()}.sock", [], None, None, None
    rec = {"ok": False, "ready_ms": None, "pause_ms": None, "create_ms": None, "vmstate_bytes": None,
           "mem_bytes": None, "error": None}
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            cfg = f.name
            json.dump(config("snapwait", None, False), f)
        t0 = time.perf_counter()
        p, lines = spawn(sock, "--config-file", cfg)
        while "FC_SNAP_READY" not in next_line(lines, t0 + 120, log):
            pass
        rec["ready_ms"] = (time.perf_counter() - t0) * 1e3
        t = time.perf_counter()
        api(sock, "pause")
        rec["pause_ms"] = (time.perf_counter() - t) * 1e3
        t = time.perf_counter()
        api(sock, "create")
        rec["create_ms"] = (time.perf_counter() - t) * 1e3
        rec.update(ok=True, vmstate_bytes=os.path.getsize(f"{SNAP}/vmstate"), mem_bytes=os.path.getsize(f"{SNAP}/mem"))
    except Exception as e:  # noqa: BLE001 - a failed snapshot (e.g. under nested virt) is a negative result
        rec["error"] = str(e)[-2000:] or type(e).__name__
    finally:
        rec["rc"], _ = stop(p, kill=True)  # the paused source VM is not needed any more
        if not rec["ok"]:
            drain(lines, log)
            rec["console_tail"] = log[-30:]
        cleanup(sock, cfg)
    return rec


def snapshot_restore(rep: int, timeout: float = 60) -> dict:
    """t0 = spawn; load_ms = /snapshot/load returned (VM resumed); restore_to_output_ms = guest printed "hi";
    total_ms = Firecracker exited. ok only if "hi" and then FC_CMD_END were seen and Firecracker exited by itself
    with rc 0 (the guest reboots after FC_CMD_END) or was stopped by us after FC_CMD_END."""
    sock, log, p, lines = f"/tmp/fcsnap-{os.getpid()}.sock", [], None, None
    rec = {"probe": "python_print", "rep": rep, "load_ms": None, "restore_to_output_ms": None, "ok": False,
           "error": None}
    end_seen = False
    t0 = time.perf_counter()
    try:
        p, lines = spawn(sock)
        wait_sock(sock, p, t0 + timeout)
        api(sock, "load")
        rec["load_ms"] = (time.perf_counter() - t0) * 1e3
        p.stdin.write("go\n")
        p.stdin.flush()
        in_cmd = False
        while True:
            line = next_line(lines, t0 + timeout, log)
            if "FC_CMD_BEGIN" in line:
                in_cmd = True
            elif "FC_CMD_END" in line:
                end_seen = True
                break
            elif in_cmd and line == "hi" and rec["restore_to_output_ms"] is None:
                rec["restore_to_output_ms"] = (time.perf_counter() - t0) * 1e3
    except Exception as e:  # noqa: BLE001 - record, keep going
        rec["error"] = str(e)[-1000:] or type(e).__name__
    finally:
        rec["rc"], killed = stop(p, kill=rec["error"] is not None)
        rec["total_ms"] = (time.perf_counter() - t0) * 1e3
        if rec["error"] is None:
            if rec["restore_to_output_ms"] is None:
                rec["error"] = "FC_CMD_END without 'hi'"
            elif rec["rc"] != 0 and not killed:
                rec["error"] = f"firecracker exited rc={rec['rc']} after FC_CMD_END"
        rec["ok"] = rec["error"] is None and end_seen
        if not rec["ok"]:
            drain(lines, log)
            rec["console_tail"] = log[-30:]
        cleanup(sock)
    return rec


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
    if "snapshot" in suites:
        rec = snapshot_create()
        write(out, "snapshot_create", rec)
        if rec["ok"]:
            for rep in range(a.reps * 4):
                write(out, "snapshot", snapshot_restore(rep))
        else:
            print("snapshot creation failed; restores skipped (see snapshot_create.jsonl)", flush=True)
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
