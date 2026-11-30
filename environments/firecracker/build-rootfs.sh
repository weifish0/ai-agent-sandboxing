#!/usr/bin/env bash
# Build Firecracker guest artifacts from the SAME sandbench image the container
# runtimes use, so all sandboxes run byte-identical userland.
#   /srv/fc/vmlinux      - Firecracker CI guest kernel (6.1 LTS)
#   /srv/fc/rootfs.ext4  - sandbench filesystem + /fc-init
set -euo pipefail
D=/srv/fc
mkdir -p "$D"
CI_VERSION="${CI_VERSION:-v1.13}"   # Firecracker CI artifact line with published guest kernels
if [ ! -f "$D/vmlinux" ]; then
  key=$(curl -fsSL "http://spec.ccfc.min.s3.amazonaws.com/?prefix=firecracker-ci/${CI_VERSION}/x86_64/vmlinux-6.1&list-type=2" \
        | grep -oP "(?<=<Key>)firecracker-ci/${CI_VERSION}/x86_64/vmlinux-6\.1\.[0-9]+(?=</Key>)" | sort -V | tail -1)
  curl -fsSL -o "$D/vmlinux" "https://s3.amazonaws.com/spec.ccfc.min/${key}"
  echo "$key" > "$D/vmlinux.source"
fi
rm -rf "$D/root" && mkdir -p "$D/root"
cid=$(docker create sandbench:latest)
docker export "$cid" | tar -x -C "$D/root"
docker rm "$cid" >/dev/null
install -m 0755 environments/firecracker/fc-init "$D/root/fc-init"
mkdir -p "$D/root/work"
rm -f "$D/rootfs.ext4"
truncate -s 2G "$D/rootfs.ext4"
mkfs.ext4 -q -F -d "$D/root" "$D/rootfs.ext4"
rm -rf "$D/root"
ls -la "$D"
