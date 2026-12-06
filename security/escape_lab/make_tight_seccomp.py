#!/usr/bin/env python3
"""Generate a tightened seccomp profile derived from Docker 29.10.1's pinned
default profile (moby/moby @ 54cd494d0b39abfc7a958fcc876f706271f8b909).

Removes mount/filesystem, namespace-switch, ptrace/process_vm, kernel-module,
handle-open, keyring, and bpf/perf syscalls while keeping normal Python/shell
agent workloads functional.

Usage:
    python3 -I security/escape_lab/make_tight_seccomp.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import tempfile
import urllib.request

MOBY_COMMIT = "54cd494d0b39abfc7a958fcc876f706271f8b909"
RAW_URL = (
    f"https://raw.githubusercontent.com/moby/moby/{MOBY_COMMIT}/"
    "vendor/github.com/moby/profiles/seccomp/default.json"
)
EXPECTED_SHA256 = "6416b47770785a41ac59073cdc77d9fe98517df2799dc83ef207e622de3053f6"

# Syscalls stripped from Docker's default profile (even when capabilities are held).
STRIP_SYSCALLS = frozenset({
    # Mount / filesystem manipulation
    "mount", "umount", "umount2", "pivot_root", "chroot",
    "fsopen", "fsconfig", "fsmount", "fspick", "move_mount", "open_tree", "mount_setattr",
    # Namespace & process-memory / tracing primitives
    "unshare", "setns", "ptrace", "process_vm_readv", "process_vm_writev", "userfaultfd",
    # File-handle escape primitives
    "open_by_handle_at", "name_to_handle_at",
    # Kernel extension / observability / keyring
    "bpf", "perf_event_open", "init_module", "finit_module", "delete_module",
    "kexec_load", "kexec_file_load", "keyctl", "add_key", "request_key",
})


def main() -> None:
    out_path = pathlib.Path(__file__).resolve().parent / "seccomp_tight.json"
    with tempfile.TemporaryDirectory(prefix="docker-seccomp-src-") as td:
        src = pathlib.Path(td) / "default.json"
        req = urllib.request.Request(RAW_URL, headers={"User-Agent": "ai-agent-sandboxing/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        digest = hashlib.sha256(data).hexdigest()
        if digest != EXPECTED_SHA256:
            raise SystemExit(f"SHA256 mismatch: got {digest}, expected {EXPECTED_SHA256}")
        src.write_bytes(data)
        profile = json.loads(src.read_text())

    removed_found: set[str] = set()
    new_rules = []
    for rule in profile.get("syscalls", []):
        action = rule.get("action")
        names = rule.get("names", [])
        if action == "SCMP_ACT_ALLOW":
            kept = []
            for n in names:
                if n in STRIP_SYSCALLS:
                    removed_found.add(n)
                else:
                    kept.append(n)
            if kept:
                r = dict(rule)
                r["names"] = kept
                new_rules.append(r)
        else:
            new_rules.append(rule)

    profile["syscalls"] = new_rules
    out_path.write_text(json.dumps(profile, indent=2) + "\n")
    print(f"Wrote {out_path} (base SHA256 verified; stripped {len(removed_found)} syscalls: {sorted(removed_found)})")


if __name__ == "__main__":
    main()
