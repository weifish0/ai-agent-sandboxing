"""Metadata-heavy file workload (what pip/git/npm do): create, stat, read, delete."""
import json, os, shutil, sys, time

n = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
root = sys.argv[2] if len(sys.argv) > 2 else "/work/fileops"
os.makedirs(root, exist_ok=True)
res = {}
t = time.perf_counter()
for i in range(n):
    d = os.path.join(root, f"d{i % 50}")
    if i < 50:
        os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"f{i}.txt"), "w") as f:
        f.write("x" * 512)
res["create_per_file_us"] = (time.perf_counter() - t) / n * 1e6
t = time.perf_counter()
for i in range(n):
    os.stat(os.path.join(root, f"d{i % 50}", f"f{i}.txt"))
res["stat_per_file_us"] = (time.perf_counter() - t) / n * 1e6
t = time.perf_counter()
for i in range(n):
    with open(os.path.join(root, f"d{i % 50}", f"f{i}.txt")) as f:
        f.read()
res["read_per_file_us"] = (time.perf_counter() - t) / n * 1e6
t = time.perf_counter()
shutil.rmtree(root)
res["delete_per_file_us"] = (time.perf_counter() - t) / n * 1e6
print(json.dumps(res))
