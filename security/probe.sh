#!/bin/sh
# Inside-the-sandbox, read-only isolation probe. Prints one JSON object.
# Answers: what kernel do I talk to, what can I see, what privileges do I hold?
j() { python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().strip()))'; }
yes_no() { if eval "$1" >/dev/null 2>&1; then echo true; else echo false; fi; }

kernel=$(uname -r | j)
version=$(head -c 160 /proc/version 2>/dev/null | j)
cpu_model=$(grep -m1 'model name' /proc/cpuinfo 2>/dev/null | cut -d: -f2 | j)
hypervisor_flag=$(yes_no "grep -qw hypervisor /proc/cpuinfo")
dmi=$( (cat /sys/class/dmi/id/sys_vendor /sys/class/dmi/id/product_name 2>/dev/null | tr '\n' ' ') | j)
mem_total_kb=$(awk '/MemTotal/{print $2}' /proc/meminfo)
ncpu=$(nproc)
cap_eff=$(awk '/CapEff/{print $2}' /proc/self/status | j)
seccomp=$(awk '/^Seccomp:/{print $2}' /proc/self/status | j)
dev_count=$(ls /dev | wc -l)
block_devs=$(ls /sys/block 2>/dev/null | tr '\n' ' ' | j)
kallsyms_readable=$(yes_no "head -1 /proc/kallsyms | grep -qv '^0000000000000000'")
dmesg_readable=$(yes_no "dmesg | head -1 | grep -q .")
sysfs_entries=$(ls /sys 2>/dev/null | wc -l)
mounts=$(wc -l < /proc/mounts)
root_fs=$(awk '$2=="/"{print $3}' /proc/mounts | head -1 | j)
proc_count=$(ls -d /proc/[0-9]* | wc -l)
modules=$( (wc -l < /proc/modules) 2>/dev/null || echo 0)
raw_socket=$(yes_no "python3 -c 'import socket; socket.socket(socket.AF_INET, socket.SOCK_RAW, 1)'")
docker_sock=$(yes_no "test -S /var/run/docker.sock")

cat <<JSON | python3 -c "import json,sys; print(json.dumps(json.loads(sys.stdin.read())))"
{"kernel": $kernel, "proc_version": $version, "cpu_model": $cpu_model,
 "cpu_hypervisor_flag": $hypervisor_flag, "dmi": $dmi, "mem_total_kb": ${mem_total_kb:-0},
 "ncpu": $ncpu, "cap_eff": $cap_eff, "seccomp_mode": $seccomp, "dev_entries": $dev_count,
 "block_devices": $block_devs, "kallsyms_addresses_visible": $kallsyms_readable,
 "dmesg_readable": $dmesg_readable, "sysfs_entries": $sysfs_entries, "mounts": $mounts,
 "root_fs": $root_fs, "visible_pids": $proc_count, "kernel_modules_listed": $modules,
 "raw_socket": $raw_socket, "docker_sock_present": $docker_sock}
JSON
