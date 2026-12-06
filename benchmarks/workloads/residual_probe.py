"""Attribute the Kata residual gap: rootfs file loading (H-a) vs cross-vCPU wakeups (H-b).

Fed over stdin by the harness, so it never relies on its own path:
    docker exec -i <cid> python3 - --mode setup|tier1|tier2|tier2x [--rep N] [--dry-run]
  setup  copy python3.12, its stdlib, sh/dash/wc/sort/true/echo and every shared library they load into
         /tmp/mini (a guest tmpfs in the *-tmpfs variants). Idempotent via <root>/.ready. With --root other
         than /tmp/mini (tier2x uses /tmp/mini2) it also copies the python3 link, all of /etc, makes /tmp and
         /dev/shm (1777) and the char devices null/zero/random/urandom, so tier2x can chroot into it.
  tier1  mechanism probes, A = chroot "/" (rootfs) vs B = chroot /tmp/mini, alternated with the order flipped
         every iteration, plus in-process open/close and a pinned pipe ping-pong (same vs cross CPU).
  tier2  the 20 agent tasks, A = rootfs python3, B = python3.12 + ld.so + libs + sh tools from /tmp/mini
         (no chroot, so Python keeps its fast spawn path). The kernel still loads the ELF interpreter of
         exec'd tools (sh, wc, sort) from the rootfs, so B gives a lower bound on the rootfs share.
  tier2x the 20 agent tasks under 4 conditions, all launched through a preexec_fn: A = chroot "/" + rootfs
         python3; B1 = tier2's B (no chroot); B2 = chroot <root>, so shell=True, the ELF interpreter of
         exec'd tools and /etc lookups also come from the mini root (A and B2 differ only in the root);
         B2p = B2 pinned to one CPU (the lowest in the affinity mask). There is no /proc in the mini root.
Every mode prints exactly one JSON line (tier2: {"prefix_B", "outside_maps_B", "records": [...]};
tier2x: {"pin_cpu", "checks", "records": [...]}).
--dry-run checks the output shape anywhere (Windows, no root): no chroot/affinity/copy, tiny counts.
"""
import argparse, glob, json, os, re, shutil, stat, statistics as st, subprocess, sys, time

ROOT_1 = "/tmp/mini"                  # setup/tier1/tier2 (Log 14); tier2x builds its own via --root
MINI = ROOT_1                          # set from --root in main() before any mode runs
READY = f"{MINI}/.ready"
MANIFEST = f"{MINI}/.manifest.json"
TASKS = "/opt/bench/tasks/tasks.jsonl"
PY = "/usr/local/bin/python3.12"      # same path in both roots
PY_A = "/usr/local/bin/python3"       # what run_task.py's sys.executable resolves to
ELFS = [PY, "/usr/bin/sh", "/usr/bin/dash", "/usr/bin/wc", "/usr/bin/sort", "/usr/bin/true", "/usr/bin/echo"]
STDLIB = "/usr/local/lib/python3.12"
LOCALE = "/usr/lib/locale/C.utf8"
DEVS = {"null": (1, 3), "zero": (1, 5), "random": (1, 8), "urandom": (1, 9)}
ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C"}
IMPORTS = "import json,re,sqlite3,hashlib,tarfile,gzip,asyncio,threading,multiprocessing,csv,pickle,unittest"
# The 4 command shapes of the subprocess_pipeline task, with fixed payloads and their expected stdout.
SH = [("echo 'alpha beta gamma delta' | wc -w", "4"),
      ("echo 'alpha beta' | wc -c", "11"),
      ("{ echo 'pear'; echo 'apple'; echo 'fig'; echo 'kiwi'; echo 'lime'; } | sort", "apple\nfig\nkiwi\nlime\npear"),
      ("{ echo 'aa'; echo 'bb'; echo 'aa'; echo 'cc'; echo 'bb'; echo 'dd'; } | sort -u | wc -l", "4")]


