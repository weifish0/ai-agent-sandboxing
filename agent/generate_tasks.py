"""Have Gemini write the untrusted code our sandboxes will execute.

Each task prompt targets an OS path that AI coding agents hit in practice
(process spawning, small-file churn, sqlite, sockets, compression, threads...).
The generated program must be self-checking: it prints `PASS` on success.
Output: agent/tasks/tasks.jsonl (committed, so every runtime runs identical code).
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from gemini_client import generate, user  # noqa: E402

MODEL = "gemini-4-hydrogen"
THINKING = "high"
OUT = pathlib.Path(__file__).parent / "tasks" / "tasks.jsonl"

TASKS = {
    "csv_stats": "Generate a 200k-row CSV of random sales records in /tmp, then compute per-region revenue totals and the top-5 products with the csv module. Verify totals by recomputing.",
    "sqlite_crud": "Create a SQLite database in /tmp, insert 50k rows in a transaction, build an index, run 1k indexed lookups and an aggregate GROUP BY. Verify counts.",
    "small_files": "Create a directory tree of 3000 small text files (like a source repo checkout) in /tmp, walk it, hash every file with sha256, then delete it. Verify file counts.",
    "subprocess_pipeline": "Spawn 200 short subprocesses (`echo`, `wc`, `sort` via subprocess.run with shell pipelines) the way a coding agent runs shell commands, collecting output. Verify outputs.",
    "json_transform": "Build a nested JSON document with 100k records, serialize it to /tmp, reload it, transform/filter it, and verify round-trip equality and aggregate values.",
    "regex_logs": "Synthesize 300k web-server log lines, parse them with regular expressions, and compute status-code histograms and p95 latency. Verify histogram totals.",
    "gzip_tar": "Create 500 files of random text, pack them into a tar.gz archive in /tmp, extract it to a new directory, and verify every file's contents match.",
    "threads_queue": "Use a thread pool with a queue to compute 20k sha256 digests across 8 threads, then verify against a sequential computation.",
    "multiprocessing_primes": "Use multiprocessing.Pool with 4 workers to count primes below 2,000,000 by segment, and verify against the known value 148933.",
    "socket_echo": "Start a TCP echo server on 127.0.0.1 in a thread, open 200 client connections sequentially, send 4 KiB each, and verify echoes.",
    "http_localhost": "Run http.server on 127.0.0.1 in a background thread serving a temp directory, fetch 300 small files with urllib, and verify byte counts.",
    "matrix_pure": "Multiply two 180x180 matrices of floats in pure Python (no numpy) and verify against a transposed-multiply identity within tolerance.",
    "text_index": "Build an inverted index over 20k synthetic documents (random words), answer 2k boolean AND queries, and verify a sample of results by brute force.",
    "file_append_fsync": "Append 20k JSON lines to a log file in /tmp, calling flush and os.fsync every 100 lines, then reread and verify every line parses.",
    "git_like_objects": "Implement a tiny content-addressed object store in /tmp (like git objects: zlib-compressed blobs in 2-char fan-out dirs), store 2000 blobs, read them back and verify.",
    "pickle_cache": "Memoize an expensive recursive function to an on-disk pickle cache in /tmp across 5000 keys, reload the cache in a fresh dict and verify all values.",
    "env_and_proc": "Inspect the runtime environment: read /proc/self/status, /proc/cpuinfo, /proc/meminfo, os.cpu_count(), the current user and cwd, and print a JSON summary; PASS if all reads succeed.",
    "tempfile_mmap": "Create a 64 MiB temp file, mmap it, write a pattern every 4 KiB, flush, reopen and verify the pattern with mmap reads.",
    "asyncio_tasks": "Use asyncio to run 5000 coroutines that each await asyncio.sleep(0) a few times and exchange data via an asyncio.Queue; verify the final sum.",
    "unit_tests": "Write a small module (a stack, a LRU cache, and a string tokenizer) plus a unittest suite with at least 25 test cases, run the suite programmatically with unittest, and PASS only if all tests pass.",
}

SYSTEM = (
    "You are the code-writing component of an autonomous coding agent. "
    "Return ONLY one complete Python 3.12 program in a single ```python fenced block. "
    "Standard library only. No network access except 127.0.0.1. Deterministic (seed RNGs). "
    "It must finish in under ~20 s on one CPU core, clean up its temp files, "
    "and print exactly `PASS` as its last line if every verification succeeds (otherwise print FAIL and a reason)."
)


def extract_code(text: str) -> str:
    m = re.search(r"```python\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip() + "\n"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if OUT.exists():
        done = {json.loads(l)["id"] for l in OUT.read_text().splitlines() if l.strip()}
    def one(tid: str) -> dict:
        r = generate(MODEL, [user(TASKS[tid])], system=SYSTEM, thinking=THINKING)
        return {"id": tid, "prompt": TASKS[tid], "model": MODEL, "thinking": THINKING,
                "code": extract_code(r["text"]), "gen_latency_s": round(r["latency_s"], 2), "usage": r["usage"]}

    todo = [t for t in TASKS if t not in done]
    with OUT.open("a") as f, cf.ThreadPoolExecutor(6) as ex:
        for rec in ex.map(one, todo):
            f.write(json.dumps(rec) + "\n")
            f.flush()
            print(f"{rec['id']}: {len(rec['code'])} bytes in {rec['gen_latency_s']}s", flush=True)


if __name__ == "__main__":
    main()
