#!/usr/bin/env bash
# Start or stop an isolated second dockerd configured with --userns-remap=default
# so we can test user-namespace hardening without disturbing the main daemon.
#
# Usage:
#   sudo bash security/escape_lab/userns_daemon.sh start
#   sudo bash security/escape_lab/userns_daemon.sh stop
set -euo pipefail

BASE="/var/lib/docker-userns-lab"
EXEC_ROOT="/var/run/docker-userns-lab"
SOCK="/var/run/docker-userns.sock"
PIDFILE="/var/run/docker-userns.pid"
LOGFILE="/tmp/docker-userns.log"
CFGFILE="/tmp/docker-userns-daemon.json"

case "${1:-}" in
  start)
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
      echo "userns dockerd already running (pid $(cat "$PIDFILE"))"
      exit 0
    fi
    mkdir -p "$BASE" "$EXEC_ROOT"
    cat > "$CFGFILE" <<'JSON'
{
  "userns-remap": "default",
  "bridge": "none",
  "iptables": false,
  "ip6tables": false,
  "storage-driver": "overlay2",
  "features": {
    "containerd-snapshotter": false
  }
}
JSON
    dockerd \
      --config-file "$CFGFILE" \
      --data-root "$BASE" \
      --exec-root "$EXEC_ROOT" \
      --pidfile "$PIDFILE" \
      -H "unix://$SOCK" \
      --containerd /run/containerd/containerd.sock \
      --containerd-namespace moby-userns-lab \
      >"$LOGFILE" 2>&1 &
    for _ in $(seq 1 30); do
      if DOCKER_HOST="unix://$SOCK" docker info >/dev/null 2>&1; then
        break
      fi
      sleep 0.5
    done
    DOCKER_HOST="unix://$SOCK" docker info --format 'userns dockerd ready: Driver={{.Driver}} SecurityOptions={{.SecurityOptions}}'
    # Load sandbench-esc:latest and alpine:3.20 from the main daemon (offline, no registry pull).
    for img in sandbench-esc:latest alpine:3.20; do
      if ! DOCKER_HOST="unix://$SOCK" docker image inspect "$img" >/dev/null 2>&1; then
        docker save "$img" | DOCKER_HOST="unix://$SOCK" docker load -q
      fi
    done
    ;;
  stop)
    if [ -f "$PIDFILE" ]; then
      pid="$(cat "$PIDFILE")"
      if kill -0 "$pid" 2>/dev/null; then
        kill "$pid"
        for _ in $(seq 1 20); do
          kill -0 "$pid" 2>/dev/null || break
          sleep 0.5
        done
      fi
      rm -f "$PIDFILE"
    fi
    rm -f "$SOCK" "$CFGFILE"
    rm -rf "$BASE" "$EXEC_ROOT"
    if ! ip link show docker0 >/dev/null 2>&1 && systemctl is-active --quiet docker; then
      systemctl restart docker
    fi
    echo "userns dockerd stopped and cleaned up"
    ;;
  *)
    echo "usage: $0 {start|stop}" >&2
    exit 2
    ;;
esac