def q(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def tree(root):
    files = links = size = 0
    for d, dirs, names in os.walk(root):
        for n in dirs + names:
            p = os.path.join(d, n)
            if os.path.islink(p):
                links += 1
            elif os.path.isfile(p):
                files += 1
                size += os.lstat(p).st_size
    return {"mini_bytes": size, "mini_files": files, "mini_links": links}


def evidence(dry):
    if dry:
        return {"fstype_root": None, "fstype_tmp": None, "nproc": None, "cpu_count": os.cpu_count(),
                "mini_bytes": None, "mini_files": None, "mini_links": None}
    ev = {"fstype_root": q(["findmnt", "-no", "FSTYPE", "-T", "/"]),
          "fstype_tmp": q(["findmnt", "-no", "FSTYPE", "-T", "/tmp"]),
          "nproc": len(os.sched_getaffinity(0)), "cpu_count": os.cpu_count()}
    return {**ev, **tree(MINI)}


# ----------------------------------------------------------------- setup ----
def dst(p):
    """Mini-root path of p with the directory part canonicalised (merged-usr: /lib -> /usr/lib)."""
    return MINI + os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))


def copy(p, st_):
    """Copy p into the mini root. Symlinks are recreated (absolute targets rewritten relative so they
    resolve inside the mini root with or without chroot) and their targets copied too."""
    d = dst(p)
    if os.path.lexists(d):
        return
    os.makedirs(os.path.dirname(d), exist_ok=True)
    if os.path.islink(p):
        t = os.readlink(p)
        if os.path.isabs(t):
            t = os.path.relpath(dst(t), os.path.dirname(d))
            st_["rewritten_links"] += 1
        os.symlink(t, d)
        copy(os.path.join(os.path.dirname(p), os.readlink(p)), st_)
    else:
        shutil.copy2(p, d)  # keeps mtime, so the copied __pycache__ stays valid


def deps(paths, st_):
    """Absolute paths of every shared library (and the loader) that ldd reports for paths."""
    out = set()
    for p in paths:
        r = subprocess.run(["ldd", p], capture_output=True, text=True)
        if r.returncode != 0:
            st_["ldd_skipped"].append(p)  # static or not ELF: nothing to add
            continue
        for line in r.stdout.splitlines():
            out.update(re.findall(r"(/\S+)\s+\(0x", line))
            st_["missing"] += re.findall(r"(\S+) => not found", line)
    return out


def chroot_extras(st_):
    """What tier2x's chroot needs on top of the tier1/tier2 mini root: the python3 link that A runs, /etc,
    sticky /tmp and /dev/shm, devices."""
    copy(PY_A, st_)  # so A and B2 exec the same argv[0] and get the same sys.executable
    etc_skipped = []
    try:  # runs after the ELF copies: their /etc/ld.so.cache copy is overwritten by the same file
        shutil.copytree("/etc", f"{MINI}/etc", symlinks=True, dirs_exist_ok=True)
    except shutil.Error as e:  # copytree copies all it can, then reports every failure at once
        etc_skipped = sorted({err[0] for err in e.args[0]})
    for d in ("tmp", "dev/shm"):
        os.makedirs(f"{MINI}/{d}", exist_ok=True)
        os.chmod(f"{MINI}/{d}", 0o1777)  # makedirs' mode is masked by the umask
    mknod = {}
    for name, (ma, mi) in DEVS.items():
        p = f"{MINI}/dev/{name}"
        try:
            os.mknod(p, stat.S_IFCHR | 0o666, os.makedev(ma, mi))
            os.chmod(p, 0o666)
            mknod[name] = "ok"
        except OSError as e:  # recorded; never replaced by a regular file
            mknod[name] = str(e)
    return {"mknod": mknod, "etc_skipped": etc_skipped}


