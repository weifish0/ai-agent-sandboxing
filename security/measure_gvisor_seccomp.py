#!/usr/bin/env python3
"""Measure the actual kernel-installed seccomp BPF allowlist of live sandbox
processes using ptrace(PTRACE_SECCOMP_GET_FILTER).

Intended to fill in the runtime-measured gVisor Sentry & Gofer seccomp allowlist
sizes (and cross-validate against runc / kata-clh) on the lab VM.

Usage (requires root / CAP_SYS_PTRACE on Linux x86_64):
    sudo python3 security/measure_gvisor_seccomp.py --out results/raw/seccomp-allowlist/gvisor_runtime_seccomp.json
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import errno
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import time

# Linux ptrace constants (x86_64)
PTRACE_ATTACH = 16
PTRACE_DETACH = 17
PTRACE_SECCOMP_GET_FILTER = 0x420C

AUDIT_ARCH_X86_64 = 0xC000003E

# Classic BPF classes & ops
BPF_CLASS_MASK = 0x07
BPF_LD = 0x00
BPF_LDX = 0x01
BPF_ST = 0x02
BPF_STX = 0x03
BPF_ALU = 0x04
BPF_JMP = 0x05
BPF_RET = 0x06
BPF_MISC = 0x07

BPF_SIZE_MASK = 0x18
BPF_W = 0x00
BPF_H = 0x08
BPF_B = 0x10

BPF_MODE_MASK = 0xE0
BPF_IMM = 0x00
BPF_ABS = 0x20
BPF_IND = 0x40
BPF_MEM = 0x60
BPF_LEN = 0x80
BPF_MSH = 0xA0

BPF_OP_MASK = 0xF0
BPF_ADD = 0x00
BPF_SUB = 0x10
BPF_MUL = 0x20
BPF_DIV = 0x30
BPF_OR = 0x40
BPF_AND = 0x50
BPF_LSH = 0x60
BPF_RSH = 0x70
BPF_NEG = 0x80
BPF_MOD = 0x90
BPF_XOR = 0xA0

BPF_JA = 0x00
BPF_JEQ = 0x10
BPF_JGT = 0x20
BPF_JGE = 0x30
BPF_JSET = 0x40

BPF_SRC_MASK = 0x08
BPF_K = 0x00
BPF_X = 0x08

BPF_RVAL_MASK = 0x18
BPF_A = 0x10

BPF_TAX = 0x00
BPF_TXA = 0x80

SECCOMP_RET_ACTION_FULL = 0xFFFF0000
SECCOMP_RET_ALLOW = 0x7FFF0000
SECCOMP_RET_LOG = 0x7FFC0000
SECCOMP_RET_TRACE = 0x7FF00000
SECCOMP_RET_USER_NOTIF = 0x7FC00000
SECCOMP_RET_ERRNO = 0x00050000
SECCOMP_RET_TRAP = 0x00030000
SECCOMP_RET_KILL_THREAD = 0x00000000
SECCOMP_RET_KILL_PROCESS = 0x80000000

ACTION_NAMES = {
    SECCOMP_RET_ALLOW: "ALLOW",
    SECCOMP_RET_LOG: "LOG",
    SECCOMP_RET_TRACE: "TRACE",
    SECCOMP_RET_USER_NOTIF: "USER_NOTIF",
    SECCOMP_RET_ERRNO: "ERRNO",
    SECCOMP_RET_TRAP: "TRAP",
    SECCOMP_RET_KILL_THREAD: "KILL_THREAD",
    SECCOMP_RET_KILL_PROCESS: "KILL_PROCESS",
}

U32_MASK = 0xFFFFFFFF


class SockFilter(ctypes.Structure):
    _fields_ = [
        ("code", ctypes.c_uint16),
        ("jt", ctypes.c_uint8),
        ("jf", ctypes.c_uint8),
        ("k", ctypes.c_uint32),
    ]


def load_libc():
    libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    libc.ptrace.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
    libc.ptrace.restype = ctypes.c_long
    return libc


def load_syscall_table() -> dict[int, str]:
    hdr = pathlib.Path("/usr/include/x86_64-linux-gnu/asm/unistd_64.h").read_text()
    return {int(n): name for name, n in re.findall(r"#define __NR_(\w+) (\d+)", hdr)}


def dump_seccomp_filters(pid: int) -> list[list[tuple[int, int, int, int]]]:
    """Attach to pid (or tid), read all stacked seccomp BPF filters, and detach."""
    libc = load_libc()
    if libc.ptrace(PTRACE_ATTACH, pid, None, None) != 0:
        err = ctypes.get_errno()
        raise OSError(err, f"PTRACE_ATTACH({pid}) failed: {os.strerror(err)}")
    try:
        _, status = os.waitpid(pid, 0)
        if not os.WIFSTOPPED(status):
            raise RuntimeError(f"pid {pid} did not stop cleanly: status={status}")
        filters: list[list[tuple[int, int, int, int]]] = []
        idx = 0
        while True:
            n = libc.ptrace(PTRACE_SECCOMP_GET_FILTER, pid, ctypes.c_void_p(idx), None)
            if n < 0:
                err = ctypes.get_errno()
                if err == errno.ENOENT:
                    break
                raise OSError(err, f"PTRACE_SECCOMP_GET_FILTER(pid={pid}, idx={idx}) len failed: {os.strerror(err)}")
            buf = (SockFilter * n)()
            got = libc.ptrace(PTRACE_SECCOMP_GET_FILTER, pid, ctypes.c_void_p(idx), ctypes.byref(buf))
            if got < 0:
                err = ctypes.get_errno()
                raise OSError(err, f"PTRACE_SECCOMP_GET_FILTER(pid={pid}, idx={idx}) read failed: {os.strerror(err)}")
            filters.append([(buf[i].code, buf[i].jt, buf[i].jf, buf[i].k) for i in range(got)])
            idx += 1
        return filters
    finally:
        libc.ptrace(PTRACE_DETACH, pid, None, None)


def eval_filter_for_nr(
    insns: list[tuple[int, int, int, int]],
    nr: int,
    arch: int = AUDIT_ARCH_X86_64,
) -> tuple[set[int], bool]:
    """Symbolically evaluate a cBPF seccomp filter for a concrete (nr, arch).

    Returns (reachable_ret_actions, touched_args_or_ip).
    Values are either concrete uint32 or None (symbolic/unknown: args or ip).
    """
    n_insns = len(insns)
    # State: (pc, A, X, mem_tuple)
    init_mem = (None,) * 16
    stack: list[tuple[int, int | None, int | None, tuple[int | None, ...]]] = [(0, 0, 0, init_mem)]
    visited: set[tuple[int, int | None, int | None, tuple[int | None, ...]]] = set()
    actions: set[int] = set()
    touched_unknown = False

    while stack:
        state = stack.pop()
        if state in visited:
            continue
        visited.add(state)
        pc, A, X, mem = state
        if pc < 0 or pc >= n_insns:
            raise RuntimeError(f"cBPF pc out of range: {pc} / {n_insns}")
        code, jt, jf, k = insns[pc]
        cls = code & BPF_CLASS_MASK

        if cls == BPF_LD:
            mode = code & BPF_MODE_MASK
            size = code & BPF_SIZE_MASK
            if mode == BPF_ABS and size == BPF_W:
                if k == 0:
                    val: int | None = nr
                elif k == 4:
                    val = arch
                else:
                    val = None
                    touched_unknown = True
                stack.append((pc + 1, val, X, mem))
            elif mode == BPF_IMM:
                stack.append((pc + 1, k & U32_MASK, X, mem))
            elif mode == BPF_MEM:
                stack.append((pc + 1, mem[k], X, mem))
            elif mode == BPF_LEN:
                stack.append((pc + 1, 64, X, mem))
            else:
                raise RuntimeError(f"Unsupported BPF_LD code=0x{code:x} k={k}")

        elif cls == BPF_LDX:
            mode = code & BPF_MODE_MASK
            if mode == BPF_IMM:
                stack.append((pc + 1, A, k & U32_MASK, mem))
            elif mode == BPF_MEM:
                stack.append((pc + 1, A, mem[k], mem))
            elif mode == BPF_LEN:
                stack.append((pc + 1, A, 64, mem))
            else:
                raise RuntimeError(f"Unsupported BPF_LDX code=0x{code:x} k={k}")

        elif cls == BPF_ST:
            new_mem = mem[:k] + (A,) + mem[k + 1:]
            stack.append((pc + 1, A, X, new_mem))

        elif cls == BPF_STX:
            new_mem = mem[:k] + (X,) + mem[k + 1:]
            stack.append((pc + 1, A, X, new_mem))

        elif cls == BPF_ALU:
            op = code & BPF_OP_MASK
            if op == BPF_NEG:
                new_a = ((-A) & U32_MASK) if A is not None else None
            else:
                rhs = k if (code & BPF_SRC_MASK) == BPF_K else X
                if A is None or rhs is None:
                    new_a = None
                elif op == BPF_ADD:
                    new_a = (A + rhs) & U32_MASK
                elif op == BPF_SUB:
                    new_a = (A - rhs) & U32_MASK
                elif op == BPF_MUL:
                    new_a = (A * rhs) & U32_MASK
                elif op == BPF_DIV:
                    new_a = (A // rhs) & U32_MASK if rhs != 0 else 0
                elif op == BPF_OR:
                    new_a = (A | rhs) & U32_MASK
                elif op == BPF_AND:
                    new_a = (A & rhs) & U32_MASK
                elif op == BPF_LSH:
                    new_a = (A << (rhs & 31)) & U32_MASK
                elif op == BPF_RSH:
                    new_a = (A >> (rhs & 31)) & U32_MASK
                elif op == BPF_MOD:
                    new_a = (A % rhs) & U32_MASK if rhs != 0 else 0
                elif op == BPF_XOR:
                    new_a = (A ^ rhs) & U32_MASK
                else:
                    raise RuntimeError(f"Unsupported BPF_ALU op=0x{op:x}")
            stack.append((pc + 1, new_a, X, mem))

        elif cls == BPF_JMP:
            op = code & BPF_OP_MASK
            if op == BPF_JA:
                stack.append((pc + 1 + k, A, X, mem))
            else:
                rhs = k if (code & BPF_SRC_MASK) == BPF_K else X
                if A is None or rhs is None:
                    # Symbolic branch: explore both true and false edges
                    stack.append((pc + 1 + jt, A, X, mem))
                    stack.append((pc + 1 + jf, A, X, mem))
                else:
                    if op == BPF_JEQ:
                        cond = A == rhs
                    elif op == BPF_JGT:
                        cond = A > rhs
                    elif op == BPF_JGE:
                        cond = A >= rhs
                    elif op == BPF_JSET:
                        cond = (A & rhs) != 0
                    else:
                        raise RuntimeError(f"Unsupported BPF_JMP op=0x{op:x}")
                    stack.append((pc + 1 + (jt if cond else jf), A, X, mem))

        elif cls == BPF_RET:
            rval = code & BPF_RVAL_MASK
            if rval == BPF_K:
                actions.add(k & SECCOMP_RET_ACTION_FULL)
            elif rval == BPF_A:
                if A is None:
                    raise RuntimeError("Symbolic BPF_RET|BPF_A encountered")
                actions.add(A & SECCOMP_RET_ACTION_FULL)
            else:
                raise RuntimeError(f"Unsupported BPF_RET code=0x{code:x}")

        elif cls == BPF_MISC:
            if (code & 0xF8) == BPF_TAX:
                stack.append((pc + 1, A, A, mem))
            elif (code & 0xF8) == BPF_TXA:
                stack.append((pc + 1, X, X, mem))
            else:
                raise RuntimeError(f"Unsupported BPF_MISC code=0x{code:x}")
        else:
            raise RuntimeError(f"Unknown BPF class 0x{cls:x}")

    return actions, touched_unknown


def analyze_filter_stack(
    filters: list[list[tuple[int, int, int, int]]],
    syscall_table: dict[int, str],
) -> dict:
    """Analyze a stack of seccomp filters across all x86_64 syscalls in unistd_64.h."""
    unconditional: list[str] = []
    arg_restricted: list[str] = []
    denied_count = 0
    non_allow_actions: dict[str, int] = {}

    for nr in sorted(syscall_table):
        name = syscall_table[nr]
        if not filters:
            unconditional.append(name)
            continue

        # Every filter in the stack must be able to ALLOW for the syscall to be allowed.
        all_uncond = True
        any_denied_always = False
        for insns in filters:
            acts, _ = eval_filter_for_nr(insns, nr)
            if SECCOMP_RET_ALLOW not in acts:
                any_denied_always = True
                for a in acts:
                    an = ACTION_NAMES.get(a, f"0x{a:08x}")
                    non_allow_actions[an] = non_allow_actions.get(an, 0) + 1
                break
            if len(acts) > 1:
                all_uncond = False

        if any_denied_always:
            denied_count += 1
        elif all_uncond:
            unconditional.append(name)
        else:
            arg_restricted.append(name)

    total_allowed = sorted(unconditional + arg_restricted)
    return {
        "filter_stack_depth": len(filters),
        "filter_instruction_counts": [len(f) for f in filters],
        "unistd_64_syscall_universe": len(syscall_table),
        "counts": {
            "total_allowed": len(total_allowed),
            "unconditional_allowed": len(unconditional),
            "argument_restricted_allowed": len(arg_restricted),
            "denied": denied_count,
        },
        "denied_action_histogram": non_allow_actions,
        "syscalls": {
            "total_allowed": total_allowed,
            "unconditional_allowed": sorted(unconditional),
            "argument_restricted_allowed": sorted(arg_restricted),
        },
    }


def find_cgroup_procs(cid: str) -> list[dict]:
    cg = pathlib.Path(f"/sys/fs/cgroup/system.slice/docker-{cid}.scope")
    procs = []
    for pid_s in (cg / "cgroup.procs").read_text().split():
        pid = int(pid_s)
        try:
            comm = pathlib.Path(f"/proc/{pid}/comm").read_text().strip()
            cmdline = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", "replace").strip()
            status = pathlib.Path(f"/proc/{pid}/status").read_text()
            seccomp = next((l.split(":", 1)[1].strip() for l in status.splitlines() if l.startswith("Seccomp:")), "?")
            seccomp_filters = next((l.split(":", 1)[1].strip() for l in status.splitlines() if l.startswith("Seccomp_filters:")), "?")
        except OSError:
            continue
        # Also inspect threads for per-thread seccomp differences (e.g. CLH vmm vs vcpu)
        threads = []
        for tdir in sorted(pathlib.Path(f"/proc/{pid}/task").iterdir()):
            tid = int(tdir.name)
            try:
                tcomm = (tdir / "comm").read_text().strip()
                tstat = (tdir / "status").read_text()
                tsec = next((l.split(":", 1)[1].strip() for l in tstat.splitlines() if l.startswith("Seccomp:")), "?")
                tflt = next((l.split(":", 1)[1].strip() for l in tstat.splitlines() if l.startswith("Seccomp_filters:")), "?")
                threads.append({"tid": tid, "comm": tcomm, "seccomp": tsec, "seccomp_filters": tflt})
            except OSError:
                continue
        procs.append({
            "pid": pid,
            "comm": comm,
            "cmdline": cmdline[:200],
            "seccomp": seccomp,
            "seccomp_filters": seccomp_filters,
            "threads": threads,
        })
    return procs


def measure_runtime(runtime: str, syscall_table: dict[int, str], targets: list[str]) -> dict:
    cid = subprocess.run(
        ["docker", "run", "-d", "--runtime", runtime, "--cpus", "2", "--memory", "2g",
         "sandbench:latest", "sleep", "300"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    try:
        time.sleep(2)
        procs = find_cgroup_procs(cid)
        measured = {}
        for p in procs:
            # Identify logical component name
            if p["cmdline"].startswith("runsc-gofer"):
                role = "gofer"
            elif p["cmdline"].startswith("runsc-sandbox") or p["comm"] == "gvisor_sentry":
                if not p["cmdline"]:
                    continue  # skip sentry child stubs
                role = "sentry"
            elif p["comm"] == "sleep":
                role = "workload"
            elif p["comm"] == "cloud-hyperviso":
                role = "vmm_process"
            elif p["comm"] == "qemu-system-x86":
                role = "qemu_vmm"
            elif p["comm"] == "containerd-shim" and runtime == "kata-dragonball":
                role = "dragonball_vmm"
            else:
                continue

            if role not in targets:
                continue

            if role == "vmm_process":
                # Measure distinct thread comms (e.g., vmm, vcpu0, http-server)
                per_thread = {}
                seen_comms: set[str] = set()
                for t in p["threads"]:
                    tc = t["comm"]
                    if tc in seen_comms or t["seccomp"] != "2":
                        continue
                    seen_comms.add(tc)
                    flts = dump_seccomp_filters(t["tid"])
                    per_thread[tc] = analyze_filter_stack(flts, syscall_table)
                measured[role] = {"per_thread_sample": per_thread}
            else:
                if p["seccomp"] != "2":
                    measured[role] = {
                        "seccomp_mode": p["seccomp"],
                        "note": "seccomp filter mode not active",
                    }
                    continue
                flts = dump_seccomp_filters(p["pid"])
                info = analyze_filter_stack(flts, syscall_table)
                info["proc_comm"] = p["comm"]
                info["seccomp_mode"] = p["seccomp"]
                info["seccomp_filters_status"] = p["seccomp_filters"]
                measured[role] = info
        return measured
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    table = load_syscall_table()
    result = {
        "schema_version": 1,
        "method": "ptrace(PTRACE_SECCOMP_GET_FILTER) + exact cBPF forward-DAG evaluation across /usr/include/x86_64-linux-gnu/asm/unistd_64.h",
        "arch": "x86_64",
        "unistd_64_count": len(table),
        "kernel": os.uname().release,
        "runtimes": {
            "runsc": measure_runtime("runsc", table, ["sentry", "gofer"]),
            "runsc-kvm": measure_runtime("runsc-kvm", table, ["sentry", "gofer"]),
            "runc_validation": measure_runtime("runc", table, ["workload"]),
            "kata-clh_validation": measure_runtime("kata-clh", table, ["vmm_process"]),
            "kata-qemu_validation": measure_runtime("kata-qemu", table, ["qemu_vmm"]),
            "kata-dragonball_validation": measure_runtime("kata-dragonball", table, ["dragonball_vmm"]),
        },
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")

    for rt, comps in result["runtimes"].items():
        for role, data in comps.items():
            if "counts" in data:
                c = data["counts"]
                print(
                    f"{rt:20s} {role:10s} depth={data['filter_stack_depth']} "
                    f"insns={data['filter_instruction_counts']} "
                    f"total={c['total_allowed']} uncond={c['unconditional_allowed']} "
                    f"arg_restr={c['argument_restricted_allowed']}",
                    flush=True,
                )
            elif "per_thread_sample" in data:
                for tc, tdata in sorted(data["per_thread_sample"].items()):
                    c = tdata["counts"]
                    print(
                        f"{rt:20s} {tc:16s} depth={tdata['filter_stack_depth']} "
                        f"total={c['total_allowed']} uncond={c['unconditional_allowed']} "
                        f"arg_restr={c['argument_restricted_allowed']}",
                        flush=True,
                    )


if __name__ == "__main__":
    main()
