#!/usr/bin/env python3
"""Parse static seccomp allowlists from pinned upstream sources.

Unlike ``security/host_syscalls.py`` (which traces host syscalls observed during
one workload), this script measures the *static* seccomp allowlist size from
the exact upstream source files matching ``results/raw/security-n2s8/host.json``.

Threat-model distinction (preserved in the output JSON):
- ``runc`` (Docker default seccomp profile): the untrusted workload invokes the
  host kernel directly, so the allowlist bounds the workload itself.
- ``firecracker``, ``kata-clh`` (Cloud Hypervisor VMM), ``gvisor`` (Sentry),
  and ``kata-qemu`` (QEMU VMM): the workload never calls the host kernel
  directly; the seccomp filter bounds what a *compromised* sandbox component
  could call after a guest/Sentry compromise.

Usage (isolated mode recommended when parsing downloaded files):
    python3 -I security/seccomp_allowlist.py
    python3 -I security/seccomp_allowlist.py --out results/raw/seccomp-allowlist/seccomp_allowlist.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
import tempfile
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "results" / "raw" / "seccomp-allowlist" / "seccomp_allowlist.json"

# Upstream pins matching results/raw/security-n2s8/host.json.
PINS = {
    "moby": {
        "repo": "moby/moby",
        "version": "29.10.1",
        "tag": "docker-v29.10.1",
        "commit_sha": "54cd494d0b39abfc7a958fcc876f706271f8b909",
        "seccomp_path": "vendor/github.com/moby/profiles/seccomp/default.json",
        "caps_path": "daemon/pkg/oci/caps/defaults.go",
    },
    "firecracker": {
        "repo": "firecracker-microvm/firecracker",
        "version": "v1.18.0",
        "tag": "v1.18.0",
        "commit_sha": "eaf83bb718a559d324613d566eaf776b31a62340",
        "seccomp_path": "resources/seccomp/x86_64-unknown-linux-musl.json",
    },
    "cloud_hypervisor": {
        "repo": "cloud-hypervisor/cloud-hypervisor",
        "version": "v54.1",
        "tag": "v54.1",
        "commit_sha": "74aeae19cb1ee2c44d33796b0e4e95e1a68e94dd",
        "seccomp_path": "vmm/src/seccomp_filters.rs",
    },
    "gvisor": {
        "repo": "google/gvisor",
        "version": "release-20261123.2",
        "tag": "release-20261123.2",
        "commit_sha": "de7dc4736c29acb9c3ed24e1a87103993da34954",
    },
    "kata": {
        "repo": "kata-containers/kata-containers",
        "version": "4.4.0",
        "tag": "4.4.0",
        "tag_commit_sha": "f9cbda4d235b345340bf461e4aaba8c89e841d8d",
        # Exact runtime-rs shim commit recorded in results/raw/security-n2s8/host.json.
        # Tag 4.4.0 differs only in .github/workflows/release-{amd64,arm64}.yaml.
        "commit_sha": "3fa2b14eec026be731b345ca955eed4cdc74db26",
        "qemu_config_path": "src/runtime-rs/config/configuration-qemu-runtime-rs.toml.in",
        "clh_config_path": "src/runtime-rs/config/configuration-clh-runtime-rs.toml.in",
        "makefile_path": "src/runtime-rs/Makefile",
        "qemu_cmdline_path": "src/runtime-rs/crates/hypervisor/src/qemu/cmdline_generator.rs",
        "seccomp_doc_path": "docs/how-to/how-to-use-seccomp-with-runtime-rs.md",
    },
}

HOST_KERNEL_VERSION = (7, 0)
HOST_KERNEL_STRING = "7.0.0-1018-gcp"


def github_blob_url(repo: str, commit_sha: str, path: str) -> str:
    return f"https://github.com/{repo}/blob/{commit_sha}/{path}"


def github_raw_url(repo: str, commit_sha: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{commit_sha}/{path}"


def ensure_outside_repo(path: pathlib.Path) -> pathlib.Path:
    resolved = path.resolve()
    repo_resolved = REPO_ROOT.resolve()
    try:
        resolved.relative_to(repo_resolved)
    except ValueError:
        return resolved
    raise SystemExit(
        f"ERROR: cache directory {resolved} must be OUTSIDE the repository ({repo_resolved})."
    )


def download_pinned(cache_dir: pathlib.Path, key: str, raw_url: str) -> tuple[pathlib.Path, str]:
    dest = cache_dir / key
    if not dest.exists():
        req = urllib.request.Request(
            raw_url,
            headers={"User-Agent": "ai-agent-sandboxing-seccomp-allowlist/1.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        dest.write_bytes(data)
    raw = dest.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    return dest, digest


def parse_kernel_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def parse_docker_seccomp(cache_dir: pathlib.Path) -> dict:
    pin = PINS["moby"]
    seccomp_raw_url = github_raw_url(pin["repo"], pin["commit_sha"], pin["seccomp_path"])
    caps_raw_url = github_raw_url(pin["repo"], pin["commit_sha"], pin["caps_path"])

    seccomp_file, seccomp_sha = download_pinned(cache_dir, "moby_default.json", seccomp_raw_url)
    caps_file, caps_sha = download_pinned(cache_dir, "moby_caps_defaults.go", caps_raw_url)

    profile = json.loads(seccomp_file.read_text(encoding="utf-8"))
    caps_src = caps_file.read_text(encoding="utf-8")

    # Parse DefaultCapabilities() string literals from daemon/pkg/oci/caps/defaults.go.
    fn_match = re.search(
        r"func\s+DefaultCapabilities\s*\(\s*\)\s*\[\]string\s*\{([^}]*)\}",
        caps_src,
        re.S,
    )
    if not fn_match:
        raise ValueError("Could not locate DefaultCapabilities() in moby defaults.go")
    default_caps = sorted(set(re.findall(r'"(CAP_[A-Z0-9_]+)"', fn_match.group(1))))
    default_caps_set = set(default_caps)

    arch = "amd64"  # libseccomp native arch string for x86_64 in moby/profiles/seccomp

    unconditional_always: set[str] = set()
    unconditional_min_kernel: set[str] = set()
    unconditional_arg_restricted: set[str] = set()
    default_cap_allowed: set[str] = set()
    non_default_cap_allowed: set[str] = set()
    by_non_default_cap: dict[str, set[str]] = {}
    explicit_errno_without_sys_admin: set[str] = set()

    for rule in profile["syscalls"]:
        exc = rule.get("excludes") or {}
        inc = rule.get("includes") or {}

        if exc.get("arches") and arch in exc["arches"]:
            continue
        if inc.get("arches") and arch not in inc["arches"]:
            continue

        min_kernel = inc.get("minKernel")
        if min_kernel is not None and HOST_KERNEL_VERSION < parse_kernel_tuple(min_kernel):
            continue
        exc_min_kernel = exc.get("minKernel")
        if exc_min_kernel is not None and HOST_KERNEL_VERSION >= parse_kernel_tuple(exc_min_kernel):
            continue

        names = list(rule.get("names") or [])
        if "name" in rule and rule["name"]:
            names.append(rule["name"])

        action = rule.get("action")
        inc_caps = set(inc.get("caps") or [])
        exc_caps = set(exc.get("caps") or [])
        has_args = bool(rule.get("args"))

        if action != "SCMP_ACT_ALLOW":
            if action == "SCMP_ACT_ERRNO" and "CAP_SYS_ADMIN" in exc_caps:
                explicit_errno_without_sys_admin.update(names)
            continue

        if not inc_caps:
            # Active when holding 0 capabilities (and with Docker's default caps,
            # since none of exc_caps like CAP_SYS_ADMIN are in default_caps).
            if exc_caps & default_caps_set:
                raise ValueError(f"Unexpected excludes.caps overlap with default caps: {exc_caps}")
            for name in names:
                if min_kernel is not None:
                    unconditional_min_kernel.add(name)
                else:
                    unconditional_always.add(name)
                if has_args:
                    unconditional_arg_restricted.add(name)
        elif inc_caps.issubset(default_caps_set):
            default_cap_allowed.update(names)
        else:
            non_default_cap_allowed.update(names)
            for cap in inc_caps:
                by_non_default_cap.setdefault(cap, set()).update(names)

    unconditional_x86_64 = unconditional_always | unconditional_min_kernel
    additional_with_default_caps = default_cap_allowed - unconditional_x86_64
    total_with_default_caps = unconditional_x86_64 | additional_with_default_caps
    additional_with_non_default_caps = non_default_cap_allowed - total_with_default_caps
    non_default_overlap = non_default_cap_allowed & total_with_default_caps
    total_all_allow_x86_64 = total_with_default_caps | additional_with_non_default_caps

    return {
        "runtime_label": "runc (Docker 29.10.1 default seccomp profile)",
        "status": "measured_static",
        "threat_step": "untrusted_workload_direct_to_host_kernel",
        "bounded_component": "untrusted container workload",
        "version": pin["version"],
        "tag": pin["tag"],
        "commit_sha": pin["commit_sha"],
        "source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["seccomp_path"]),
        "raw_url": seccomp_raw_url,
        "source_sha256": seccomp_sha,
        "default_caps_source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["caps_path"]),
        "default_caps_raw_url": caps_raw_url,
        "default_caps_source_sha256": caps_sha,
        "default_action": profile.get("defaultAction"),
        "default_errno_ret": profile.get("defaultErrnoRet"),
        "default_capabilities": default_caps,
        "counts": {
            "unconditional_x86_64": len(unconditional_x86_64),
            "unconditional_always": len(unconditional_always),
            "unconditional_min_kernel_4_8": len(unconditional_min_kernel),
            "unconditional_argument_restricted": len(unconditional_arg_restricted),
            "additional_with_default_caps": len(additional_with_default_caps),
            "total_with_default_caps": len(total_with_default_caps),
            "additional_with_non_default_caps": len(additional_with_non_default_caps),
            "non_default_cap_rules_overlap_with_unconditional": len(non_default_overlap),
            "total_all_allow_rules_x86_64": len(total_all_allow_x86_64),
            "explicit_errno_without_sys_admin": len(explicit_errno_without_sys_admin),
        },
        "syscalls": {
            "unconditional_x86_64": sorted(unconditional_x86_64),
            "unconditional_min_kernel_4_8": sorted(unconditional_min_kernel),
            "unconditional_argument_restricted": sorted(unconditional_arg_restricted),
            "additional_with_default_caps": sorted(additional_with_default_caps),
            "total_with_default_caps": sorted(total_with_default_caps),
            "additional_with_non_default_caps": sorted(additional_with_non_default_caps),
            "non_default_cap_rules_overlap_with_unconditional": sorted(non_default_overlap),
            "by_non_default_capability": {
                cap: sorted(names) for cap, names in sorted(by_non_default_cap.items())
            },
            "explicit_errno_without_sys_admin": sorted(explicit_errno_without_sys_admin),
        },
        "notes": [
            "THREAT STEP: Under runc, the untrusted workload calls the host kernel directly; this allowlist bounds the workload itself.",
            "In moby docker-v29.10.1, profiles/seccomp/default.json no longer exists at repo root; the profile moved to github.com/moby/profiles/seccomp (v0.3.0 in go.mod) and is vendored at vendor/github.com/moby/profiles/seccomp/default.json.",
            "Docker's 14 default capabilities were parsed from daemon/pkg/oci/caps/defaults.go at the same tag. Only CAP_SYS_CHROOT unlocks an additional seccomp entry (chroot).",
            "process_vm_readv, process_vm_writev, and ptrace require minKernel >= 4.8 with no capabilities (satisfied by host kernel 7.0.0-1018-gcp); they also appear under CAP_SYS_PTRACE for pre-4.8 kernels.",
            "Three unconditionally allowed syscalls carry argument restrictions: clone (masked-eq blocking CLONE_NEW* unless CAP_SYS_ADMIN is held), personality (5 allowed arg0 values), and socket (30 allowed arg0 address-family rules). clone3 returns ENOSYS (38) unless CAP_SYS_ADMIN is held.",
            "The JSON allowlist counts distinct syscall names active for archMap SCMP_ARCH_X86_64 (with sub-architectures SCMP_ARCH_X86 and SCMP_ARCH_X32), so it includes 32-bit/time64 compat names (e.g. chown32, stat64, mmap2, socketcall) and unguarded names like riscv_hwprobe that libseccomp skips on x86_64.",
        ],
    }


def parse_firecracker_seccomp(cache_dir: pathlib.Path) -> dict:
    pin = PINS["firecracker"]
    raw_url = github_raw_url(pin["repo"], pin["commit_sha"], pin["seccomp_path"])
    fc_file, fc_sha = download_pinned(cache_dir, "firecracker_x86_64.json", raw_url)

    data = json.loads(fc_file.read_text(encoding="utf-8"))

    threads_out: dict[str, dict] = {}
    per_thread_counts: dict[str, dict] = {}
    union_all: set[str] = set()
    union_unrestricted_anywhere: set[str] = set()
    union_restricted_anywhere: set[str] = set()

    for thread_name in sorted(data.keys()):
        spec = data[thread_name]
        entries = spec["filter"]
        distinct = sorted({e["syscall"] for e in entries})
        arg_restricted = sorted({e["syscall"] for e in entries if e.get("args")})
        unrestricted = sorted({e["syscall"] for e in entries if not e.get("args")})
        ioctl_entries = sum(1 for e in entries if e["syscall"] == "ioctl")

        union_all.update(distinct)
        union_restricted_anywhere.update(arg_restricted)
        union_unrestricted_anywhere.update(unrestricted)

        per_thread_counts[thread_name] = {
            "distinct_syscalls": len(distinct),
            "argument_restricted": len(arg_restricted),
            "unrestricted": len(unrestricted),
            "filter_entries": len(entries),
            "ioctl_entries": ioctl_entries,
        }
        threads_out[thread_name] = {
            "default_action": spec.get("default_action"),
            "filter_action": spec.get("filter_action"),
            "syscalls": distinct,
            "argument_restricted_syscalls": arg_restricted,
            "unrestricted_syscalls": unrestricted,
        }

    always_restricted = sorted(union_restricted_anywhere - union_unrestricted_anywhere)
    any_restricted = sorted(union_restricted_anywhere)
    mixed_restriction = sorted(union_restricted_anywhere & union_unrestricted_anywhere)

    return {
        "runtime_label": "Firecracker v1.18.0 VMM",
        "status": "measured_static",
        "threat_step": "compromised_sandbox_component_to_host_kernel",
        "bounded_component": "Firecracker VMM host threads (vmm, api, vcpu)",
        "version": pin["version"],
        "tag": pin["tag"],
        "commit_sha": pin["commit_sha"],
        "source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["seccomp_path"]),
        "raw_url": raw_url,
        "source_sha256": fc_sha,
        "counts": {
            "union_distinct": len(union_all),
            "union_argument_restricted_all_threads": len(always_restricted),
            "union_argument_restricted_any_thread": len(any_restricted),
            "per_thread": per_thread_counts,
        },
        "threads": threads_out,
        "union_syscalls": sorted(union_all),
        "union_argument_restricted_all_threads": always_restricted,
        "union_argument_restricted_any_thread": any_restricted,
        "union_mixed_restriction_across_threads": mixed_restriction,
        "notes": [
            "THREAT STEP: The untrusted workload runs inside a KVM guest kernel and never invokes the host kernel directly; this allowlist bounds what a compromised Firecracker VMM thread can call.",
            "api (32) and vcpu (27) are strict subsets of vmm (51), so the union across all three thread filters is 51 distinct syscalls.",
            "14 syscalls are argument-restricted in every thread that permits them; madvise is unrestricted in vmm but argument-restricted (MADV_DONTNEED) in api and vcpu, giving 15 syscalls with argument conditions in at least one thread.",
            "A single syscall name can still span a broad kernel subsystem: ioctl accounts for 24 filter entries in vmm and 19 in vcpu (primarily KVM and virtio/tap ioctls).",
        ],
    }


def _split_top_level(expr: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in expr:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    rem = "".join(buf).strip()
    if rem:
        parts.append(rem)
    return parts


def _eval_rust_cfg(expr: str, arch: str, features: frozenset[str]) -> bool:
    expr = " ".join(expr.split())
    if expr.startswith("all(") and expr.endswith(")"):
        return all(_eval_rust_cfg(p, arch, features) for p in _split_top_level(expr[4:-1]))
    if expr.startswith("any(") and expr.endswith(")"):
        return any(_eval_rust_cfg(p, arch, features) for p in _split_top_level(expr[4:-1]))
    if expr.startswith("not(") and expr.endswith(")"):
        return not _eval_rust_cfg(expr[4:-1], arch, features)
    m = re.fullmatch(r'target_arch\s*=\s*"([^"]+)"', expr)
    if m:
        return m.group(1) == arch
    m = re.fullmatch(r'feature\s*=\s*"([^"]+)"', expr)
    if m:
        return m.group(1) in features
    raise ValueError(f"Unsupported Rust cfg predicate: {expr!r}")


def _extract_delimited(text: str, start: int, open_ch: str, close_ch: str) -> tuple[str, int]:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == open_ch:
            depth += 1
        elif text[i] == close_ch:
            depth -= 1
            if depth == 0:
                return text[start : i + 1], i + 1
    raise ValueError(f"Unmatched {open_ch!r} at offset {start}")


def _parse_clh_vec_rules(
    vec_inner: str, arch: str, features: frozenset[str]
) -> list[tuple[str, bool]]:
    cleaned = re.sub(r"//[^\n]*", "", vec_inner)
    items: list[tuple[str, bool]] = []
    pending_cfgs: list[str] = []
    i = 0
    n = len(cleaned)
    while i < n:
        if cleaned[i].isspace() or cleaned[i] == ",":
            i += 1
            continue
        if cleaned.startswith("#[cfg(", i):
            attr, end = _extract_delimited(cleaned, i + 1, "[", "]")
            pending_cfgs.append(attr[5:-2])
            i = end
            continue
        if cleaned[i] == "(":
            tup, end = _extract_delimited(cleaned, i, "(", ")")
            enabled = all(_eval_rust_cfg(c, arch, features) for c in pending_cfgs)
            pending_cfgs = []
            m = re.search(r"libc::SYS_(\w+)\s*,(.*)\)$", tup, re.S)
            if not m:
                raise ValueError(f"Unrecognized Cloud Hypervisor rule tuple: {tup!r}")
            syscall_name = m.group(1)
            rule_expr = m.group(2).strip()
            is_arg_restricted = rule_expr != "vec![]"
            if enabled:
                items.append((syscall_name, is_arg_restricted))
            i = end
            continue
        raise ValueError(f"Unexpected token in Cloud Hypervisor vec![]: {cleaned[i:i+40]!r}")
    return items


def parse_cloud_hypervisor_seccomp(cache_dir: pathlib.Path) -> dict:
    pin = PINS["cloud_hypervisor"]
    kata_pin = PINS["kata"]

    raw_url = github_raw_url(pin["repo"], pin["commit_sha"], pin["seccomp_path"])
    clh_file, clh_sha = download_pinned(cache_dir, "clh_seccomp_filters.rs", raw_url)
    src = clh_file.read_text(encoding="utf-8")

    # Also verify Kata 4.4.0's default configuration-clh-runtime-rs.toml.in leaves seccomp enabled.
    kata_clh_raw_url = github_raw_url(
        kata_pin["repo"], kata_pin["commit_sha"], kata_pin["clh_config_path"]
    )
    kata_clh_file, kata_clh_sha = download_pinned(
        cache_dir, "kata_clh_config.toml.in", kata_clh_raw_url
    )
    kata_clh_text = kata_clh_file.read_text(encoding="utf-8")
    clh_disable_match = re.search(r"^\s*disable_seccomp\s*=\s*(true|false)\b", kata_clh_text, re.M)
    if not clh_disable_match:
        raise ValueError("Could not locate disable_seccomp setting in Kata CLH config template")
    kata_disable_seccomp_default = clh_disable_match.group(1) == "true"

    arch = "x86_64"
    default_features: frozenset[str] = frozenset()

    fn_pat = re.compile(
        r"((?:#\[cfg\([^\n]*\)\]\s*)?)fn\s+(\w+_thread_rules)\s*\([^)]*\)[^{]*\{",
        re.S,
    )
    raw_funcs: dict[str, tuple[bool, list[tuple[str, bool]]]] = {}
    for m in fn_pat.finditer(src):
        fn_cfg = m.group(1).strip()
        fn_name = m.group(2)
        fn_enabled = True
        if fn_cfg:
            cfg_inner = re.search(r"#\[cfg\((.*)\)\]", fn_cfg, re.S)
            if not cfg_inner:
                raise ValueError(f"Could not parse fn cfg: {fn_cfg!r}")
            fn_enabled = _eval_rust_cfg(cfg_inner.group(1), arch, default_features)
        body, _ = _extract_delimited(src, m.end() - 1, "{", "}")
        vec_match = re.search(r"vec!\[", body)
        if not vec_match:
            raise ValueError(f"No vec![] found in {fn_name}")
        vec_str, _ = _extract_delimited(body, vec_match.end() - 1, "[", "]")
        items = _parse_clh_vec_rules(vec_str[1:-1], arch, default_features)
        raw_funcs[fn_name] = (fn_enabled, items)

    if "common_thread_rules" not in raw_funcs:
        raise ValueError("common_thread_rules not found in Cloud Hypervisor seccomp_filters.rs")

    # Verify get_seccomp_rules() fallback rules for openat and prctl are present in source.
    if "libc::SYS_openat" not in src[src.index("fn get_seccomp_rules") :] or (
        "libc::SYS_prctl" not in src[src.index("fn get_seccomp_rules") :]
    ):
        raise ValueError("Expected fallback openat/prctl logic in get_seccomp_rules()")

    common_rules = dict(raw_funcs["common_thread_rules"][1])

    threads_out: dict[str, dict] = {}
    per_thread_counts: dict[str, dict] = {}
    union_default: set[str] = set()
    union_with_optional: set[str] = set()

    for fn_name in sorted(k for k in raw_funcs if k != "common_thread_rules"):
        fn_enabled, specific_items = raw_funcs[fn_name]
        thread_key = fn_name.removesuffix("_thread_rules")

        # Mirror get_seccomp_rules(): common + specific + fallback openat/prctl if absent.
        effective: dict[str, bool] = dict(common_rules)
        for name, is_restricted in specific_items:
            if name in effective:
                effective[name] = effective[name] and is_restricted
            else:
                effective[name] = is_restricted
        if "openat" not in effective:
            effective["openat"] = True
        if "prctl" not in effective:
            effective["prctl"] = True

        distinct = sorted(effective.keys())
        arg_restricted = sorted(k for k, restricted in effective.items() if restricted)
        unrestricted = sorted(k for k, restricted in effective.items() if not restricted)

        union_with_optional.update(distinct)
        if fn_enabled:
            union_default.update(distinct)

        per_thread_counts[thread_key] = {
            "distinct_syscalls": len(distinct),
            "specific_rules_count": len(specific_items),
            "argument_restricted": len(arg_restricted),
            "unrestricted": len(unrestricted),
            "enabled_by_default": fn_enabled,
        }
        threads_out[thread_key] = {
            "source_function": fn_name,
            "enabled_by_default": fn_enabled,
            "syscalls": distinct,
            "argument_restricted_syscalls": arg_restricted,
            "unrestricted_syscalls": unrestricted,
        }

    return {
        "runtime_label": "Kata Containers 4.4.0 + Cloud Hypervisor v54.1 VMM",
        "status": "measured_static",
        "threat_step": "compromised_sandbox_component_to_host_kernel",
        "bounded_component": "Cloud Hypervisor VMM crate threads (vmm/src/seccomp_filters.rs)",
        "version": pin["version"],
        "tag": pin["tag"],
        "commit_sha": pin["commit_sha"],
        "source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["seccomp_path"]),
        "raw_url": raw_url,
        "source_sha256": clh_sha,
        "kata_config_check": {
            "source_url": github_blob_url(
                kata_pin["repo"], kata_pin["commit_sha"], kata_pin["clh_config_path"]
            ),
            "raw_url": kata_clh_raw_url,
            "commit_sha": kata_pin["commit_sha"],
            "source_sha256": kata_clh_sha,
            "disable_seccomp_default": kata_disable_seccomp_default,
        },
        "counts": {
            "common_thread_rules": len(common_rules),
            "union_distinct_default_x86_64": len(union_default),
            "union_distinct_with_dbus_api": len(union_with_optional),
            "per_thread": per_thread_counts,
        },
        "common_syscalls": sorted(common_rules.keys()),
        "threads": threads_out,
        "union_syscalls": sorted(union_default),
        "notes": [
            "THREAT STEP: The untrusted workload runs inside a KVM guest kernel and never calls the host kernel directly; this allowlist bounds what a compromised Cloud Hypervisor VMM thread can call.",
            "Each thread's effective filter mirrors get_seccomp_rules(): common_thread_rules() (8 syscalls) + thread-specific rules + fallback argument-restricted openat (O_RDONLY) and prctl (PR_GET_NAME) when not already present.",
            "Evaluated for x86_64 with default Cargo features (excluding aarch64/riscv64-only faccessat, ppoll, unlinkat and optional dhat-heap). The optional dbus_api thread filter is listed separately (enabled_by_default: false) and adds 0 syscalls to the union.",
            "Kata 4.4.0 configuration-clh-runtime-rs.toml.in sets disable_seccomp = false, so Cloud Hypervisor's built-in seccomp filters are active by default.",
            "Scope caveat: this counts vmm/src/seccomp_filters.rs only. Cloud Hypervisor also defines per-device worker thread filters in virtio-devices/src/seccomp_filters.rs, and Kata+CLH runs a separate host virtiofsd process outside Cloud Hypervisor.",
        ],
    }


def build_gvisor_entry() -> dict:
    pin = PINS["gvisor"]
    return {
        "runtime_label": "gVisor runsc release-20261123.2 Sentry (systrap & kvm)",
        "status": "pending runtime measurement",
        "threat_step": "compromised_sandbox_component_to_host_kernel",
        "bounded_component": "gVisor Sentry (Go user-space kernel)",
        "version": pin["version"],
        "tag": pin["tag"],
        "commit_sha": pin["commit_sha"],
        "source_url": f"https://github.com/{pin['repo']}/tree/{pin['commit_sha']}",
        "counts": None,
        "syscalls": None,
        "notes": [
            "THREAT STEP: Under gVisor, the untrusted workload's syscalls are intercepted and handled by the user-space Sentry; Sentry's seccomp filter bounds what a compromised Sentry process could call on the host kernel.",
            "Intentionally NOT counted from Go source and NOT estimated, because Sentry constructs its BPF filter programmatically per platform (systrap vs kvm) and runtime flags.",
            "Workstream B will measure the exact static filter size on the lab VM (sandbox-lab-2) from the runsc debug log line 'Installing seccomp filters for N syscalls'.",
        ],
    }


def parse_kata_qemu_seccomp_status(cache_dir: pathlib.Path) -> dict:
    pin = PINS["kata"]

    qemu_cfg_raw = github_raw_url(pin["repo"], pin["commit_sha"], pin["qemu_config_path"])
    makefile_raw = github_raw_url(pin["repo"], pin["commit_sha"], pin["makefile_path"])
    cmdline_raw = github_raw_url(pin["repo"], pin["commit_sha"], pin["qemu_cmdline_path"])
    doc_raw = github_raw_url(pin["repo"], pin["commit_sha"], pin["seccomp_doc_path"])

    qemu_cfg_file, qemu_cfg_sha = download_pinned(cache_dir, "kata_qemu_config.toml.in", qemu_cfg_raw)
    makefile_file, makefile_sha = download_pinned(cache_dir, "kata_runtime_rs_Makefile", makefile_raw)
    cmdline_file, cmdline_sha = download_pinned(cache_dir, "kata_qemu_cmdline.rs", cmdline_raw)
    doc_file, doc_sha = download_pinned(cache_dir, "kata_seccomp_doc.md", doc_raw)

    qemu_cfg_text = qemu_cfg_file.read_text(encoding="utf-8")
    makefile_text = makefile_file.read_text(encoding="utf-8")
    cmdline_text = cmdline_file.read_text(encoding="utf-8")
    doc_text = doc_file.read_text(encoding="utf-8")

    cfg_m = re.search(r'^\s*seccomp_sandbox\s*=\s*"([^"]*)"', qemu_cfg_text, re.M)
    if not cfg_m:
        raise ValueError("Could not locate seccomp_sandbox in configuration-qemu-runtime-rs.toml.in")
    cfg_template_val = cfg_m.group(1)

    mk_m = re.search(r"^\s*DEFSECCOMPSANDBOXPARAM\s*:=\s*(.*)$", makefile_text, re.M)
    if not mk_m:
        raise ValueError("Could not locate DEFSECCOMPSANDBOXPARAM in src/runtime-rs/Makefile")
    mk_default_val = mk_m.group(1).strip().strip('"')

    nv_m = re.search(r"^\s*DEFSECCOMPSANDBOXPARAM_NV\s*:=\s*(.*)$", makefile_text, re.M)
    nv_default_val = nv_m.group(1).strip().strip('"') if nv_m else None

    passes_sandbox_flag = (
        ".filter(|s| !s.is_empty())" in cmdline_text
        and '"-sandbox".to_owned()' in cmdline_text
    )
    if not passes_sandbox_flag:
        raise ValueError("Unexpected QEMU seccomp_sandbox handling in cmdline_generator.rs")

    doc_confirms_disabled = (
        "With the exception of `qemu`, seccomp is enabled by default" in doc_text
    )

    enabled_by_default = bool(mk_default_val)

    return {
        "runtime_label": "Kata Containers 4.4.0 + QEMU 11.1.3",
        "status": "seccomp_disabled_by_default" if not enabled_by_default else "seccomp_enabled_by_default",
        "threat_step": "compromised_sandbox_component_to_host_kernel",
        "bounded_component": "QEMU VMM host process (and separate virtiofsd)",
        "version": "Kata 4.4.0 / QEMU 11.1.3",
        "tag": pin["tag"],
        "commit_sha": pin["commit_sha"],
        "tag_commit_sha": pin["tag_commit_sha"],
        "qemu_sandbox_enabled_by_default": enabled_by_default,
        "default_seccomp_sandbox_param": mk_default_val,
        "nvidia_profile_seccomp_sandbox_param": nv_default_val,
        "source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["qemu_config_path"]),
        "sources": [
            {
                "role": "runtime-rs QEMU config template",
                "source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["qemu_config_path"]),
                "raw_url": qemu_cfg_raw,
                "sha256": qemu_cfg_sha,
                "observed_value": f'seccomp_sandbox = "{cfg_template_val}"',
            },
            {
                "role": "runtime-rs Makefile default template substitution",
                "source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["makefile_path"]),
                "raw_url": makefile_raw,
                "sha256": makefile_sha,
                "observed_value": f'DEFSECCOMPSANDBOXPARAM := "{mk_default_val}"',
            },
            {
                "role": "QEMU command-line builder (-sandbox flag guard)",
                "source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["qemu_cmdline_path"]),
                "raw_url": cmdline_raw,
                "sha256": cmdline_sha,
                "observed_value": "Appends -sandbox <param> only when seccomp_sandbox is non-empty",
            },
            {
                "role": "Kata runtime-rs seccomp documentation",
                "source_url": github_blob_url(pin["repo"], pin["commit_sha"], pin["seccomp_doc_path"]),
                "raw_url": doc_raw,
                "sha256": doc_sha,
                "observed_value": (
                    "States QEMU is the exception where seccomp is disabled by default (enabled only for NVIDIA handlers)"
                    if doc_confirms_disabled
                    else "See linked document"
                ),
            },
        ],
        "counts": None,
        "syscalls": None,
        "notes": [
            "THREAT STEP: The untrusted workload runs inside a KVM guest kernel and never invokes the host kernel directly; QEMU's -sandbox seccomp filter (if enabled) would bound a compromised QEMU VMM process.",
            "Kata 4.4.0's default runtime-rs QEMU configuration (configuration-qemu-runtime-rs.toml, used unmodified in environments/setup-host.sh) leaves seccomp_sandbox = \"\", so Kata does NOT pass -sandbox to QEMU by default. Only NVIDIA-specific Kata configs enable it.",
            "No syscall allowlist count is reported because QEMU's -sandbox seccomp is disabled by default in our tested configuration (and when enabled, QEMU's -sandbox is category-based denylisting rather than a minimal static allowlist).",
            "commit_sha (3fa2b14eec026be731b345ca955eed4cdc74db26) matches the runtime-rs shim build recorded in results/raw/security-n2s8/host.json; tag 4.4.0 (f9cbda4d235b345340bf461e4aaba8c89e841d8d) differs only in GitHub Actions release workflow YAML files.",
        ],
    }


def collect_all(cache_dir: pathlib.Path) -> dict:
    return {
        "schema_version": 1,
        "arch": "x86_64",
        "pinned_host_versions_ref": "results/raw/security-n2s8/host.json",
        "host_kernel_assumed": HOST_KERNEL_STRING,
        "threat_model_note": (
            "Static seccomp allowlist sizes are NOT on the same threat step across all runtimes. "
            "For runc (Docker default profile), the untrusted workload calls the host kernel directly, "
            "so the allowlist bounds the workload itself. For gVisor Sentry, Firecracker VMM, "
            "Cloud Hypervisor VMM, and Kata+QEMU, the workload never calls the host kernel directly; "
            "any seccomp filter bounds what a compromised sandbox component could call after a "
            "first-stage Sentry or guest-to-hypervisor escape."
        ),
        "runtimes": {
            "runc": parse_docker_seccomp(cache_dir),
            "firecracker": parse_firecracker_seccomp(cache_dir),
            "kata-clh": parse_cloud_hypervisor_seccomp(cache_dir),
            "gvisor": build_gvisor_entry(),
            "kata-qemu": parse_kata_qemu_seccomp_status(cache_dir),
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--out",
        type=pathlib.Path,
        default=DEFAULT_OUT,
        help=f"Output JSON path (default: {DEFAULT_OUT})",
    )
    ap.add_argument(
        "--cache-dir",
        type=pathlib.Path,
        default=None,
        help="Optional cache directory OUTSIDE the repo; if omitted, uses a fresh temporary directory.",
    )
    args = ap.parse_args()

    if args.cache_dir is not None:
        cache_dir = ensure_outside_repo(args.cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        result = collect_all(cache_dir)
    else:
        with tempfile.TemporaryDirectory(prefix="seccomp-allowlist-cache-") as tmp:
            cache_dir = ensure_outside_repo(pathlib.Path(tmp))
            result = collect_all(cache_dir)

    out_path = args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(result, indent=2) + "\n"
    out_path.write_text(rendered, encoding="utf-8")

    # Concise stdout summary
    rts = result["runtimes"]
    print(f"Wrote {out_path}")
    print(
        f"  runc (workload -> host): unconditional={rts['runc']['counts']['unconditional_x86_64']}, "
        f"+default_caps={rts['runc']['counts']['additional_with_default_caps']} "
        f"(total={rts['runc']['counts']['total_with_default_caps']}), "
        f"+non_default_caps={rts['runc']['counts']['additional_with_non_default_caps']}"
    )
    fc = rts["firecracker"]["counts"]
    print(
        f"  firecracker (compromised VMM -> host): union={fc['union_distinct']} "
        f"(always_arg_restricted={fc['union_argument_restricted_all_threads']}, "
        f"any_arg_restricted={fc['union_argument_restricted_any_thread']}); "
        f"vmm={fc['per_thread']['vmm']['distinct_syscalls']}, "
        f"api={fc['per_thread']['api']['distinct_syscalls']}, "
        f"vcpu={fc['per_thread']['vcpu']['distinct_syscalls']}"
    )
    clh = rts["kata-clh"]["counts"]
    print(
        f"  kata-clh (compromised VMM -> host): union={clh['union_distinct_default_x86_64']} "
        f"(vmm={clh['per_thread']['vmm']['distinct_syscalls']}, "
        f"vcpu={clh['per_thread']['vcpu']['distinct_syscalls']}, "
        f"common={clh['common_thread_rules']})"
    )
    print(f"  gvisor (compromised Sentry -> host): {rts['gvisor']['status']}")
    print(
        f"  kata-qemu (compromised VMM -> host): {rts['kata-qemu']['status']} "
        f"(qemu_sandbox_enabled_by_default={rts['kata-qemu']['qemu_sandbox_enabled_by_default']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