def setup(dry):
    t = time.perf_counter()
    st_ = {"reused": os.path.exists(READY), "rewritten_links": 0, "ldd_skipped": [], "missing": []}
    if dry:
        st_["reused"] = None
    elif not st_["reused"]:
        shutil.rmtree(MINI, ignore_errors=True)
        os.makedirs(MINI)
        for top in ("bin", "lib", "lib64", "sbin", "lib32", "libx32"):  # mirror merged-usr top-level links
            if os.path.islink("/" + top):
                os.makedirs(MINI + os.path.realpath("/" + top), exist_ok=True)
                os.symlink(os.readlink("/" + top), f"{MINI}/{top}")
        for d in ("tmp", "dev", "usr/local/lib"):
            os.makedirs(f"{MINI}/{d}", exist_ok=True)
        site = f"{STDLIB}/site-packages"
        shutil.copytree(STDLIB, dst(STDLIB), symlinks=True,
                        ignore=lambda d, names: names if d == site else [])
        if os.path.isdir(LOCALE):  # LANG=C.UTF-8 in the image; tier2 B points LOCPATH here
            shutil.copytree(LOCALE, dst(LOCALE), symlinks=True)
        libpy = glob.glob("/usr/local/lib/libpython3.12.so*")
        elfs = ELFS + libpy + glob.glob(f"{STDLIB}/lib-dynload/*.so")
        libs = deps([p for p in elfs if os.path.exists(p)], st_)
        for p in ELFS + libpy + ["/etc/ld.so.cache"] + sorted(libs):
            if os.path.lexists(p):
                copy(p, st_)
            else:
                st_["missing"].append(p)
        loader = next((p for p in sorted(libs) if os.path.basename(p).startswith("ld-linux")), None)
        lib_dirs = sorted({os.path.dirname(dst(os.path.realpath(p))) for p in libs if p != loader}
                          | {f"{MINI}/usr/local/lib"}, key=lambda d: (d != f"{MINI}/usr/local/lib", d))
        man = {"loader": loader, "loader_mini": dst(os.path.realpath(loader)) if loader else None,
               "lib_dirs": lib_dirs, "n_libs": len(libs), **(chroot_extras(st_) if MINI != ROOT_1 else {})}
        open(MANIFEST, "w").write(json.dumps(man))
        open(READY, "w").write("ok\n")
    man = json.load(open(MANIFEST)) if not dry and os.path.exists(MANIFEST) else \
        {"loader": None, "loader_mini": None, "lib_dirs": [], "n_libs": None}
    man = {"mknod": None, "etc_skipped": None, **man}  # None in dry-run and for a manifest from before tier2x
    return {"mode": "setup", "dry_run": dry, "root": MINI, **st_, **man, "setup_s": round(time.perf_counter() - t, 3),
            **evidence(dry)}


# ----------------------------------------------------------------- tier1 ----
def enter(root):
    def f():
        os.chroot(root)
        os.chdir("/")
    return f


