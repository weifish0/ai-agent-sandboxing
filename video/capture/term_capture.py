#!/usr/bin/env python3
"""Record real terminal sessions on the lab VM for the demo video.

Each command runs for real; we store the command, its combined output and its
wall time, and the Remotion scenes replay them verbatim (typing animation only).
    sudo python3 video/capture/term_capture.py > sessions.json
"""
import json
import subprocess
import time

SESSIONS = {
    "runtimes": [
        "kvm-ok",
        "docker info --format '{{json .Runtimes}}' | jq -c keys",
    ],
    "identity": [
        "docker run --rm --runtime runc alpine:3.20 uname -r",
        "docker run --rm --runtime runsc alpine:3.20 uname -r",
        "docker run --rm --runtime kata-clh alpine:3.20 uname -r",
        "docker run --rm --runtime kata-clh alpine:3.20 sh -c 'dmesg | grep -m1 DMI'",
    ],
    "agent": [
        "head -c 600 /tmp/socket_echo.py",
        "docker run --rm --runtime runsc sandbench:latest python3 /opt/bench/workloads/run_task.py socket_echo",
        "docker run --rm --runtime kata-clh --cpus 2 --memory 2g sandbench:latest python3 /opt/bench/workloads/run_task.py socket_echo",
    ],
    "escape_runc": [
        "docker run --rm --privileged --runtime runc alpine:3.20 sh -c 'mount /dev/sda1 /mnt && cat /mnt/root/HOST_FLAG.txt'",
    ],
    "escape_gvisor": [
        "docker run --rm --privileged --runtime runsc alpine:3.20 sh -c 'ls /dev/sda1; mount /dev/sda1 /mnt && cat /mnt/root/HOST_FLAG.txt'",
        "docker run --rm -v /var/run/docker.sock:/var/run/docker.sock --runtime runsc sandbench:latest curl -sS --unix-socket /var/run/docker.sock http://x/version",
    ],
    "escape_kata": [
        "docker run --rm --privileged --runtime kata-clh alpine:3.20 sh -c 'mount /dev/sda1 /mnt' 2>&1 | head -c 220",
    ],
}


def run(cmd: str) -> dict:
    t = time.perf_counter()
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=300)
    return {"cmd": cmd, "out": (p.stdout + p.stderr).strip()[:1500], "rc": p.returncode,
            "secs": round(time.perf_counter() - t, 2)}


if __name__ == "__main__":
    import json as _j
    code = next(_j.loads(l)["code"] for l in open("/root/repo/agent/tasks/tasks.jsonl")
                if _j.loads(l)["id"] == "socket_echo")
    open("/tmp/socket_echo.py", "w").write(code)
    print(json.dumps({k: [run(c) for c in v] for k, v in SESSIONS.items()}, indent=1))
