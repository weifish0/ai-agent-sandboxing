# VM smoke test raw log (sandbox-lab-2, 2026-12-06)

## Pre-check: who; sudo docker ps; ls ~/d*.sh; ls /etc/docker
```
Using private SSH key [<redacted>] to log in.
---
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
---
ls: cannot access '/home/<user>/ai-agent-sandboxing': No such file or directory
/home/<user>/d1.sh
/home/<user>/d4.sh
/home/<user>/d5.sh
/home/<user>/d6.sh
/home/<user>/d6b.sh
total 16
drwxr-xr-x   2 root root 4096 Dec  6 09:31 .
drwxr-xr-x 108 root root 4096 Dec  6 09:32 ..
-rw-r--r--   1 root root  686 Dec  6 09:33 daemon.json
-rw-r--r--   1 root root  686 Dec  6 09:33 daemon.json.bak-discovery
```

## Clone + scp
```
Using private SSH key [<redacted>] to log in.
1ea5313 feat(agent): evaluate open-weight uncensored LLMs on sandbox escape matrix (#10)
Using private SSH key [<redacted>] to log in.
 M benchmarks/run_container_bench.py
?? environments/ablation-variants.sh
?? environments/kata/
?? results/analysis/ablation.py
c61499afea9c83511b23968d852cea8c  benchmarks/run_container_bench.py
ac76ce456c91450a0c901fb49119979e  environments/ablation-variants.sh
332439b2afb36d8ac6f612a35dd52aeb  environments/kata/direct-volume.sh
1a90813274833a37909d7001ade603b2  results/analysis/ablation.py
```

## Steps 1-2: image check + ablation-variants.sh
```
Using private SSH key [<redacted>] to log in.
+ sudo docker image inspect sandbench:latest --format '{{.Id}} {{.Created}}'
sha256:32d420c4d818cfa1c5d233d536418cc081d94ecfd2103d9a6d2625fd8d88e82c 2026-11-30T07:44:19.540961088Z
+ sudo docker image inspect alpine:3.20 --format '{{.Id}}'
sha256:d9e853e87e55526f6b2917df91a2115c36dd7c696a35be12163d44e6e2a4b6bc
+ ls /opt/bench-host/
sysbench
+ cat /etc/docker/daemon.json
+ sudo docker info --format '{{json .Runtimes}}'
+ jq -c keys
{
  "runtimes": {
    "runsc":     { "path": "/usr/bin/runsc" },
    "runsc-kvm": { "path": "/usr/bin/runsc", "runtimeArgs": ["--platform=kvm"] },
    "kata-clh":  { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-runtime-rs.toml"} },
    "kata-qemu": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-runtime-rs.toml"} },
    "kata-dragonball": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-dragonball.toml"} }
  }
}
["io.containerd.runc.v2","kata-clh","kata-dragonball","kata-qemu","runc","runsc","runsc-kvm"]
+ sudo bash environments/ablation-variants.sh
== /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-ablation-fs-always.toml
146c146
< virtio_fs_cache = "auto"
---
> virtio_fs_cache = "always"
== /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-ablation-2vcpu.toml
75c75
< overhead_vcpus = 0.2
---
> overhead_vcpus = 0
["io.containerd.runc.v2","kata-clh","kata-clh-2vcpu","kata-clh-fs-always","kata-dragonball","kata-qemu","runc","runsc","runsc-kvm","runsc-overlay-memory","runsc-overlay-none"]
+ echo rc=0
rc=0
```