def ab(cmd, n, dry, expect=None):
    """Run cmd n times in each root, alternating and flipping the order every iteration."""
    t = {"A": [], "B": []}
    fail, err = 0, ""
    for i in range(n):
        for c in ("AB" if i % 2 == 0 else "BA"):
            pre = None if dry else enter("/" if c == "A" else MINI)
            t0 = time.perf_counter()
            try:
                p = subprocess.run(cmd, preexec_fn=pre, env=None if dry else ENV, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
            except (OSError, subprocess.SubprocessError) as e:  # e.g. chroot refused, hang
                fail += 1
                err = err or f"{c} {e!r}"
                continue
            dt = (time.perf_counter() - t0) * 1e3
            if p.returncode == 0 and (expect is None or p.stdout.strip() == expect):
                t[c].append(dt)
            else:
                fail += 1
                err = err or f"{c} rc={p.returncode} out={p.stdout[-80:]!r} err={p.stderr[-200:]!r}"
    return t, fail, err


def open_close(dry, blocks=20, per=100):
    paths = {"A": f"{STDLIB}/os.py", "B": f"{MINI}{STDLIB}/os.py"}
    if dry:
        paths = {"A": os.__file__, "B": os.__file__}
    t = {"A": [], "B": []}
    for b in range(blocks):
        for c in ("AB" if b % 2 == 0 else "BA"):
            p = paths[c]
            t0 = time.perf_counter()
            for _ in range(per):
                os.close(os.open(p, os.O_RDONLY))
            t[c].append((time.perf_counter() - t0) / per * 1e6)
    return t


def readn(fd, n):
    b = b""
    while len(b) < n:
        c = os.read(fd, n - len(b))
        if not c:
            raise EOFError("peer closed")
        b += c
    return b


def pingpong(cpu_parent, cpu_child, n, warm=1000):
    """Per-round-trip µs of a 1-byte pipe ping-pong with both ends pinned; affinity as each side saw it."""
    r1, w1 = os.pipe()  # parent -> child
    r2, w2 = os.pipe()  # child -> parent
    pid = os.fork()
    if pid == 0:
        try:
            err = ""
            try:
                os.sched_setaffinity(0, {cpu_child})
            except OSError as e:
                err = str(e)
            msg = json.dumps({"aff": sorted(os.sched_getaffinity(0)), "err": err}).encode()
            os.write(w2, len(msg).to_bytes(4, "little") + msg)  # ready: child is pinned
            readn(r1, 1)                                        # go: parent is pinned
            for _ in range(warm + n):
                readn(r1, 1)
                os.write(w2, b"x")
        finally:
            os._exit(0)
    orig = os.sched_getaffinity(0)
    perr = ""
    try:
        os.sched_setaffinity(0, {cpu_parent})
    except OSError as e:
        perr = str(e)
    try:
        child = json.loads(readn(r2, int.from_bytes(readn(r2, 4), "little")))
        paff = sorted(os.sched_getaffinity(0))
        os.write(w1, b"g")
        for _ in range(warm):
            os.write(w1, b"x")
            readn(r2, 1)
        t0 = time.perf_counter()
        for _ in range(n):
            os.write(w1, b"x")
            readn(r2, 1)
        us = (time.perf_counter() - t0) / n * 1e6
    finally:
        os.waitpid(pid, 0)
        os.sched_setaffinity(0, orig)  # later probes must not inherit the pin
        for fd in (r1, w1, r2, w2):
            os.close(fd)
    return {"us": round(us, 3), "aff_parent": paff, "aff_child": child["aff"],
            "err": "; ".join(e for e in (perr, child["err"]) if e)}


def hb(dry, n=20000):
    rec = {"pingpong_same_cpu_us": None, "pingpong_cross_cpu_us": None, "pingpong_n": n,
           "pingpong_same_aff": None, "pingpong_cross_aff": None, "pingpong_error": None}
    if dry:
        rec["pingpong_error"] = "dry-run"
        return rec
    cpus = sorted(os.sched_getaffinity(0))
    errs = []
    for name, pair in (("same", (cpus[0], cpus[0])), ("cross", (cpus[0], cpus[1]) if len(cpus) > 1 else None)):
        if pair is None:
            errs.append(f"cross: only {len(cpus)} CPU available")
            continue
        try:
            r = pingpong(*pair, n)
            rec[f"pingpong_{name}_cpu_us"] = r["us"]
            rec[f"pingpong_{name}_aff"] = {"want": list(pair), "parent": r["aff_parent"], "child": r["aff_child"]}
            if r["err"]:
                errs.append(f"{name}: {r['err']}")
        except Exception as e:  # noqa: BLE001 - record, never crash the probe
            errs.append(f"{name}: {e!r}")
    rec["pingpong_error"] = "; ".join(errs) or None
    return rec


def tier1(dry, rep):
    n = (lambda x: 2) if dry else (lambda x: x)
    py = sys.executable if dry else PY
    probes = [("py_bare_ms", [py, "-I", "-S", "-c", "pass"], 30, None),
              ("py_start_ms", [py, "-c", "pass"], 30, None),
              ("py_import_ms", [py, "-c", IMPORTS], 20, None)]
    probes += [(f"sh_mode{i}_ms", ["/bin/sh", "-c", c], 25, e) for i, (c, e) in enumerate(SH)]
    probes += [("exec_true_ms", ["/bin/true"], 200, None)]
    rec = {"mode": "tier1", "dry_run": dry, "rep": rep}
    fails, errs = 0, {}
    for name, cmd, iters, expect in probes:
        if dry and cmd[0] in ("/bin/sh", "/bin/true") and not os.path.exists(cmd[0]):
            t, f, e = {"A": [], "B": []}, 0, ""
        else:
            t, f, e = ab(cmd, n(iters), dry, expect)
        for c in "AB":
            rec[f"{name}_{c}"] = round(st.median(t[c]), 3) if t[c] else None
            rec[f"{name}_{c}_n"] = len(t[c])
        fails += f
        if e:
            errs[name] = e
    oc = open_close(dry, blocks=2 if dry else 20, per=10 if dry else 100)
    for c in "AB":
        rec[f"open_close_us_{c}"] = round(st.median(oc[c]), 3)
        rec[f"open_close_us_{c}_n"] = len(oc[c])
    rec.update(hb(dry, n=200 if dry else 20000))
    rec.update({"failures": fails, "errors": errs, **evidence(dry)})
    return rec


# ----------------------------------------------------------------- tier2 ----
def mini_b(dry):
    """tier2 B (= tier2x B1): mini python3.12 through the mini loader, libs, stdlib and locale; no chroot."""
    man = json.load(open(MANIFEST)) if not dry else {"loader_mini": None, "lib_dirs": []}
    libs = ":".join(man["lib_dirs"])
    cmd_b = [man["loader_mini"], "--library-path", libs, MINI + PY]
    env_b = dict(os.environ, PYTHONHOME=f"{MINI}/usr/local", PATH=f"{MINI}/usr/bin:{MINI}/bin", LD_LIBRARY_PATH=libs)
    if os.path.isdir(MINI + LOCALE):
        env_b["LOCPATH"] = os.path.dirname(MINI + LOCALE)
    return cmd_b, env_b


def tier2(dry, rep, tasks_path):
    tasks = [json.loads(l) for l in open(tasks_path) if l.strip()]
    cmd_b, env_b = mini_b(dry)
    out = {"mode": "tier2", "dry_run": dry, "rep": rep, "prefix_B": None, "outside_maps_B": None}
    if not dry:  # prove B really runs the mini interpreter, stdlib and libraries
        chk = ("import json,sys,sqlite3;print(sys.prefix);"  # + mapped files that are NOT under the mini root
               "print(json.dumps(sorted({l.split()[-1] for l in open('/proc/self/maps') "
               f"if '/' in l and not l.split()[-1].startswith('{MINI}/')}})))")
        p = subprocess.run(cmd_b + ["-c", chk], env=env_b, capture_output=True, text=True)
        lines = p.stdout.strip().splitlines()
        out["prefix_B"] = lines[0] if lines else f"rc={p.returncode} {p.stderr[-200:]}"
        out["outside_maps_B"] = json.loads(lines[1]) if len(lines) > 1 else None
    recs = []
    for i, rec in enumerate(tasks):
        path = f"/tmp/{rec['id']}.py"
        if not dry:
            open(path, "w").write(rec["code"])
        order = "AB" if (i + rep) % 2 == 0 else "BA"
        for c in order:
            r = {"task": rec["id"], "cond": c, "first": c == order[0],
                 "wall_s": None, "ok": False, "rc": None, "tail": ""}
            if dry:  # never execute task code outside the sandbox
                recs.append(r)
                continue
            cmd, env = ([PY_A, path], None) if c == "A" else (cmd_b + [path], env_b)
            try:
                t0 = time.perf_counter()
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env=env, stdin=subprocess.DEVNULL)
                r["wall_s"] = round(time.perf_counter() - t0, 4)
                last = (p.stdout.strip().splitlines() or [""])[-1]
                ok = last == "PASS" and p.returncode == 0
                r.update(ok=ok, rc=p.returncode, tail=(p.stdout + p.stderr)[-300:] if not ok else "")
            except subprocess.TimeoutExpired:
                r["tail"] = "timeout 300 s"
            recs.append(r)
    out["records"] = recs
    return out


