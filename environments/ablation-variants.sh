#!/usr/bin/env bash
# Register the one-setting-at-a-time ablation runtimes with Docker (on top of environments/setup-host.sh).
# Each variant copies a baseline config and changes exactly ONE key. Re-runnable; run as root:
#   sudo bash environments/ablation-variants.sh            # register variants
#   sudo bash environments/ablation-variants.sh --remove   # restore the daemon.json backup
#
#   kata-clh-fs-always   virtio_fs_cache "auto" -> "always"   (host virtiofsd then runs with --cache always)
#   kata-clh-2vcpu       overhead_vcpus 0.2 -> 0               (guest nproc 3 -> 2 with --cpus 2; default_vcpus has no effect)
#   runsc-overlay-memory --overlay2=root:memory                (runsc default is root:self)
#   runsc-overlay-none   --overlay2=none                       (root fs served by the gofer, no overlay)
#
# Not registered: a DAX variant. With Kata 4.4 runtime-rs, virtio_fs_cache_size=1024 is parsed but the guest
# reports "virtio_fs_setup_dax: No cache capability" on both CLH and QEMU (docs/experiment-log, entry 13).
set -euo pipefail

D=/etc/docker/daemon.json
BAK=/etc/docker/daemon.json.pre-ablation
C=/opt/kata/share/defaults/kata-containers/runtime-rs

if [ "${1:-}" = "--remove" ]; then
  [ -f "$BAK" ] && cp "$BAK" "$D" && rm -f "$BAK" && systemctl restart docker
  rm -f "$C"/configuration-clh-ablation-*.toml
  docker info --format '{{json .Runtimes}}' | jq -c 'keys'
  exit 0
fi

[ -f "$BAK" ] || cp "$D" "$BAK"

variant() {  # variant <name> <key> <new value>: copy the CLH config and change one key
  local name=$1 key=$2 val=$3 out="$C/configuration-clh-ablation-$1.toml"
  sed -E "s|^([[:space:]]*$key[[:space:]]*=).*|\1 $val|" "$C/configuration-clh-runtime-rs.toml" > "$out"
  [ "$(diff "$C/configuration-clh-runtime-rs.toml" "$out" | grep -c '^>')" = 1 ] \
    || { echo "expected exactly one changed line for $name" >&2; exit 1; }
  echo "$out"
}
FS=$(variant fs-always virtio_fs_cache '"always"')
CPU=$(variant 2vcpu overhead_vcpus 0)

jq --arg fs "$FS" --arg cpu "$CPU" '.runtimes += {
  "kata-clh-fs-always":   {"runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": $fs}},
  "kata-clh-2vcpu":       {"runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": $cpu}},
  "runsc-overlay-memory": {"path": "/usr/bin/runsc", "runtimeArgs": ["--overlay2=root:memory"]},
  "runsc-overlay-none":   {"path": "/usr/bin/runsc", "runtimeArgs": ["--overlay2=none"]}
}' "$BAK" > "$D.tmp" && mv "$D.tmp" "$D"
systemctl restart docker
for f in "$FS" "$CPU"; do echo "== $f"; diff "$C/configuration-clh-runtime-rs.toml" "$f" || true; done
docker info --format '{{json .Runtimes}}' | jq -c 'keys'