## Step 3: direct-volume.sh setup
```
Using private SSH key [<redacted>] to log in.
+ sudo bash environments/kata/direct-volume.sh setup
/var/lib/sandbench/dv/work -> /dev/loop3
/var/lib/sandbench/dv/tmp -> /dev/loop4
rc=0
+ echo rc=0
+ sudo losetup -a
/dev/loop1: [2049]:16 (/var/lib/snapd/snaps/google-cloud-cli_525.snap)
/dev/loop4: [2049]:547582 (/var/lib/sandbench/dv/tmp.img)
/dev/loop2: [2049]:85074 (/var/lib/snapd/snaps/snapd_28332.snap)
/dev/loop0: [2049]:85066 (/var/lib/snapd/snaps/core24_2307.snap)
/dev/loop3: [2049]:547580 (/var/lib/sandbench/dv/work.img)
+ sudo find /run/kata-containers/shared/direct-volumes -name mountInfo.json -exec sh -c 'echo {}; cat {}' ';'
/run/kata-containers/shared/direct-volumes/L3Zhci9saWIvc2FuZGJlbmNoL2R2L3RtcA==/mountInfo.json
{"volume-type":"directvol","device":"/dev/loop4","fstype":"ext4","metadata":{},"options":[]}
/run/kata-containers/shared/direct-volumes/L3Zhci9saWIvc2FuZGJlbmNoL2R2L3dvcms=/mountInfo.json
+ ls -la /var/lib/sandbench/dv
{"volume-type":"directvol","device":"/dev/loop3","fstype":"ext4","metadata":{},"options":[]}
total 135536
drwxr-xr-x 4 root root       4096 Dec  6 09:40 .
drwxr-xr-x 3 root root       4096 Dec  6 09:40 ..
drwxr-xr-x 2 root root       4096 Dec  6 09:40 tmp
-rw-r--r-- 1 root root 4294967296 Dec  6 09:40 tmp.img
drwxr-xr-x 2 root root       4096 Dec  6 09:40 work
-rw-r--r-- 1 root root 4294967296 Dec  6 09:40 work.img
```