# ---------------------------------------------------------------- tier2x ----
CONDS = ["A", "B1", "B2", "B2p"]
CHECK = ("import json,os,stat,sys;print(json.dumps({'prefix':sys.prefix,'cpu_count':os.cpu_count(),"
         "'affinity':sorted(os.sched_getaffinity(0)),'proc':os.path.exists('/proc'),"
         "'etc_passwd':os.path.exists('/etc/passwd'),'bin_sh':os.path.exists('/bin/sh'),"
         "'dev_null_chr':stat.S_ISCHR(os.stat('/dev/null').st_mode) if os.path.exists('/dev/null') else None}))")


def pre(root=None, cpu=None):
    """preexec_fn of every tier2x condition, so all four take the same fork+exec launch path."""
    def f():
        if root:
            os.chroot(root)
        os.chdir("/tmp")
        if cpu is not None:
            os.sched_setaffinity(0, {cpu})
    return f


def tier2x(dry, rep, tasks_path):
    tasks = [json.loads(l) for l in open(tasks_path) if l.strip()]
    cmd_b, env_b = mini_b(dry)
    env_2 = {k: v for k, v in os.environ.items() if k not in ("LD_LIBRARY_PATH", "PYTHONHOME", "LOCPATH")}
    cpu = None if dry else min(os.sched_getaffinity(0))
    C = {"A": (pre("/"), [PY_A], None), "B1": (pre(), cmd_b, env_b),  # cond -> (preexec_fn, argv prefix, env)
         "B2": (pre(MINI), [PY_A], env_2), "B2p": (pre(MINI, cpu), [PY_A], env_2)}

    def run(c, args, timeout, bare=False):  # bare: args is the whole argv (no interpreter prefix)
        fn, argv, env = C[c]
        return subprocess.run(args if bare else argv + args, preexec_fn=fn, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=timeout)
    checks = None
    if not dry:  # what each root really provides (no /proc in the mini root, so cpu_count may differ)
        checks = {}
        for c, args, bare in (("A", ["-c", CHECK], False), ("B2", ["-c", CHECK], False),
                              ("B2p", ["-c", CHECK], False), ("B2_sh", ["/bin/sh", "-c", "echo a b | wc -w"], True)):
            try:
                p = run(c.split("_")[0], args, 60, bare)
            except (OSError, subprocess.SubprocessError) as e:
                checks[c] = repr(e)
                continue
            if bare:
                checks[c] = {"stdout": p.stdout.strip(), "rc": p.returncode, "stderr": p.stderr[-200:]}
                continue
            try:
                checks[c] = json.loads(p.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                checks[c] = f"rc={p.returncode} err={p.stderr[-200:]!r}"
    recs = []
    for i, rec in enumerate(tasks):
        path = f"/tmp/{rec['id']}.py"  # the same path inside the mini root
        if not dry:
            for p_ in (path, MINI + path):
                open(p_, "w").write(rec["code"])
        k = (i + rep) % len(CONDS)
        order = CONDS[k:] + CONDS[:k]
        for c in order:
            r = {"task": rec["id"], "cond": c, "first": c == order[0],
                 "wall_s": None, "ok": False, "rc": None, "tail": ""}
            if dry:  # never execute task code outside the sandbox
                recs.append(r)
                continue
            try:
                t0 = time.perf_counter()
                p = run(c, [path], 300)
                r["wall_s"] = round(time.perf_counter() - t0, 4)
                last = (p.stdout.strip().splitlines() or [""])[-1]
                ok = last == "PASS" and p.returncode == 0
                r.update(ok=ok, rc=p.returncode, tail=(p.stdout + p.stderr)[-300:] if not ok else "")
            except subprocess.TimeoutExpired:
                r["tail"] = "timeout 300 s"
            except (OSError, subprocess.SubprocessError) as e:  # e.g. chroot refused in the preexec_fn
                r["tail"] = repr(e)[-300:]
            recs.append(r)
    return {"mode": "tier2x", "dry_run": dry, "rep": rep, "pin_cpu": cpu, "checks": checks, "records": recs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["setup", "tier1", "tier2", "tier2x"], required=True)
    ap.add_argument("--rep", type=int, default=0)
    ap.add_argument("--tasks", default=TASKS)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--root", default=ROOT_1, help=f"mini root (default {ROOT_1}); any other root also gets "
                    "the chroot extras (/etc, /tmp, /dev/shm, devices) that tier2x needs")
    a = ap.parse_args()
    global MINI, READY, MANIFEST
    root = os.path.normpath(a.root)  # /tmp/mini/ and /tmp/./mini are /tmp/mini
    MINI, READY, MANIFEST = root, f"{root}/.ready", f"{root}/.manifest.json"
    if a.mode == "tier2x" and MINI == ROOT_1:
        sys.exit(f"tier2x needs its own mini root (e.g. --root /tmp/mini2), not {ROOT_1}")
    if a.mode != "setup" and not a.dry_run and not os.path.exists(READY):
        sys.exit(f"{READY} missing: run --mode setup first")
    if a.mode == "setup":
        res = setup(a.dry_run)
    elif a.mode == "tier1":
        res = tier1(a.dry_run, a.rep)
    else:
        tasks = a.tasks
        if a.dry_run and not os.path.exists(tasks):
            tasks = "agent/tasks/tasks.jsonl"  # repo checkout
        res = (tier2 if a.mode == "tier2" else tier2x)(a.dry_run, a.rep, tasks)
    print(json.dumps(res))


if __name__ == "__main__":
    main()
