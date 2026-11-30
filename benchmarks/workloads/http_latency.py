"""Request/response latency to an HTTP server on the host (agent calling tools/APIs)."""
import json, statistics, sys, time, urllib.request

url = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 300
lat = []
for _ in range(n):
    t = time.perf_counter()
    urllib.request.urlopen(url, timeout=10).read()
    lat.append((time.perf_counter() - t) * 1e3)
lat.sort()
print(json.dumps({"http_p50_ms": statistics.median(lat), "http_p99_ms": lat[int(0.99 * len(lat)) - 1],
                  "http_mean_ms": statistics.fmean(lat)}))