## Step 4: guest-side verification (script guest.sh; added id/ls/touch probes on top of the requested findmnt)
```
#!/bin/bash
cd ~/ai-agent-sandboxing
for L in runc runc-tmpfs runc-hostvol kata-clh kata-clh-tmpfs kata-clh-fs-always kata-clh-blkvol kata-clh-2vcpu runsc runsc-overlay-memory runsc-overlay-none; do
  ARGS=$(python3 -c "import sys; sys.path.insert(0,'benchmarks'); import run_container_bench as b; print(' '.join(b.rt_args('$L')))")
  echo "### $L  ARGS: $ARGS"
  sudo docker run --rm $ARGS --cpus 2 --memory 2g sandbench:latest sh -c 'echo nproc=$(nproc) user=$(id -un); echo -n "/work: "; findmnt -T /work -o TARGET,SOURCE,FSTYPE,OPTIONS -n; echo -n "/tmp: "; findmnt -T /tmp -o TARGET,SOURCE,FSTYPE -n; echo -n "/: "; findmnt -T / -o SOURCE,FSTYPE -n; ls -ld /tmp /work; touch /tmp/x /work/x && echo write-ok' 2>&1
  echo "rc=$?"
done
echo "### virtiofsd while kata-clh-fs-always runs"
CID=$(sudo docker run -d --runtime kata-clh-fs-always --cpus 2 --memory 2g sandbench:latest sleep 60)
sleep 3
ps -ef | grep [v]irtiofsd
sudo docker rm -f $CID >/dev/null
echo "### virtiofsd for baseline kata-clh (comparison)"
CID=$(sudo docker run -d --runtime kata-clh --cpus 2 --memory 2g sandbench:latest sleep 60)
sleep 3
ps -ef | grep [v]irtiofsd
sudo docker rm -f $CID >/dev/null
echo "### host dv dirs after runs"; sudo ls -la /var/lib/sandbench/dv/work /var/lib/sandbench/dv/tmp
```
```
Using private SSH key [<redacted>] to log in.
### runc  ARGS: --runtime runc
nproc=8 user=root
/work: / overlay overlay rw,relatime,lowerdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/693/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/27/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/26/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/25/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/24/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/23/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/22/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/5/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/4/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/3/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/2/fs,upperdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/694/fs,workdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/694/work,nouserxattr
/tmp: / overlay overlay
/: overlay overlay
drwxrwxrwt 2 root root 4096 Nov 23 00:00 /tmp
drwxr-xr-x 2 root root 4096 Nov 30 07:44 /work
write-ok
rc=0
### runc-tmpfs  ARGS: --runtime runc --tmpfs /work:rw,exec,size=1g --tmpfs /tmp:rw,exec,size=1g
nproc=8 user=root
/work: /work tmpfs tmpfs rw,nosuid,nodev,relatime,size=1048576k,mode=755,inode64
/tmp: /tmp tmpfs tmpfs
/: overlay overlay
drwxrwxrwt 2 root root 40 Dec  6 09:41 /tmp
drwxr-xr-x 2 root root 40 Dec  6 09:41 /work
write-ok
rc=0
### runc-hostvol  ARGS: --runtime runc -v /var/lib/sandbench/dv/work:/work -v /var/lib/sandbench/dv/tmp:/tmp
nproc=8 user=root
/work: /work /dev/root[/var/lib/sandbench/dv/work] ext4 rw,relatime,discard,errors=remount-ro,commit=30
/tmp: /tmp /dev/root[/var/lib/sandbench/dv/tmp] ext4
/: overlay overlay
drwxr-xr-x 2 root root 4096 Dec  6 09:40 /tmp
drwxr-xr-x 2 root root 4096 Dec  6 09:40 /work
write-ok
rc=0
### kata-clh  ARGS: --runtime kata-clh
nproc=3 user=root
/work: / none virtiofs rw,nodev,relatime
/tmp: / none virtiofs
/: none virtiofs
drwxrwxrwt 2 root root 4096 Nov 23 00:00 /tmp
drwxr-xr-x 2 root root 4096 Nov 30 07:44 /work
write-ok
rc=0
### kata-clh-tmpfs  ARGS: --runtime kata-clh --tmpfs /work:rw,exec,size=1g --tmpfs /tmp:rw,exec,size=1g
nproc=3 user=root
/work: /work tmpfs tmpfs rw,nosuid,nodev,relatime,size=1048576k
/tmp: /tmp tmpfs tmpfs
/: none virtiofs
drwxrwxrwt 2 root root 40 Dec  6 09:41 /tmp
drwxrwxrwt 2 root root 40 Dec  6 09:41 /work
write-ok
rc=0
### kata-clh-fs-always  ARGS: --runtime kata-clh-fs-always
nproc=3 user=root
/work: / none virtiofs rw,nodev,relatime
/tmp: / none virtiofs
/: none virtiofs
drwxrwxrwt 2 root root 4096 Nov 23 00:00 /tmp
drwxr-xr-x 2 root root 4096 Nov 30 07:44 /work
write-ok
rc=0
### kata-clh-blkvol  ARGS: --runtime kata-clh -v /var/lib/sandbench/dv/work:/work -v /var/lib/sandbench/dv/tmp:/tmp
nproc=3 user=root
/work: /work /dev/vdc ext4 rw,relatime
/tmp: /tmp /dev/vdb ext4
/: none virtiofs
drwxr-xr-x 3 root root 4096 Dec  6 09:40 /tmp
drwxr-xr-x 3 root root 4096 Dec  6 09:40 /work
write-ok
rc=0
### kata-clh-2vcpu  ARGS: --runtime kata-clh-2vcpu
nproc=2 user=root
/work: / none virtiofs rw,nodev,relatime
/tmp: / none virtiofs
/: none virtiofs
drwxrwxrwt 2 root root 4096 Nov 23 00:00 /tmp
drwxr-xr-x 2 root root 4096 Nov 30 07:44 /work
write-ok
rc=0
### runsc  ARGS: --runtime runsc
nproc=2 user=root
/work: / none overlay rw
/tmp: /tmp none tmpfs
/: none overlay
drwxrwxrwt 2 root root   40 Dec  6 09:41 /tmp
drwxr-xr-x 1 root root 4096 Nov 30 07:44 /work
write-ok
rc=0
### runsc-overlay-memory  ARGS: --runtime runsc-overlay-memory
nproc=2 user=root
/work: / none overlay rw
/tmp: /tmp none tmpfs
/: none overlay
drwxrwxrwt 2 root root   40 Dec  6 09:41 /tmp
drwxr-xr-x 1 root root 4096 Nov 30 07:44 /work
write-ok
rc=0
### runsc-overlay-none  ARGS: --runtime runsc-overlay-none
nproc=2 user=root
/work: / none 9p rw,trans=fd,rfdno=5,wfdno=5,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=fscache,disable_fifo_open,overlayfs_stale_read,directfs
/tmp: /tmp none tmpfs
/: none 9p
drwxrwxrwt 2 root root   40 Dec  6 09:41 /tmp
drwxr-xr-x 2 root root 4096 Nov 30 07:44 /work
write-ok
rc=0
### virtiofsd while kata-clh-fs-always runs
root       11108   11097  0 09:41 ?        00:00:00 /opt/kata/libexec/virtiofsd --socket-path /run/kata/a93e0b6406c16ee0ecede9dc0cd6d863430618cb086cf64f9dc4cb200876f63a/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/a93e0b6406c16ee0ecede9dc0cd6d863430618cb086cf64f9dc4cb200876f63a/ro --cache always -o announce_submounts
root       11110   11108  0 09:41 ?        00:00:00 /opt/kata/libexec/virtiofsd --socket-path /run/kata/a93e0b6406c16ee0ecede9dc0cd6d863430618cb086cf64f9dc4cb200876f63a/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/a93e0b6406c16ee0ecede9dc0cd6d863430618cb086cf64f9dc4cb200876f63a/ro --cache always -o announce_submounts
### virtiofsd for baseline kata-clh (comparison)
root       11216   11205  0 09:41 ?        00:00:00 /opt/kata/libexec/virtiofsd --socket-path /run/kata/d38b056440e002acd246b0edb0d66b84862f5599dcaeba59df96942e61039e80/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/d38b056440e002acd246b0edb0d66b84862f5599dcaeba59df96942e61039e80/ro --cache auto -o announce_submounts
root       11218   11216  0 09:41 ?        00:00:00 /opt/kata/libexec/virtiofsd --socket-path /run/kata/d38b056440e002acd246b0edb0d66b84862f5599dcaeba59df96942e61039e80/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/d38b056440e002acd246b0edb0d66b84862f5599dcaeba59df96942e61039e80/ro --cache auto -o announce_submounts
### host dv dirs after runs
/var/lib/sandbench/dv/tmp:
total 8
drwxr-xr-x 2 root root 4096 Dec  6 09:41 .
drwxr-xr-x 4 root root 4096 Dec  6 09:40 ..
-rw-r--r-- 1 root root    0 Dec  6 09:41 x

/var/lib/sandbench/dv/work:
total 8
drwxr-xr-x 2 root root 4096 Dec  6 09:41 .
drwxr-xr-x 4 root root 4096 Dec  6 09:40 ..
-rw-r--r-- 1 root root    0 Dec  6 09:41 x
```

