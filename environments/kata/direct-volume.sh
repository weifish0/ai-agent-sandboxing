#!/usr/bin/env bash
# Back /work and /tmp of a Kata container with virtio-blk ext4 disks instead of virtio-fs, for the
# kata-clh-blkvol ablation (benchmarks/run_container_bench.py VARIANTS). Run as root:
#   sudo bash environments/kata/direct-volume.sh setup      # fresh disks, before a run
#   sudo bash environments/kata/direct-volume.sh teardown   # after the run
#
# Mechanism: Kata "direct-assigned volumes". When a bind-mount source directory has a matching
# /run/kata-containers/shared/direct-volumes/<base64url(source), '=' padding kept>/mountInfo.json, the Kata
# runtime hot-plugs the named block device into the guest and the kata-agent mounts it at the target.
# kata-ctl (which normally writes this file) is not shipped in the 4.4 static tarball, so we write it directly.
# runc and runsc ignore the file and see the plain host directory.
set -euo pipefail

ROOT=/var/lib/sandbench/dv   # must match DV in benchmarks/run_container_bench.py
DV=/run/kata-containers/shared/direct-volumes
SIZE=${SIZE:-4G}
NAMES=(work tmp)

key() { printf %s "$1" | base64 -w0 | tr '+/' '-_'; }

teardown() {
  for n in "${NAMES[@]}"; do
    src="$ROOT/$n"
    rm -rf "${DV:?}/$(key "$src")"
    for l in $(losetup -j "$ROOT/$n.img" -O NAME -n 2>/dev/null); do losetup -d "$l"; done
    rm -f "$ROOT/$n.img"
    rm -rf "${src:?}" && mkdir -p "$src"   # runc-hostvol writes here directly; start each run empty
  done
}

case "${1:-}" in
  setup)
    teardown
    mkdir -p "$ROOT" "$DV"
    for n in "${NAMES[@]}"; do
      src="$ROOT/$n"
      mkdir -p "$src"
      truncate -s "$SIZE" "$ROOT/$n.img"
      mkfs.ext4 -q -F "$ROOT/$n.img"
      loop=$(losetup -f --show "$ROOT/$n.img")
      mkdir -p "$DV/$(key "$src")"
      printf '{"volume-type":"directvol","device":"%s","fstype":"ext4","metadata":{},"options":[]}\n' "$loop" \
        > "$DV/$(key "$src")/mountInfo.json"
      echo "$src -> $loop"
    done
    ;;
  teardown) teardown; losetup -a ;;
  *) echo "usage: $0 setup|teardown" >&2; exit 2 ;;
esac
