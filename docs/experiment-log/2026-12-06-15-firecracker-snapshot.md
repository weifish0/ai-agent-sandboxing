# Firecracker snapshot restore vs cold start (H1, second half)

| | |
| --- | --- |
| Date / time (UTC) | 2026-12-06 15:01:53–15:06:32 (smoke test, shared with Log 14) · 15:29:53–15:30:41 (timing run), on `sandbox-lab` |
| Run by | Workstream A owner with Claude Code (Claude Opus 5.5, auto mode); the VM steps were done by Claude subagents |
| Status | done |
| Host | `sandbox-lab` (GCE `n2-standard-8`, nested virt, kernel `7.0.0-1018-gcp`, Firecracker v1.18.0, runsc `release-20261123.2`), `results/raw/h1-snapshot-20261206T1529Z/host.json` |
| Code | `main` `04faaa5` + the as-run patch of this session (sha256 `9e903e8319b1e18913cf186012c2a1fdbc023581f0d8aeb9fe49018fe469fb47`, shared with Log 14). Its `environments/firecracker/` hunks are stored in `results/raw/h1-snapshot-20261206T1529Z/code.patch`; the rest is in `results/raw/residual-20261206T1507Z/code.patch` (see Data traceability) |
| Raw data | `results/raw/h1-snapshot-20261206T1529Z/` (`snapshot_create.jsonl`, `snapshot.jsonl`, `coldstart.jsonl`, `summary.json`, `terminal.txt`) · smoke test: `results/raw/residual-smoke-2026-12-06/log15/` |

## Goal

Literature hypothesis **H1** (`docs/research/literature-review.md` §11) has two parts:

1. Cold start to first Python output orders `runc` < gVisor < Firecracker (cold boot) < Kata·CLH.
2. A Firecracker snapshot restore (about 150 ms) matches or beats a cold container launch.

The existing data (`perf-n2s8`, `results/RESULTS.md`) already answers part 1, but part 2 was never measured. It was a
Future Work item in `todo.md`. This run measures a snapshot restore and, in the same session, the cold starts it is
compared with.

Expected outcome: restore to first output at or below the ~150 ms H1 cites, and below runc's and runsc's cold start
(about 220–240 ms in `perf-n2s8`). If snapshots fail under nested virtualization, the failure is recorded as a
negative result and part 2 stays unverified.

## Procedure

### 1. Method

- **Guest (`environments/firecracker/fc-init`):** a new `fc_cmd=snapwait` mode. After boot it prints `FC_SNAP_READY`
  and blocks reading one line from `/dev/ttyS0`. When the line arrives, it continues as the existing `python_print`
  probe: it prints `FC_CMD_BEGIN`, runs `python3 -c "print('hi')"`, prints `FC_CMD_END` and reboots, which makes
  Firecracker exit.
- **Snapshot creation (once), `fc_bench.py --suites snapshot`:**
  1. Boot with an API socket and `fc_cmd=snapwait`, using the same rootfs ext4, kernel and 2 vCPU / 2048 MiB guest as
     the cold-boot probe.
  2. At `FC_SNAP_READY`, `PATCH /vm {"state": "Paused"}`.
  3. `PUT /snapshot/create` with `snapshot_type: Full`, into `/var/tmp/fcsnap/` (vmstate + memory file).
  4. Kill this Firecracker process.
- **Each restore (20 = `--reps 5` × 4, as in coldstart):**
  1. t0: spawn `firecracker --api-sock` with stdin on a pipe.
  2. `PUT /snapshot/load` with `mem_backend: {backend_type: File}` and `resume_vm: true`. The memory file is
     mmap'd and loaded lazily. `load_ms` = t0 → the API call returns (the VM is running again).
  3. Write `go\n` to Firecracker's stdin, which is forwarded to the guest serial port.
  4. `restore_to_output_ms` = t0 → the line `hi` appears between `FC_CMD_BEGIN` and `FC_CMD_END`.
  5. `total_ms` = t0 → Firecracker exits after the guest reboots. This is the same definition as the Firecracker
     cold-start `ms` (spawn → exit).
- **Same-session baselines:** `fc_bench.py --suites coldstart` (Firecracker cold boot) and
  `run_container_bench.py --suites coldstart --runtimes runc,runsc` (`docker run --rm`), each `--reps 5`, giving
  20 runs per probe. The H1 comparison uses only numbers from this session.
- No jailer, no network. The rootfs is the same ext4 image, attached read-only.

### 2. VM preparation and smoke test

Shared with Log 14 (same VM session). Because `fc-init` changed, the Firecracker rootfs was rebuilt with
`build-rootfs.sh` before the smoke test; the previous image was kept on the VM as `/srv/fc/rootfs.ext4.pre-log15`.
Smoke evidence: `results/raw/residual-smoke-2026-12-06/log15/` (correctness only, not results). The snapshot was
created (`create_ms` 8,605) and 4 of 4 restores printed `hi` (total 141.6–143.6 ms). No harness change followed.