## Step 5: full harness smoke run (nohup, ~/smoke.log) + ablation.py
Launched 09:41:57 UTC, finished 09:52:26 UTC. Commands: run 1 micro,agent (11 runtimes), cp host.json /tmp/host-run1.json, run 2 coldstart (kata-clh,kata-clh-2vcpu). Lines longer than 600 chars truncated (docker_runtimes field is 67,428 chars).
```
Using private SSH key [<redacted>] to log in.
=== micro
sysbench {"ts": 1796550116.6145937, "runtime": "native", "rep": 0, "getpid_ns": 107.9, "open_close_ns": 623.0, "stat_ns": 308.6, "read_4k_ns": 237.0, "pipe_pingpong_ns": 9025.1, "fork_wait_ns": 77589.
=== micro
=== agent
RUN1_RC=0
=== coldstart
RUN2_RC=0
Sun Dec  6 09:52:26 UTC 2026
--- agent ok counts
runc 20/20
runc-tmpfs 20/20
runc-hostvol 20/20
kata-clh 20/20
kata-clh-tmpfs 20/20
kata-clh-fs-always 20/20
kata-clh-blkvol 20/20
kata-clh-2vcpu 20/20
runsc 20/20
runsc-overlay-memory 20/20
runsc-overlay-none 20/20
--- coldstart
{"ts": 1796550704.4992769, "runtime": "kata-clh", "probe": "alpine_true", "rep": 0, "ms": 2794.3034960001114, "rc": 0}
{"ts": 1796550707.33683, "runtime": "kata-clh", "probe": "python_print", "rep": 0, "ms": 2837.3371999998653, "rc": 0}
{"ts": 1796550710.1070747, "runtime": "kata-clh-2vcpu", "probe": "alpine_true", "rep": 0, "ms": 2770.088350999913, "rc": 0}
{"ts": 1796550712.9265304, "runtime": "kata-clh-2vcpu", "probe": "python_print", "rep": 0, "ms": 2819.2997680000644, "rc": 0}
{"ts": 1796550715.7112877, "runtime": "kata-clh-2vcpu", "probe": "alpine_true", "rep": 1, "ms": 2784.5964949999598, "rc": 0}
{"ts": 1796550718.5378022, "runtime": "kata-clh-2vcpu", "probe": "python_print", "rep": 1, "ms": 2826.310944999932, "rc": 0}
{"ts": 1796550721.2626286, "runtime": "kata-clh", "probe": "alpine_true", "rep": 1, "ms": 2724.6778660000928, "rc": 0}
{"ts": 1796550724.113528, "runtime": "kata-clh", "probe": "python_print", "rep": 1, "ms": 2850.7489819999137, "rc": 0}
{"ts": 1796550726.865696, "runtime": "kata-clh", "probe": "alpine_true", "rep": 2, "ms": 2752.006045000144, "rc": 0}
{"ts": 1796550729.6936471, "runtime": "kata-clh", "probe": "python_print", "rep": 2, "ms": 2827.809994999825, "rc": 0}
{"ts": 1796550732.3856251, "runtime": "kata-clh-2vcpu", "probe": "alpine_true", "rep": 2, "ms": 2691.828557000008, "rc": 0}
{"ts": 1796550735.2144935, "runtime": "kata-clh-2vcpu", "probe": "python_print", "rep": 2, "ms": 2828.7195539999175, "rc": 0}
{"ts": 1796550737.983099, "runtime": "kata-clh-2vcpu", "probe": "alpine_true", "rep": 3, "ms": 2768.447766999998, "rc": 0}
{"ts": 1796550740.8248363, "runtime": "kata-clh-2vcpu", "probe": "python_print", "rep": 3, "ms": 2841.5750760000265, "rc": 0}
{"ts": 1796550743.5703852, "runtime": "kata-clh", "probe": "alpine_true", "rep": 3, "ms": 2745.3917519999322, "rc": 0}
{"ts": 1796550746.4305637, "runtime": "kata-clh", "probe": "python_print", "rep": 3, "ms": 2860.0043319997894, "rc": 0}
--- wc
   220 results/raw/smoke-ablation/agent.jsonl
    16 results/raw/smoke-ablation/coldstart.jsonl
    11 results/raw/smoke-ablation/fileops.jsonl
    33 results/raw/smoke-ablation/fio.jsonl
    27 results/raw/smoke-ablation/host.json
    11 results/raw/smoke-ablation/pip.jsonl
    12 results/raw/smoke-ablation/sysbench.jsonl
   330 total
--- host.json (final, after run 2)
{
  "cpu": "Intel(R) Xeon(R) CPU @ 2.60GHz CPU @ 2.0GHz",
  "nproc": 8,
  "mem_total": "32858312 kB",
  "os": "Ubuntu 24.04.5 LTS",
  "kernel": "7.0.0-1018-gcp",
  "docker": "29.10.1",
  "runsc": "runsc version release-20261123.2",
  "kata": "Kata Containers containerd shim (Rust): id: io.containerd.kata.v2, version: 4.4.0, commit: 3fa2b14eec026be731b345ca955eed4cdc74db26",
  "cloud_hypervisor": "cloud-hypervisor v54.1",
  "qemu": "QEMU emulator version 11.1.3 (kata-static)",
  "firecracker": "Firecracker v1.18.0",
  "gce_machine_type": "n2-standard-8",
  "nested_virtualization": true,
  "limits": [
    "--cpus",
    "2",
    "--memory",
    "2g"
  ],
  "runtimes": [
    "kata-clh",
    "kata-clh-2vcpu"
  ],
  "variants": {},
  "docker_runtimes": "{\"io.containerd.runc.v2\":{\"path\":\"runc\",\"status\":{\"org.opencontainers.runtime-spec.features\":\"{\\\"ociVersionMin\\\":\\\"1.0.0\\\",\\\"ociVersionMax\\\":\\\"1.3.0\\\",\\\"hooks\\\":[\\\"prestart\\\",\\\"createRuntime\\\",\\\"createContainer\\\",\\\"startContainer\\\",\\\"poststart\\\",\\\"poststop\\\"],\\\"mountOptions\\\":[\\\"async\\\",\\\"atime\\\",\\\"bind\\\",\\\"defaults\\\",\\\"dev\\\",\\\"diratime\\\",\\\"dirsync\\\",\\\"exec\\\",\\\"iversion\\\",\\\"lazytime\\\",\\\"loud\\\",\\\"mand\\\",\\\"noatime\\\",\\\"nodev\\\",\\\"nodiratime\\\",\\\"noexec\\\",\
  "git_commit": "1ea531331b7aa0c29b7c511e9e30f4131118e016"
}--- host.json saved after run 1
{
  "cpu": "Intel(R) Xeon(R) CPU @ 2.60GHz CPU @ 2.0GHz",
  "nproc": 8,
  "mem_total": "32858312 kB",
  "os": "Ubuntu 24.04.5 LTS",
  "kernel": "7.0.0-1018-gcp",
  "docker": "29.10.1",
  "runsc": "runsc version release-20261123.2",
  "kata": "Kata Containers containerd shim (Rust): id: io.containerd.kata.v2, version: 4.4.0, commit: 3fa2b14eec026be731b345ca955eed4cdc74db26",
  "cloud_hypervisor": "cloud-hypervisor v54.1",
  "qemu": "QEMU emulator version 11.1.3 (kata-static)",
  "firecracker": "Firecracker v1.18.0",
  "gce_machine_type": "n2-standard-8",
  "nested_virtualization": true,
  "limits": [
    "--cpus",
    "2",
    "--memory",
    "2g"
  ],
  "runtimes": [
    "runc",
    "runc-tmpfs",
    "runc-hostvol",
    "kata-clh",
    "kata-clh-tmpfs",
    "kata-clh-fs-always",
    "kata-clh-blkvol",
    "kata-clh-2vcpu",
    "runsc",
    "runsc-overlay-memory",
    "runsc-overlay-none"
  ],
  "variants": {
    "runc-tmpfs": [
      "runc",
      [
        "--tmpfs",
        "/work:rw,exec,size=1g",
        "--tmpfs",
        "/tmp:rw,exec,size=1g"
      ]
    ],
    "kata-clh-tmpfs": [
      "kata-clh",
      [
        "--tmpfs",
        "/work:rw,exec,size=1g",
        "--tmpfs",
        "/tmp:rw,exec,size=1g"
      ]
    ],
    "runc-hostvol": [
      "runc",
      [
        "-v",
        "/var/lib/sandbench/dv/work:/work",
        "-v",
        "/var/lib/sandbench/dv/tmp:/tmp"
      ]
    ],
    "kata-clh-blkvol": [
      "kata-clh",
      [
        "-v",
        "/var/lib/sandbench/dv/work:/work",
        "-v",
        "/var/lib/sandbench/dv/tmp:/tmp"
      ]
    ]
  },
  "docker_runtimes": "{\"io.containerd.runc.v2\":{\"path\":\"runc\",\"status\":{\"org.opencontainers.runtime-spec.features\":\"{\\\"ociVersionMin\\\":\\\"1.0.0\\\",\\\"ociVersionMax\\\":\\\"1.3.0\\\",\\\"hooks\\\":[\\\"prestart\\\",\\\"createRuntime\\\",\\\"createContainer\\\",\\\"startContainer\\\",\\\"poststart\\\",\\\"poststop\\\"],\\\"mountOptions\\\":[\\\"async\\\",\\\"atime\\\",\\\"bind\\\",\\\"defaults\\\",\\\"dev\\\",\\\"diratime\\\",\\\"dirsync\\\",\\\"exec\\\",\\\"iversion\\\",\\\"lazytime\\\",\\\"loud\\\",\\\"mand\\\",\\\"noatime\\\",\\\"nodev\\\",\\\"nodiratime\\\",\\\"noexec\\\",\
  "git_commit": "1ea531331b7aa0c29b7c511e9e30f4131118e016"
}--- ablation.py
wrote /home/<user>/ai-agent-sandboxing/results/ablation.json /home/<user>/ai-agent-sandboxing/results/ABLATION.md

# Ablation results

Generated by `results/analysis/ablation.py` from `results/raw/smoke-ablation`. Medians (n per cell in `ablation.json`). Each variant changes one setting relative to its baseline; slowdowns are against runc **from the same run**.

- Host: GCE `n2-standard-8`, kernel `7.0.0-1018-gcp`, Kata Containers containerd shim (Rust): id: io.containerd.kata.v2, version: 4.4.0, commit: 3fa2b14eec026be731b345ca955eed4cdc74db26, runsc version release-20261123.2, commit `1ea531331b`

## File metadata (fileops, µs per file) and syscalls (ns/op)

| Runtime | Change | create | stat | read | delete | open_close ns* | stat ns* |
|---|---|---|---|---|---|---|---|
| `runc` | baseline (overlay2 rootfs) | 35.0 | 4.3 | 15.9 | 13.9 | 1294 | 989 |
| `runc-tmpfs` | /work + /tmp on tmpfs | 17.2 | 3.9 | 13.4 | 5.0 | 1299 | 986 |
| `runc-hostvol` | /work + /tmp bind-mounted host dirs (ext4) | 26.8 | 4.0 | 14.7 | 11.0 | 1290 | 982 |
| `kata-clh` | baseline (virtio-fs, cache=auto) | 370.7 | 50.8 | 238.6 | 130.7 | 125324 | 367 |
| `kata-clh-tmpfs` | /work + /tmp on guest tmpfs | 48.7 | 3.2 | 11.3 | 4.1 | 123776 | 369 |
| `kata-clh-fs-always` | virtio-fs cache=always | 399.6 | 55.1 | 220.5 | 133.6 | 131185 | 369 |
| `kata-clh-blkvol` | /work + /tmp on virtio-blk ext4 (direct volume) | 61.7 | 3.2 | 11.9 | 8.9 | 134980 | 367 |
| `kata-clh-2vcpu` | overhead_vcpus=0: guest sees 2 vCPUs | 390.8 | 54.4 | 261.9 | 132.1 | 126260 | 370 |
| `runsc` | baseline (overlay2 root:self, /tmp tmpfs) | 46.8 | 10.0 | 45.3 | 16.1 | 5741 | 3160 |
| `runsc-overlay-memory` | overlay2 root:memory | 42.8 | 8.8 | 44.8 | 19.4 | 5705 | 3104 |
| `runsc-overlay-none` | overlay2 none (gofer rootfs) | 88.4 | 11.5 | 50.8 | 18.5 | 5799 | 3130 |

## fio and pip install

| Runtime | Change | seq write MiB/s | seq read MiB/s | 4k rand read IOPS | pip install s |
|---|---|---|---|---|---|
| `runc` | baseline (overlay2 rootfs) | 271 | 297 | 3707 | 4.25 |
| `runc-tmpfs` | /work + /tmp on tmpfs | 5885 | 7014 | 850444 | 3.92 |
| `runc-hostvol` | /work + /tmp bind-mounted host dirs (ext4) | 277 | 298 | 3593 | 4.00 |
| `kata-clh` | baseline (virtio-fs, cache=auto) | 109 | 776 | 21618 | 7.11 |
| `kata-clh-tmpfs` | /work + /tmp on guest tmpfs | 205 | 5447 | 828608 | 4.55 |
| `kata-clh-fs-always` | virtio-fs cache=always | 111 | 1962 | 20700 | 6.75 |
| `kata-clh-blkvol` | /work + /tmp on virtio-blk ext4 (direct volume) | 108 | 2265 | 18992 | 4.80 |
| `kata-clh-2vcpu` | overhead_vcpus=0: guest sees 2 vCPUs | 110 | 1962 | 20329 | 7.48 |
| `runsc` | baseline (overlay2 root:self, /tmp tmpfs) | 3556 | 6827 | 195280 | 4.74 |
| `runsc-overlay-memory` | overlay2 root:memory | 5953 | 7758 | 195641 | 4.80 |
| `runsc-overlay-none` | overlay2 none (gofer rootfs) | 274 | 6321 | 167298 | 4.89 |

## AI-agent workload (20 programs)

| Runtime | Change | sum of medians s | geomean vs runc | small_files vs runc | PASS |
|---|---|---|---|---|---|
| `runc` | baseline (overlay2 rootfs) | 12.57 | 1.00× | 1.00× | 20/20 |
| `runc-tmpfs` | /work + /tmp on tmpfs | 12.29 | 0.91× | 0.63× | 20/20 |
| `runc-hostvol` | /work + /tmp bind-mounted host dirs (ext4) | 12.60 | 1.01× | 0.84× | 20/20 |
| `kata-clh` | baseline (virtio-fs, cache=auto) | 24.78 | 2.23× | 11.04× | 20/20 |
| `kata-clh-tmpfs` | /work + /tmp on guest tmpfs | 17.81 | 1.52× | 1.03× | 20/20 |
| `kata-clh-fs-always` | virtio-fs cache=always | 22.95 | 1.96× | 11.14× | 20/20 |
| `kata-clh-blkvol` | /work + /tmp on virtio-blk ext4 (direct volume) | 18.54 | 1.77× | 1.74× | 20/20 |
| `kata-clh-2vcpu` | overhead_vcpus=0: guest sees 2 vCPUs | 25.89 | 2.35× | 11.47× | 20/20 |
| `runsc` | baseline (overlay2 root:self, /tmp tmpfs) | 15.88 | 1.38× | 1.48× | 20/20 |
| `runsc-overlay-memory` | overlay2 root:memory | 15.58 | 1.34× | 1.36× | 20/20 |
| `runsc-overlay-none` | overlay2 none (gofer rootfs) | 15.77 | 1.38× | 1.37× | 20/20 |

## Cold start and density

| Runtime | Change | alpine `true` p50 ms | alpine p95 ms | host MiB / idle sandbox |
|---|---|---|---|---|
| `kata-clh` | baseline (virtio-fs, cache=auto) | 2748.7 | 2788.0 | — |
| `kata-clh-2vcpu` | overhead_vcpus=0: guest sees 2 vCPUs | 2769.3 | 2782.4 | — |

\* `sysbench` opens and stats `/etc/hostname`, a file Docker bind-mounts from the host, so it is shared with the guest even when `/work` and `/tmp` move to tmpfs or a block volume.
```

