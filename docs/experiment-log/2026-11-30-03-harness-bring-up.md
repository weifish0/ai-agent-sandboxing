# Harness bring-up: microbenchmarks, probes, Firecracker boot

| | |
| --- | --- |
| Date / time (UTC) | 2026-11-30 06:57–07:31 |
| Run by | Claude Opus 5.5 |
| Status | done |
| Host | host A |
| Code | `benchmarks/microbench/sysbench.c`, `security/syscall_scan.c`, `security/probe.sh`, `environments/firecracker/*` |
| Raw data | smoke-test output only. The bugs below were fixed **before** any campaign data was recorded. |

## Problems & changes
| Observed | Cause | Change | Applied to |
| --- | --- | --- | --- |
| The first Firecracker boot from `fc_bench.py` hung for more than 5 minutes | `firecracker --no-api` inherited the harness's stdin | `stdin=subprocess.DEVNULL` | Firecracker harness |
| Firecracker boot took 877 ms with `quiet` only | guest kernel probing the i8042 keyboard controller | Boot args `i8042.noaux i8042.nomux i8042.nopnp i8042.dumbkbd`: 402 ms, then 366 ms ready, 395 ms total | Firecracker only (it has no i8042 device) |
| `pipe_pingpong` in `sysbench.c` deadlocked | the child kept its own write end, so it never saw EOF | The child closes `p1[1]` | all runtimes (same binary) |
| The syscall scan was killed by SIGILL | syscalls 335/336 (uretprobe/uprobe) raise SIGILL by design outside a probe trampoline | Skip 335 and 336 (60 numbers skipped in total, listed in the source) | all runtimes |
| `probe.sh` produced invalid JSON | shell heredoc quoting | Pipe the output through `json.loads`/`json.dumps` | all runtimes |
| The image build was noisy (warnings) | `-Wall` noise in a static build | `gcc -O2 -w -static` | image |

All of these are harness bugs found before measurement. None changed a recorded result.