### 3. Timing run (`sandbox-lab`, 2026-12-06 15:29:53–15:30:41 UTC)

Started right after Log 14's timing run, in the same session.

```bash
OUT=results/raw/h1-snapshot-20261206T1529Z
sudo python3 environments/firecracker/fc_bench.py --out $OUT --reps 5 --suites snapshot      # 15:29:53–15:30:05
sudo python3 environments/firecracker/fc_bench.py --out $OUT --reps 5 --suites coldstart     # 15:30:05–15:30:23
sudo python3 benchmarks/run_container_bench.py --out $OUT --reps 5 --suites coldstart --runtimes runc,runsc  # 15:30:23–15:30:41
```

- All three commands end with `RC=0` in `terminal.txt`. Snapshot restores: 20/20 `ok`, `rc` 0, no errors. Cold starts:
  20 per probe and runtime, all `rc` 0.
- The snapshot-creating process exits with `rc` −9. That is expected: the harness kills it after the snapshot is
  written.
- `summary.json` was first written by a short analysis snippet (nearest-rank p95). After the external review it was
  regenerated by a repo script, with the same linearly interpolated p95 as every other summary (`analyze.py`
  `stats()`):

  ```bash
  python results/analysis/snapshot_summary.py results/raw/h1-snapshot-20261206T1529Z
  ```

  Medians, min and max did not change (now with three decimals); the p95 values moved by up to 0.9 ms (e.g.
  snapshot total 156.63 → 156.74 ms). Every number below comes from the regenerated `summary.json` and was
  re-checked against the JSONL files.
- Cleanup: `/var/tmp/fcsnap` deleted. VM stopped at 15:33 UTC after an empty `who` (see Log 14).

### 4. Data traceability

- The VM ran `main` `04faaa5` plus one as-run patch for logs 14 and 15 (sha256
  `9e903e8319b1e18913cf186012c2a1fdbc023581f0d8aeb9fe49018fe469fb47`), first stored whole in all three raw
  directories. It is now split by file at its `diff --git` boundaries: the `environments/firecracker/` hunks
  (`fc-init`, `fc_bench.py`) are in `results/raw/h1-snapshot-20261206T1529Z/code.patch`, the rest in
  `results/raw/residual-20261206T1507Z/code.patch`. Together they hold every hunk of the original, unchanged.
- The code committed in this PR differs from the as-run patch only in failure handling and analysis, not in what was
  measured: `fc_bench.py` now sets `ok` only after `FC_CMD_END` and a clean exit, keeps `console_tail` on timeouts
  and on errors before the API socket exists, and cleans up its temporary config on spawn failure; the new
  `results/analysis/snapshot_summary.py` writes `summary.json`. (Log 14 lists the `residual_probe.py` and
  `ablation.py` changes.) All 20 restores in this run have no error (in the as-run code the read loop could
  only end without an error at `FC_CMD_END`), a `hi` timestamp and `rc` 0, so the stricter `ok` does not change any
  recorded row.

## Results

**Snapshot creation (once):** the guest was ready 384.7 ms after spawn. Pausing took 0.85 ms and writing the Full
snapshot took 8,448 ms. The memory file is 2,147,483,648 bytes (2 GiB, the whole guest memory) and the vmstate is
24,665 bytes.

**Restore vs cold start, same session, n = 20 each, ms** (`summary.json`; p95 linearly interpolated):

| Path | median | p95 | min–max |
| --- | --- | --- | --- |
| Snapshot: spawn → `/snapshot/load` returned | 5.9 | 7.0 | 5.2–7.4 |
| Snapshot: spawn → `hi` printed | 113.1 | 119.9 | 108.1–122.8 |
| **Snapshot: spawn → exit** | **149.3** | 156.7 | 143.7–158.8 |
| Firecracker cold boot, `python_print` (spawn → exit) | 464.4 | 479.2 | 451.2–481.9 |
| Firecracker cold boot, `alpine_true` | 413.2 | 431.8 | 399.9–449.1 |
| runc `docker run --rm`, `python_print` | 242.7 | 257.5 | 231.9–259.2 |
| runc, `alpine_true` | 233.2 | 252.9 | 220.7–269.5 |
| runsc `docker run --rm`, `python_print` | 232.1 | 246.1 | 221.3–248.9 |
| runsc, `alpine_true` | 215.8 | 227.5 | 203.2–229.4 |

- A restore runs `print('hi')` and exits in 149 ms. That is 93 ms faster than runc (0.62×), 83 ms faster than runsc
  (0.64×) and 3.1× faster than a Firecracker cold boot. Even the slowest restore (158.8 ms) beats the fastest runc
  (231.9 ms) and runsc (221.3 ms) `python_print` launches.
