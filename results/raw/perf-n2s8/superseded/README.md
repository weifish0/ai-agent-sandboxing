Records moved here were produced by harness bugs and are excluded from analysis:
- agent-firecracker-no-loopback.jsonl: fc-init did not bring up lo, so socket_echo / http_localhost failed (36/40).
- agent-firecracker-tmp-on-tmpfs.jsonl: fc-init mounted /tmp as tmpfs (RAM) while containers write /tmp to disk,
  which flattered Firecracker on /tmp-heavy tasks. Fixed: /tmp is bind-mounted from the scratch disk.
- {sysbench,fileops,fio,pip}-firecracker-tmp-on-tmpfs.jsonl: same /tmp fix, re-run for consistency.