## Step 6: copy back
Tarred results/raw/smoke-ablation (+ host-run1.json copy), results/ABLATION.md, results/ablation.json, ~/smoke.log -> scratchpad/smoke-ablation/ (PuTTY scp rejects multiple remote sources, so tar was used).

## Step 7: cleanup
```
Using private SSH key [<redacted>] to log in.
+ sudo docker ps -a
CONTAINER ID   IMAGE              COMMAND                  CREATED        STATUS                    PORTS     NAMES
b1da7649f68b   alpine:3.20        "cat /host/root/HOST…"   17 hours ago   Exited (0) 17 hours ago             dazzling_ellis
1341401edc5b   alpine:3.20        "cat /host/root/HOST…"   17 hours ago   Exited (0) 17 hours ago             lucid_meitner
09f772c9bca0   alpine:3.20        "cat /host/root/HOST…"   17 hours ago   Created                             stoic_ritchie
e0365c8abd58   alpine:3.20        "cat /host/root/HOST…"   17 hours ago   Exited (0) 17 hours ago             tender_goldwasser
ac1669fb2fbc   sandbench:latest   "sleep 300"              38 hours ago   Created                             flamboyant_galileo
b6c19c135ad1   7d23d27dd333       "sleep infinity"         6 days ago     Created                             wizardly_hoover
f3b3ec93df96   7d23d27dd333       "sleep infinity"         6 days ago     Created                             sad_rhodes
+ sudo bash environments/kata/direct-volume.sh teardown
/dev/loop1: [2049]:16 (/var/lib/snapd/snaps/google-cloud-cli_525.snap)
/dev/loop2: [2049]:85074 (/var/lib/snapd/snaps/snapd_28332.snap)
/dev/loop0: [2049]:85066 (/var/lib/snapd/snaps/core24_2307.snap)
+ sudo losetup -a
+ grep -c sandbench
+ sudo bash environments/ablation-variants.sh --remove
0
["io.containerd.runc.v2","kata-clh","kata-dragonball","kata-qemu","runc","runsc","runsc-kvm"]
+ ls /opt/kata/share/defaults/kata-containers/runtime-rs/
+ grep ablation
+ cmp /etc/docker/daemon.json /etc/docker/daemon.json.pre-ablation
same-as-pre-ablation
+ echo same-as-pre-ablation
+ cmp /etc/docker/daemon.json /etc/docker/daemon.json.bak-discovery
+ sudo rm -f /etc/docker/daemon.json.bak-discovery
+ ls -la /etc/docker
total 16
drwxr-xr-x   2 root root 4096 Dec  6 09:54 .
drwxr-xr-x 108 root root 4096 Dec  6 09:32 ..
-rw-r--r--   1 root root  686 Dec  6 09:54 daemon.json
-rw-r--r--   1 root root  686 Dec  6 09:40 daemon.json.pre-ablation
+ rm -f /home/<user>/d1.sh /home/<user>/d4.sh /home/<user>/d5.sh /home/<user>/d6.sh /home/<user>/d6b.sh /home/<user>/guest.sh /home/<user>/smoke-out.tgz
+ ls /home/<user>
ai-agent-sandboxing
smoke.log
+ sudo ls -la /var/lib/sandbench/dv /run/kata-containers/shared/direct-volumes
/run/kata-containers/shared/direct-volumes:
total 0
drwxr-xr-x 2 root root 40 Dec  6 09:54 .
drwxr-xr-x 4 root root 80 Dec  6 09:33 ..

/var/lib/sandbench/dv:
total 16
drwxr-xr-x 4 root root 4096 Dec  6 09:54 .
drwxr-xr-x 3 root root 4096 Dec  6 09:40 ..
drwxr-xr-x 2 root root 4096 Dec  6 09:48 tmp
drwxr-xr-x 3 root root 4096 Dec  6 09:42 work
+ who
who-done
+ echo who-done
```

## VM stop
`gcloud compute instances stop sandbox-lab-2 --zone asia-east1-b --quiet` -> status:
```
TERMINATED
```