- The cold-boot anchors agree with `perf-n2s8`: Firecracker `python_print` 464 vs 453 ms, runc 243 vs 237 ms,
  runsc 232 vs 221 ms.
- Where the restore time goes: the VM is running again 6 ms after spawn. Another 107 ms pass before `hi` appears,
  and 36 ms more before Firecracker exits (guest reboot). So resume → exit takes about 143 ms. The snapshot was taken
  at the same point a cold boot reaches at userspace-ready, and a cold-booted guest needs only 94 ms from there
  (median 370.7 ms) to exit (464.4 ms) for the same probe. One likely cause of the difference is that the restored
  guest's memory is faulted in lazily from the mmap'd file on first touch. This is not measured.

**H1 input for C (verdict table, `todo.md` P0):**

- **Part 2 (snapshot parity): supported.** Restore to first output and exit takes 149 ms (p95 157). That beats the
  same-session cold container launches (runc 243, runsc 232 ms) and the Firecracker cold boot (464 ms), and matches
  the ~150 ms H1 cites.
- **Part 1 (cold-start order): partly refuted, again.** runc < gVisor does not hold. runsc is faster than runc in this
  session too (`python_print` 232 vs 243 ms; `alpine_true` 216 vs 233 ms), as in `perf-n2s8` (221 vs 237 ms).
  Firecracker < Kata·CLH holds: 464 ms here vs 2,817 ms for Kata·CLH in `perf-n2s8` (`results/RESULTS.md`). Kata
  was not part of this session's cold starts, so that comparison crosses sessions.
- **Caveats to print next to the numbers:**
  - No jailer and no network device.
  - The snapshot holds an already booted guest, with whatever its page cache held at that point. This is the
    pre-warmed-snapshot path that production warm pools build on, not a cold start; a warm pool itself was not
    measured.
  - The 2 GiB memory file had just been written, so it was most likely in the host page cache. A restore from a cold
    disk would be slower (not measured).
  - The container cold starts include containerd and image setup, which Firecracker's spawn → exit does not (see the
    `todo.md` item on Firecracker labels).
  - Single host with nested virtualization.

**Limitations:**

- Kata was not in the same-session cold starts. Its 2,817 ms (Kata·CLH `python_print`) comes from `perf-n2s8`
  (`results/RESULTS.md`), not from this session.
- One snapshot, Full type, File memory backend, warm host page cache, no jailer and no network (see the caveats above).
- Warm pools (keeping N restored VMs ready) were not measured; the 149 ms is one restore of a pre-warmed snapshot.

## Problems & changes after seeing data

| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| Snapshot-creation record has `rc: -9` | the harness kills the paused VM after `/snapshot/create` returns | none; `ok: true` and both files present | Firecracker |
| Restored guest needs ~107 ms from resume to `hi` | probably lazy page-in of the mmap'd memory file (not measured) | none; reported as an observation | Firecracker |
| External code review of the first commit (two Gemini 4 Neon reviews, after the run): `summary.json` came from an unrecorded snippet with nearest-rank p95; `fc_bench.py` could report `ok` after a hang following `hi`, dropped `console_tail` on some failures and could leak its temporary config; this log said slides and narration were unchanged although they were | analysis snippet not in the repo; failure paths of the new suite not exercised; stale log text | `snapshot_summary.py` added and `summary.json` regenerated (linear p95, up to 0.9 ms different); `fc_bench.py` failure handling fixed (no effect on the 20 recorded restores); the deliverables actually changed are now listed below. No re-run needed | Firecracker (analysis and failure handling only) |

The feared nested-virtualization failure (CPU features or KVM capabilities missing at restore) did not happen.
Nothing was changed between the smoke test and the timing run; the post-review changes in the last row touch only
analysis and failure handling.

## Decision / follow-ups

- H1 part 2 moves from Future Work to measured (149 ms restore, same session).
- Deliverables changed in this PR (C owns them and reviews the PR):
  - `slides/index.html`, Conclusion slide, limitation line: "未測 Firecracker snapshot restore（E2B 式 ~150 ms 啟動）"
    became "Firecracker snapshot restore 已補測：149 ms（Log 15；預熱 snapshot、無 jailer）".
  - `docs/presentation-script.md`: the closing narration (Slide 16) drops "未測 snapshot restore" and says
    "snapshot restore 補測為 149 ms，細節見 Q&A"; a new Q&A entry "Firecracker snapshot 有多快？" gives the numbers
    and caveats above.
- Not done (Future Work):
  - warm-pool scheduling (keeping N restored VMs ready)
  - diff snapshots and the UFFD memory backend (only Full + File was measured)
  - restore with the jailer, with a network device, or from a cold host page cache
  - concurrent restores (density) and restore under load
  - snapshot restore for Kata
