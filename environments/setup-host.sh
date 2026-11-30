#!/usr/bin/env bash
# Provision an Ubuntu 24.04 host (with /dev/kvm) with every runtime under test:
#   runc (Docker default) | gVisor runsc (systrap + KVM platforms) |
#   Kata Containers (Cloud Hypervisor, QEMU, Dragonball microVMs) | raw Firecracker
# Re-runnable. Run as root on the disposable lab VM.
set -euo pipefail

FC_VERSION="${FC_VERSION:-v1.18.0}"
KATA_VERSION="${KATA_VERSION:-4.4.0}"
export DEBIAN_FRONTEND=noninteractive

apt-get update -y
apt-get install -y ca-certificates curl gnupg jq zstd fio iperf3 hyperfine \
  bpftrace strace sysstat build-essential python3 python3-venv python3-pip \
  cpu-checker squashfs-tools e2fsprogs bc

# --- Docker CE ---------------------------------------------------------------
if ! command -v docker >/dev/null; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io
fi

# --- gVisor ------------------------------------------------------------------
if ! command -v runsc >/dev/null; then
  curl -fsSL https://gvisor.dev/archive.key | gpg --dearmor -o /usr/share/keyrings/gvisor-archive-keyring.gpg
  echo "deb [arch=amd64 signed-by=/usr/share/keyrings/gvisor-archive-keyring.gpg] https://storage.googleapis.com/gvisor/releases release main" \
    > /etc/apt/sources.list.d/gvisor.list
  apt-get update -y && apt-get install -y runsc
fi

# --- Kata Containers ---------------------------------------------------------
if [ ! -d /opt/kata ]; then
  curl -fsSL -o /tmp/kata.tar.zst \
    "https://github.com/kata-containers/kata-containers/releases/download/${KATA_VERSION}/kata-static-${KATA_VERSION}-amd64.tar.zst"
  tar --zstd -xf /tmp/kata.tar.zst -C /
fi
# Kata 4.x ships only the Rust runtime (runtime-rs). The shim rejects arbitrary
# KATA_CONF_FILE values, so each hypervisor is selected through the containerd
# runtime option `ConfigPath` in daemon.json below.
ln -sf /opt/kata/runtime-rs/bin/containerd-shim-kata-v2 /usr/local/bin/containerd-shim-kata-v2

# --- Firecracker -------------------------------------------------------------
if ! command -v firecracker >/dev/null; then
  curl -fsSL "https://github.com/firecracker-microvm/firecracker/releases/download/${FC_VERSION}/firecracker-${FC_VERSION}-x86_64.tgz" \
    | tar -xz -C /tmp
  install -m 0755 "/tmp/release-${FC_VERSION}-x86_64/firecracker-${FC_VERSION}-x86_64" /usr/local/bin/firecracker
  install -m 0755 "/tmp/release-${FC_VERSION}-x86_64/jailer-${FC_VERSION}-x86_64" /usr/local/bin/jailer
fi

# --- Register runtimes with Docker ------------------------------------------
# kata-fc is intentionally absent: Kata's Firecracker backend needs a devmapper
# snapshotter (block-device rootfs). We benchmark raw Firecracker instead
# (environments/firecracker/).
C=/opt/kata/share/defaults/kata-containers/runtime-rs
cat > /etc/docker/daemon.json <<JSON
{
  "runtimes": {
    "runsc":     { "path": "/usr/bin/runsc" },
    "runsc-kvm": { "path": "/usr/bin/runsc", "runtimeArgs": ["--platform=kvm"] },
    "kata-clh":  { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "$C/configuration-clh-runtime-rs.toml"} },
    "kata-qemu": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "$C/configuration-qemu-runtime-rs.toml"} },
    "kata-dragonball": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "$C/configuration-dragonball.toml"} }
  }
}
JSON
systemctl restart docker

kvm-ok || true
docker info --format '{{json .Runtimes}}' | jq 'keys'
