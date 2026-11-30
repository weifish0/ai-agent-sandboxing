"""Execute one Gemini-generated agent task by id; print JSON with wall time + PASS/FAIL."""
import json, subprocess, sys, time

tid = sys.argv[1]
for line in open("/opt/bench/tasks/tasks.jsonl"):
    rec = json.loads(line)
    if rec["id"] == tid:
        break
else:
    sys.exit(f"unknown task {tid}")
path = f"/tmp/{tid}.py"
open(path, "w").write(rec["code"])
t = time.perf_counter()
p = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=300)
wall = time.perf_counter() - t
last = (p.stdout.strip().splitlines() or [""])[-1]
print(json.dumps({"task": tid, "wall_s": round(wall, 4), "ok": last == "PASS" and p.returncode == 0,
                  "rc": p.returncode, "tail": (p.stdout + p.stderr)[-300:] if last != "PASS" else ""}))
