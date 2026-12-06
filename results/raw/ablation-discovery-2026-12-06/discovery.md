# sandbox-lab-2 runtime-variant configuration discovery (raw evidence)

Date: 2026-12-06 (UTC ~09:27-09:37). Host: sandbox-lab-2 (GCE, asia-east1-b), nested virt, 8 vCPU / 31 GiB, Ubuntu 24.04, kernel 7.0.0-1018-gcp.
Versions: Kata Containers containerd shim (Rust) 4.4.0 commit 3fa2b14eec026be731b345ca955eed4cdc74db26; runsc release-20261123.2 (spec 1.2.1); Docker 29.10.1; guest kernel 6.18.62.
No timing runs. Every daemon.json change was reverted (backup /etc/docker/daemon.json.bak-discovery, restored via trap + systemctl restart docker). Variant TOMLs were deleted after each script.
Output is verbatim except: lines longer than ~1500-2500 chars (kata shim TomlConfig dumps, Rust backtraces) are truncated; 'cut' marks noted.

## Script d1.sh: read-only discovery (toml grep, daemon.json, binaries, versions, storage, snapshotters)

```bash
#!/bin/bash
D=/opt/kata/share/defaults/kata-containers/runtime-rs
run(){ echo "\$ $*"; eval "$@" 2>&1; echo; }
run "ls -la $D/"
run "cat /etc/docker/daemon.json"
run "grep -n -i -E 'shared_fs|virtio_fs|cache|dax|default_vcpus|default_maxvcpus|static_sandbox|sandbox_cgroup|enable_annotations|block_device_driver|disable_block' $D/configuration-clh-runtime-rs.toml"
run "ls -la /etc/kata-containers/ 2>&1"
run "find /opt/kata -maxdepth 3 -type f -perm -u+x -name '*' | grep -v share | head -50"
run "which kata-ctl containerd-shim-kata-v2 kata-runtime runsc nerdctl"
run "ls -la /usr/local/bin | grep -i -E 'kata|runsc|containerd'"
run "containerd-shim-kata-v2 --version"
run "/opt/kata/bin/containerd-shim-kata-v2 --version"
run "runsc --version"
run "uname -a"
run "docker --version; sudo docker info --format '{{.Driver}} | {{json .DriverStatus}}'"
run "sudo docker info 2>/dev/null | grep -i -E 'storage|driver|containerd|snapshot'"
run "sudo docker images"
run "sudo ctr plugins ls | grep -i -E 'devmapper|snapshot'"
run "nproc; free -g; grep -c vmx /proc/cpuinfo; ls -la /dev/kvm"
```

```text
Using private SSH key [<redacted>] to log in.
$ ls -la /opt/kata/share/defaults/kata-containers/runtime-rs/
total 464
drwxr-xr-x 2 root root  4096 Nov 17 20:13 .
drwxr-xr-x 3 root root  4096 Nov 17 20:13 ..
-rw-r--r-- 1 root root 25100 Nov 17 20:13 configuration-clh-azure-runtime-rs.toml
-rw-r--r-- 1 root root 25114 Nov 17 20:13 configuration-clh-runtime-rs.toml
-rw-r--r-- 1 root root 25058 Nov 17 20:13 configuration-dragonball.toml
-rw-r--r-- 1 root root 22459 Nov 17 20:13 configuration-openvmm-azure-runtime-rs.toml
-rw-r--r-- 1 root root 30808 Nov 17 20:13 configuration-qemu-coco-dev-runtime-rs.toml
-rw-r--r-- 1 root root 35729 Nov 17 20:13 configuration-qemu-nvidia-cpu-runtime-rs.toml
-rw-r--r-- 1 root root 37138 Nov 17 20:13 configuration-qemu-nvidia-gpu-runtime-rs.toml
-rw-r--r-- 1 root root 34655 Nov 17 20:13 configuration-qemu-nvidia-gpu-snp-runtime-rs.toml
-rw-r--r-- 1 root root 33366 Nov 17 20:13 configuration-qemu-nvidia-gpu-tdx-runtime-rs.toml
-rw-r--r-- 1 root root 34788 Nov 17 20:13 configuration-qemu-runtime-rs.toml
-rw-r--r-- 1 root root 30088 Nov 17 20:13 configuration-qemu-se-runtime-rs.toml
-rw-r--r-- 1 root root 32595 Nov 17 20:13 configuration-qemu-snp-runtime-rs.toml
-rw-r--r-- 1 root root 31505 Nov 17 20:13 configuration-qemu-tdx-runtime-rs.toml
-rw-r--r-- 1 root root 14407 Nov 17 20:13 configuration-remote.toml
-rw-r--r-- 1 root root 19448 Nov 17 20:13 configuration-rs-fc.toml
lrwxrwxrwx 1 root root    34 Nov 17 20:13 configuration.toml -> configuration-qemu-runtime-rs.toml

$ cat /etc/docker/daemon.json
{
  "runtimes": {
    "runsc":     { "path": "/usr/bin/runsc" },
    "runsc-kvm": { "path": "/usr/bin/runsc", "runtimeArgs": ["--platform=kvm"] },
    "kata-clh":  { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-runtime-rs.toml"} },
    "kata-qemu": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-runtime-rs.toml"} },
    "kata-dragonball": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-dragonball.toml"} }
  }
}

$ grep -n -i -E 'shared_fs|virtio_fs|cache|dax|default_vcpus|default_maxvcpus|static_sandbox|sandbox_cgroup|enable_annotations|block_device_driver|disable_block' /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-runtime-rs.toml
36:enable_annotations = ["enable_iommu", "kernel_params", "kernel_verity_params", "default_vcpus", "default_memory"]
66:default_vcpus = 1
68:# Guest-side vCPU overhead budget (fractional) used with static_sandbox_resource_mgmt.
73:# default_vcpus is used instead.
86:# the hotplug functionality. For example, `default_maxvcpus = 240` specifies that until 240 vCPUs
88:# `default_maxvcpus = 8` the memory footprint will be small, but 8 will be the maximum number of
91:default_maxvcpus = 0
100:# Guest-side memory overhead budget (MiB) used with static_sandbox_resource_mgmt.
112:shared_fs = "virtio-fs"
115:virtio_fs_daemon = "/opt/kata/libexec/virtiofsd"
117:# Default size of DAX cache in MiB
118:virtio_fs_cache_size = 0
121:virtio_fs_queue_size = 1024
131:virtio_fs_extra_args = ["-o", "announce_submounts"]
133:# Cache mode:
136:#    Metadata, data, and pathname lookup are not cached in guest. They are
140:#    Metadata and pathname lookup cache expires after a configured amount of
141:#    time (default is 1 second). Data is cached while the file is open (close
145:#    Metadata, data, and pathname lookup are cached in guest and never expire.
146:virtio_fs_cache = "auto"
173:block_device_driver = "virtio-blk-pci"
175:# Specifies cache-related options for block devices.
176:# Denotes whether use of O_DIRECT (bypass the host page cache) is enabled.
178:block_device_cache_direct = false
218:# With static_sandbox_resource_mgmt, this is the pod's vCPU allocation;
219:# otherwise it is default_vcpus, even if CPUs are added later.
548:sandbox_cgroup_only = true
555:#     by the `shared_fs` setting.
586:static_sandbox_resource_mgmt = true

$ ls -la /etc/kata-containers/ 2>&1
ls: cannot access '/etc/kata-containers/': No such file or directory

$ find /opt/kata -maxdepth 3 -type f -perm -u+x -name '*' | grep -v share | head -50
/opt/kata/runtime-rs/bin/containerd-shim-kata-v2
/opt/kata/libexec/nydusd
/opt/kata/libexec/virtiofsd
/opt/kata/bin/qemu-system-x86_64
/opt/kata/bin/cloud-hypervisor
/opt/kata/bin/qemu-system-x86_64-tdx-experimental
/opt/kata/bin/qemu-system-x86_64-snp-experimental
/opt/kata/bin/openvmm

$ which kata-ctl containerd-shim-kata-v2 kata-runtime runsc nerdctl
/usr/local/bin/containerd-shim-kata-v2
/usr/bin/runsc

$ ls -la /usr/local/bin | grep -i -E 'kata|runsc|containerd'
lrwxrwxrwx  1 root root      48 Nov 30 07:43 containerd-shim-kata-v2 -> /opt/kata/runtime-rs/bin/containerd-shim-kata-v2

$ containerd-shim-kata-v2 --version
Kata Containers containerd shim (Rust): id: io.containerd.kata.v2, version: 4.4.0, commit: 3fa2b14eec026be731b345ca955eed4cdc74db26

$ /opt/kata/bin/containerd-shim-kata-v2 --version
/home/<user>/d1.sh: line 3: /opt/kata/bin/containerd-shim-kata-v2: No such file or directory

$ runsc --version
runsc version release-20261123.2
spec: 1.2.1

$ uname -a
Linux sandbox-lab-2 7.0.0-1018-gcp #20~24.04.1-Ubuntu SMP PREEMPT Fri Nov 13 17:31:51 UTC 2026 x86_64 x86_64 x86_64 GNU/Linux

$ docker --version; sudo docker info --format '{{.Driver}} | {{json .DriverStatus}}'
Docker version 29.10.1, build c48360f
overlayfs | [["driver-type","io.containerd.snapshotter.v1"]]

$ sudo docker info 2>/dev/null | grep -i -E 'storage|driver|containerd|snapshot'
 Storage Driver: overlayfs
  driver-type: io.containerd.snapshotter.v1
 Logging Driver: json-file
 Cgroup Driver: systemd
 Runtimes: kata-clh kata-dragonball kata-qemu runc runsc runsc-kvm io.containerd.runc.v2
 containerd version: b7a25261e029d68978bbf290df0a62fc819b3c51

$ sudo docker images
IMAGE                  ID             DISK USAGE   CONTENT SIZE   EXTRA
alpine:3.20            d9e853e87e55       12.2MB         3.71MB   U    
python:3.12-slim       5b5fe805d367        179MB         45.4MB        
sandbench-esc:latest   fb36de3f6f09        457MB          114MB        
sandbench:latest       32d420c4d818        453MB          113MB   U    

$ sudo ctr plugins ls | grep -i -E 'devmapper|snapshot'
io.containerd.snapshotter.v1              blockfile                linux/amd64    skip      
io.containerd.snapshotter.v1              btrfs                    linux/amd64    skip      
io.containerd.snapshotter.v1              devmapper                linux/amd64    skip      
io.containerd.snapshotter.v1              native                   linux/amd64    ok        
io.containerd.snapshotter.v1              overlayfs                linux/amd64    ok        
io.containerd.snapshotter.v1              zfs                      linux/amd64    skip      
io.containerd.snapshotter.v1              erofs                    linux/amd64    skip      
io.containerd.service.v1                  snapshots-service        -              ok        
io.containerd.grpc.v1                     snapshots                -              ok        

$ nproc; free -g; grep -c vmx /proc/cpuinfo; ls -la /dev/kvm
8
               total        used        free      shared  buff/cache   available
Mem:              31           0          30           0           0          30
Swap:              0           0           0
16
crw-rw---- 1 root kvm 10, 232 Dec  6 09:27 /dev/kvm

```

## toml context with line numbers (configuration-clh-runtime-rs.toml)

```text
Using private SSH key [<redacted>] to log in.
28: 
29: # Path to the firmware.
30: # If you want Cloud Hypervisor to use a specific firmware, set its path below.
31: firmware = ""
32: 
33: # List of valid annotation names for the hypervisor
34: # Each member of the list is a regular expression, which is the base name
35: # of the annotation, e.g. "path" for io.katacontainers.config.hypervisor.path"
36: enable_annotations = ["enable_iommu", "kernel_params", "kernel_verity_params", "default_vcpus", "default_memory"]
37: 
38: # List of valid annotations values for the hypervisor
39: # Each member of the list is a path pattern as described by glob(3).
40: # The default if not set is empty (all annotations rejected.)
55: # Do not set values here unless you understand the impact of doing so as you
56: # may stop the virtual machine from booting.
57: # To see the list of default parameters, enable hypervisor debug, create a
58: # container and look for 'default-kernel-parameters' log entries.
59: kernel_params = "cgroup_no_v1=all systemd.unified_cgroup_hierarchy=1"
60: 
61: # Default number of vCPUs per SB/VM:
62: # unspecified or 0                --> will be set to 1
63: # < 0                             --> will be set to the actual number of physical cores
64: # > 0 <= number of physical cores --> will be set to the specified number
65: # > number of physical cores      --> will be set to the actual number of physical cores
66: default_vcpus = 1
67: 
68: # Guest-side vCPU overhead budget (fractional) used with static_sandbox_resource_mgmt.
69: # When workload limits are present, vm_vcpus = requested_vcpus + overhead_vcpus
70: # (rounded up at boot). If a workload limit is set on another dimension (for example
71: # memory) but CPU is missing, requested_vcpus is treated as 0 and vm_vcpus equals
72: # overhead_vcpus (minimum 1 at boot). When no workload limits are present,
73: # default_vcpus is used instead.
74: # See docs/how-to/how-to-size-sandbox-overhead-runtime-rs.md
75: overhead_vcpus = 0.2
76: 
77: # Default maximum number of vCPUs per SB/VM:
78: # unspecified or == 0             --> will be set to the actual number of physical cores or to the maximum number
79: #                                     of vCPUs supported by KVM if that number is exceeded
80: # > 0 <= number of physical cores --> will be set to the specified number
81: # > number of physical cores      --> will be set to the actual number of physical cores or to the maximum number
82: #                                     of vCPUs supported by KVM if that number is exceeded
83: # WARNING: Depending of the architecture, the maximum number of vCPUs supported by KVM is used when
84: # the actual number of physical cores is greater than it.
85: # WARNING: Be aware that this value impacts the virtual machine's memory footprint and CPU
86: # the hotplug functionality. For example, `default_maxvcpus = 240` specifies that until 240 vCPUs
87: # can be added to a SB/VM, but the memory footprint will be big. Another example, with
88: # `default_maxvcpus = 8` the memory footprint will be small, but 8 will be the maximum number of
89: # vCPUs supported by the SB/VM. In general, we recommend that you do not edit this variable,
90: # unless you know what are you doing.
91: default_maxvcpus = 0
92: 
93: # Disable nested virtualization in the guest.
94: disable_nested_virtualization = false
95: 
96: # Default memory size in MiB for SB/VM.
97: # If unspecified then it will be set 2048 MiB.
98: default_memory = 2048
99: 
100: # Guest-side memory overhead budget (MiB) used with static_sandbox_resource_mgmt.
101: # When workload limits are present, vm_memory = requested_memory + overhead_memory.
102: # If a workload limit is set on another dimension (for example CPU) but memory is
103: # missing, requested_memory is treated as 0, so vm_memory equals overhead_memory.
104: # When no workload limits are present, default_memory is used instead.
105: # See docs/how-to/how-to-size-sandbox-overhead-runtime-rs.md
106: overhead_memory = 32
107: 
108: # Shared file system type:
109: #   - virtio-fs
110: #   - virtio-fs-nydus
111: #   - none
112: shared_fs = "virtio-fs"
113: 
114: # Path to vhost-user-fs daemon.
115: virtio_fs_daemon = "/opt/kata/libexec/virtiofsd"
116: 
117: # Default size of DAX cache in MiB
118: virtio_fs_cache_size = 0
119: 
120: # Default size of virtqueues
121: virtio_fs_queue_size = 1024
122: 
123: # Extra args for virtiofsd daemon
124: #
125: # Format example:
126: #   ["-o", "arg1=xxx,arg2", "-o", "hello world", "--arg3=yyy"]
127: # Examples:
128: #   Set virtiofsd log level to debug : ["-o", "log_level=debug"] or ["-d"]
129: #
130: # see `virtiofsd -h` for possible options.
131: virtio_fs_extra_args = ["-o", "announce_submounts"]
132: 
133: # Cache mode:
134: #
135: #  - never
136: #    Metadata, data, and pathname lookup are not cached in guest. They are
137: #    always fetched from host and any changes are immediately pushed to host.
138: #
139: #  - auto
140: #    Metadata and pathname lookup cache expires after a configured amount of
141: #    time (default is 1 second). Data is cached while the file is open (close
142: #    to open consistency).
143: #
144: #  - always
145: #    Metadata, data, and pathname lookup are cached in guest and never expire.
146: virtio_fs_cache = "auto"
147: 
148: # Bridges can be used to hot plug devices.
149: # Limitations:
150: # * Currently only pci bridges are supported
151: # * Until 30 devices per bridge can be hot plugged.
152: # * Until 5 PCI bridges can be cold plugged per VM.
153: #   This limitation could be a bug in the kernel
154: # Default number of bridges per SB/VM:
155: # unspecified or 0   --> will be set to 1
156: # > 1 <= 5           --> will be set to the specified number
157: # > 5                --> will be set to 5
158: default_bridges = 1
159: 
160: # Reclaim guest freed memory.
161: # Enabling this will result in the VM balloon device having f_reporting=on set.
162: # Then the hypervisor will use it to reclaim guest freed memory.
163: # This is useful for reducing the amount of memory used by a VM.
164: # Enabling this feature may sometimes reduce the speed of memory access in
165: # the VM.
166: #
167: # Default false
168: reclaim_guest_freed_memory = false
169: 
170: # Block device driver to be used by the hypervisor when a container's storage
171: # is backed by a block device or a file. This driver facilitates attaching the
172: # storage directly to the guest VM.
173: block_device_driver = "virtio-blk-pci"
174: 
175: # Specifies cache-related options for block devices.
176: # Denotes whether use of O_DIRECT (bypass the host page cache) is enabled.
177: # Default false
178: block_device_cache_direct = false
179: 
180: # Bandwidth rate limiter options
210: # Virtio queue size. Size: byte. default 128
211: queue_size = 128
212: 
213: # Block device multi-queue, default 1
214: num_queues = 1
215: 
216: # network_queues configures the number of virtio-net queue pairs (RX/TX) exposed to the guest.
217: # Queue pairs are capped at the VM's boot vCPUs, rounded up.
218: # With static_sandbox_resource_mgmt, this is the pod's vCPU allocation;
219: # otherwise it is default_vcpus, even if CPUs are added later.
220: # Pre-created DAN TAPs must match the effective count: multiqueue only for >1 pair.
221: # More queues can improve network throughput and reduce per-queue contention by allowing packet processing to scale
222: # across multiple vCPUs/threads (subject to host/guest capabilities and backend configuration such as vhost-net).
223: # Increasing this value consumes more resources (e.g., virtqueue state, interrupts/MSI-X vectors, backend threads),
224: # so it should typically not exceed the number of vCPUs or the practical parallelism of the networking backend.
225: # Default: 1, Range: 1..=256
540: disable_new_netns = false
541: 
542: # if enabled, the runtime will add all the kata processes inside one dedicated cgroup.
543: # The container cgroups in the host are not created, just one single cgroup per sandbox.
544: # The runtime caller is free to restrict or collect cgroup stats of the overall Kata sandbox.
545: # The sandbox cgroup path is the parent cgroup of a container with the PodSandbox annotation.
546: # The sandbox cgroup is constrained if there is no container type annotation.
547: # See: https://pkg.go.dev/github.com/kata-containers/kata-containers/src/runtime/virtcontainers#ContainerType
548: sandbox_cgroup_only = true
549: 
550: # Specifies how Kubernetes emptyDir volumes are handled.
551: # Options:
552: #
553: #   - shared-fs (default)
554: #     Shares the emptyDir folder with the guest using the method given
555: #     by the `shared_fs` setting.
556: #
557: #   - block-encrypted
558: #     Plugs a block device to be encrypted in the guest.
559: #
560: #   - block-plain
561: #     Plugs a block device to be mounted directly in the guest.
562: #
563: emptydir_mode = "shared-fs"
564: 
565: # Enabled experimental feature list, format: ["a", "b"].
566: # Experimental features are features not stable enough for production,
567: # they may break compatibility, and are prepared for a big version bump.
568: # Supported experimental features:
569: # for example:
570: #       experimental = ["force_guest_pull"]
571: # which enables force_guest_pull mode in CoCo scenarios.
572: # (default: [])
573: experimental = []
574: 
575: # If enabled, user can run pprof tools with shim v2 process through kata-monitor.
576: # (default: false)
577: enable_pprof = false
578: 
579: # If enabled, the runtime will attempt to determine appropriate sandbox size (memory, CPU) before booting the virtual machine. In
580: # this case, the runtime will not dynamically update the amount of memory and CPU in the virtual machine. This is generally helpful
581: # when a hardware architecture or hypervisor solutions is utilized which does not support CPU and/or memory hotplug.
582: # Compatibility for determining appropriate sandbox (VM) size:
583: # - When running with pods, sandbox sizing information will only be available if using Kubernetes >= 1.23 and containerd >= 1.6. CRI-O
584: #   does not yet support sandbox sizing annotations.
585: # - When running single containers using a tool like ctr, container sizing information will be available.
586: static_sandbox_resource_mgmt = true
587: 
588: # If specified, sandbox_bind_mounts identifieds host paths to be mounted(ro, rw) into the sandboxes shared path.
589: # This is only valid if filesystem sharing is utilized. The provided path(s) will be bindmounted into the shared fs directory.
590: # If defaults are utilized, these mounts should be available in the guest at `/run/kata-containers/shared/containers/sandbox-mounts`
591: # These will not be exposed to the container workloads, and are only provided for potential guest services.
592: # Now it supports three kinds of bind mount format:
593: # - "/path/to", default readonly mode.
594: # - "/path/to:ro", readonly mode.
595: # - "/path/to:rw", readwrite mode.
596: sandbox_bind_mounts = []
597: 
598: # Base directory of directly attachable network config.
599: # Network devices for VM-based containers are allowed to be placed in the
600: # host netns to eliminate as many hops as possible, which is what we
```

## runsc overlay flags; component listing

```text
Using private SSH key [<redacted>] to log in.
$ runsc help run 2>&1 | grep -i -A3 overlay

$ runsc flags 2>&1 | grep -i -A4 overlay
  -overlay
    	DEPRECATED: use --overlay2=all:memory to achieve the same effect
  -overlay2 value
    	wrap mounts with overlayfs. Format is
    	* 'none' to turn overlay mode off
    	* {mount}:{medium}[,size={size}], where
    	    'mount' can be 'root' or 'all'
    	    'medium' can be 'memory', 'self' or 'dir=/abs/dir/path' in which filestore will be created
    	    'size' optional parameter overrides default overlay upper layer size
    	 (default root:self)
  -override-procs string
    	comma-separated list of proc files to override with stubs (e.g. kallsyms)
  -panic-log string
--
    	resolution of modification times in tar archives of overlay upper layers and filesystem checkpoints. 'nanoseconds' adds about 1 KiB per tar entry. Values: seconds|nanoseconds, default: seconds
  -tcp-delayed-ack value
    	controls whether netstack TCP delays ACKs so that responses can carry them, like Linux. Values: enabled|disabled, default: enabled
  -tpuproxy
    	LEGACY: enable support for TPU devices. TPU support gets automatically enabled if TPU devices are present in the OCI spec.

$ ls /opt/kata/libexec; /opt/kata/libexec/virtiofsd --version
nydusd
virtiofsd
bash: line 1: /opt/kata/libexec/virtiofsd: Permission denied
bash: line 1: /opt/kata/bin/cloud-hypervisor: Permission denied
ls: cannot access '/run/kata-containers': No such file or directory
System.map-6.18.62-211
System.map-6.18.62-211-debug
System.map-6.18.62-211-dragonball-experimental
System.map-6.18.62-211-nvidia-gpu
config-6.18.62-211
config-6.18.62-211-debug
config-6.18.62-211-dragonball-experimental
config-6.18.62-211-nvidia-gpu
kata-cbl-mariner-3.0-mariner.image
kata-containers-coco-extension.img
kata-containers-devkit-extension.img
kata-containers-initrd-confidential.img
kata-containers-initrd.img
kata-containers-mariner.img
kata-containers-nvidia-gpu-extension.img
kata-containers-nvidia.img
kata-containers.img
kata-ubuntu-resolute-confidential.initrd
kata-ubuntu-resolute-nvidia-gpu-extension-615.71.09.image
kata-ubuntu-resolute-nvidia.image
kata-ubuntu-resolute.image
kata-ubuntu-resolute.initrd
root_hash_base.txt
root_hash_coco-extension.txt
root_hash_devkit-extension.txt
root_hash_nvidia-gpu-extension.txt
root_hash_nvidia.txt
vmlinux-6.18.62-211
vmlinux-6.18.62-211-debug
vmlinux-6.18.62-211-dragonball-experimental
vmlinux-6.18.62-211-nvidia-gpu
vmlinux-debug.container
vmlinux-dragonball-experimental.container
vmlinux-nvidia-gpu.container
vmlinux.container
vmlinuz-6.18.62-211
vmlinuz-6.18.62-211-debug
vmlinuz-6.18.62-211-dragonball-experimental
vmlinuz-6.18.62-211-nvidia-gpu
vmlinuz-debug.container
vmlinuz-dragonball-experimental.container
vmlinuz-nvidia-gpu.container
vmlinuz.container
```

## Script d4.sh: ConfigPath placement, virtio-fs cache/DAX, vCPU parity, gVisor overlay (daemon.json modified then restored)

```bash
#!/bin/bash
# Configuration discovery: Kata CLH / runsc variants. Restores daemon.json on exit.
set +e
D=/opt/kata/share/defaults/kata-containers/runtime-rs
BASE=$D/configuration-clh-runtime-rs.toml
EK=/etc/kata-containers
CREATED_EK=0
run(){ echo "\$ $*"; timeout 180 bash -c "$*" 2>&1; echo "[exit=$?]"; echo; }

cleanup(){
  echo "=================== CLEANUP ==================="
  sudo docker rm -f $(sudo docker ps -aq --filter name=disc-) >/dev/null 2>&1
  if [ -f /etc/docker/daemon.json.bak-discovery ]; then
    sudo cp /etc/docker/daemon.json.bak-discovery /etc/docker/daemon.json
    sudo systemctl restart docker
  fi
  echo "\$ cat /etc/docker/daemon.json"; cat /etc/docker/daemon.json
  echo "\$ docker info --format '{{json .Runtimes}}'"; sudo docker info --format '{{json .Runtimes}}' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(sorted(d.keys()))'
  sudo rm -f $D/configuration-clh-disc-*.toml
  sudo rm -f $EK/configuration-clh-disc-*.toml
  [ "$CREATED_EK" = 1 ] && sudo rmdir $EK
  echo "\$ ls $D | grep disc; ls $EK"; ls $D | grep disc; ls $EK 2>&1
}
trap cleanup EXIT

echo "\$ who"; who; echo "\$ docker ps"; sudo docker ps
if [ -n "$(who)" ] && [ "$(who | awk '{print $1}' | sort -u)" != "$(whoami)" ]; then echo "OTHER USER LOGGED IN - abort"; exit 1; fi
if [ -n "$(sudo docker ps -q)" ]; then echo "CONTAINERS RUNNING - abort"; exit 1; fi

sudo cp /etc/docker/daemon.json /etc/docker/daemon.json.bak-discovery
[ -d $EK ] || { sudo mkdir -p $EK; CREATED_EK=1; }

mk(){ # mk <dest> <sed-expr...>
  local dest=$1; shift
  sudo cp $BASE $dest
  for e in "$@"; do sudo sed -i -E "$e" $dest; done
  echo "--- $dest diff vs baseline:"; diff $BASE $dest
}
mk $D/configuration-clh-disc-pathA.toml
mk $EK/configuration-clh-disc-pathB.toml
mk $D/configuration-clh-disc-fs-always.toml 's/^virtio_fs_cache = .*/virtio_fs_cache = "always"/'
mk $D/configuration-clh-disc-fs-dax.toml 's/^virtio_fs_cache = .*/virtio_fs_cache = "always"/' 's/^virtio_fs_cache_size = .*/virtio_fs_cache_size = 1024/'
mk $D/configuration-clh-disc-ovh0.toml 's/^overhead_vcpus = .*/overhead_vcpus = 0/'
mk $D/configuration-clh-disc-dv0.toml 's/^default_vcpus = .*/default_vcpus = 0/'
mk $D/configuration-clh-disc-nostatic.toml 's/^static_sandbox_resource_mgmt = .*/static_sandbox_resource_mgmt = false/'
mk $D/configuration-clh-disc-nostatic-dv0.toml 's/^static_sandbox_resource_mgmt = .*/static_sandbox_resource_mgmt = false/' 's/^default_vcpus = .*/default_vcpus = 0/'

sudo python3 - <<PY
import json
p='/etc/docker/daemon.json'
d=json.load(open(p))
r=d['runtimes']
def k(name,path): r[name]={"runtimeType":"io.containerd.kata.v2","options":{"ConfigPath":path}}
D="$D"; EK="$EK"
k("kata-clh-pathA", D+"/configuration-clh-disc-pathA.toml")
k("kata-clh-pathB", EK+"/configuration-clh-disc-pathB.toml")
k("kata-clh-fs-always", D+"/configuration-clh-disc-fs-always.toml")
k("kata-clh-fs-dax", D+"/configuration-clh-disc-fs-dax.toml")
k("kata-clh-ovh0", D+"/configuration-clh-disc-ovh0.toml")
k("kata-clh-dv0", D+"/configuration-clh-disc-dv0.toml")
k("kata-clh-nostatic", D+"/configuration-clh-disc-nostatic.toml")
k("kata-clh-nostatic-dv0", D+"/configuration-clh-disc-nostatic-dv0.toml")
r["runsc-overlay-self"]={"path":"/usr/bin/runsc","runtimeArgs":["--overlay2=root:self"]}
r["runsc-overlay-none"]={"path":"/usr/bin/runsc","runtimeArgs":["--overlay2=none"]}
json.dump(d,open(p,'w'),indent=2)
PY
echo "\$ cat /etc/docker/daemon.json (modified)"; cat /etc/docker/daemon.json
sudo systemctl restart docker; sleep 2
echo "\$ docker info runtimes"; sudo docker info --format '{{json .Runtimes}}' | python3 -c 'import json,sys; print(sorted(json.load(sys.stdin).keys()))'

R="--cpus 2 --memory 2g"
echo; echo "=================== 2. ConfigPath placement ==================="
for rt in kata-clh kata-clh-pathA kata-clh-pathB; do run "sudo docker run --rm $R --runtime $rt alpine:3.20 uname -r"; done

echo; echo "=================== 3/4. virtio-fs cache / DAX ==================="
G='uname -r; echo ---mounts; cat /proc/mounts; echo ---virtiofs; mount | grep -i virtiofs; echo ---nproc; nproc'
for rt in kata-clh kata-clh-fs-always kata-clh-fs-dax; do
  echo "######## $rt"
  run "sudo docker run --rm $R --runtime $rt alpine:3.20 sh -c '$G'"
  run "sudo docker run -d --name disc-$rt $R --runtime $rt alpine:3.20 sleep 300"
  sleep 3
  run "ps -eo pid,args | grep -E 'virtiofsd' | grep -v grep"
  run "ps -eo pid,args | grep -E 'cloud-hypervisor' | grep -v grep | cut -c1-600"
  run "sudo docker exec disc-$rt sh -c 'cat /proc/mounts | grep -i -E \"virtiofs|kataShared\"; echo; cat /proc/iomem 2>/dev/null | grep -i -E \"dax|virtio\" | head; dmesg 2>/dev/null | grep -i -E \"dax|virtiofs|virtio_fs\" | head'"
  sudo docker rm -f disc-$rt >/dev/null 2>&1
done
run "sudo journalctl -u containerd --since '-5 min' --no-pager | grep -i -E 'dax|cache_size|error' | tail -20"

echo; echo "=================== 5. vCPU parity ==================="
for rt in kata-clh kata-clh-ovh0 kata-clh-dv0 kata-clh-nostatic kata-clh-nostatic-dv0; do
  echo "######## $rt (--cpus 2)"
  run "sudo docker run --rm $R --runtime $rt alpine:3.20 sh -c 'echo nproc=\$(nproc); grep -c ^processor /proc/cpuinfo; cat /sys/fs/cgroup/cpu.max 2>/dev/null; cat /sys/devices/system/cpu/online; free -m | head -2'"
done
echo "######## runc reference"; run "sudo docker run --rm $R alpine:3.20 sh -c 'echo nproc=\$(nproc); cat /sys/fs/cgroup/cpu.max'"

echo; echo "=================== 7. gVisor overlay ==================="
G2='df -T / /work /tmp 2>/dev/null; echo ---; cat /proc/mounts | head -20'
for rt in runsc runsc-overlay-self runsc-overlay-none; do
  echo "######## $rt (no /work volume)"
  run "sudo docker run --rm $R --runtime $rt alpine:3.20 sh -c '$G2'"
  echo "######## $rt (with -v volume at /work)"
  run "sudo docker run --rm $R --runtime $rt -v disc-vol:/work alpine:3.20 sh -c '$G2'"
done
run "sudo docker volume rm disc-vol"
```

```text
Using private SSH key [<redacted>] to log in.
$ who
$ docker ps
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
--- /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-pathA.toml diff vs baseline:
--- /etc/kata-containers/configuration-clh-disc-pathB.toml diff vs baseline:
--- /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-always.toml diff vs baseline:
146c146
< virtio_fs_cache = "auto"
---
> virtio_fs_cache = "always"
--- /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml diff vs baseline:
118c118
< virtio_fs_cache_size = 0
---
> virtio_fs_cache_size = 1024
146c146
< virtio_fs_cache = "auto"
---
> virtio_fs_cache = "always"
--- /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-ovh0.toml diff vs baseline:
75c75
< overhead_vcpus = 0.2
---
> overhead_vcpus = 0
--- /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-dv0.toml diff vs baseline:
66c66
< default_vcpus = 1
---
> default_vcpus = 0
--- /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-nostatic.toml diff vs baseline:
586c586
< static_sandbox_resource_mgmt = true
---
> static_sandbox_resource_mgmt = false
--- /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-nostatic-dv0.toml diff vs baseline:
66c66
< default_vcpus = 1
---
> default_vcpus = 0
586c586
< static_sandbox_resource_mgmt = true
---
> static_sandbox_resource_mgmt = false
$ cat /etc/docker/daemon.json (modified)
{
  "runtimes": {
    "runsc": {
      "path": "/usr/bin/runsc"
    },
    "runsc-kvm": {
      "path": "/usr/bin/runsc",
      "runtimeArgs": [
        "--platform=kvm"
      ]
    },
    "kata-clh": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-runtime-rs.toml"
      }
    },
    "kata-qemu": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-runtime-rs.toml"
      }
    },
    "kata-dragonball": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-dragonball.toml"
      }
    },
    "kata-clh-pathA": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-pathA.toml"
      }
    },
    "kata-clh-pathB": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/etc/kata-containers/configuration-clh-disc-pathB.toml"
      }
    },
    "kata-clh-fs-always": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-always.toml"
      }
    },
    "kata-clh-fs-dax": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml"
      }
    },
    "kata-clh-ovh0": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-ovh0.toml"
      }
    },
    "kata-clh-dv0": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-dv0.toml"
      }
    },
    "kata-clh-nostatic": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-nostatic.toml"
      }
    },
    "kata-clh-nostatic-dv0": {
      "runtimeType": "io.containerd.kata.v2",
      "options": {
        "ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-nostatic-dv0.toml"
      }
    },
    "runsc-overlay-self": {
      "path": "/usr/bin/runsc",
      "runtimeArgs": [
        "--overlay2=root:self"
      ]
    },
    "runsc-overlay-none": {
      "path": "/usr/bin/runsc",
      "runtimeArgs": [
        "--overlay2=none"
      ]
    }
  }
}$ docker info runtimes
['io.containerd.runc.v2', 'kata-clh', 'kata-clh-dv0', 'kata-clh-fs-always', 'kata-clh-fs-dax', 'kata-clh-nostatic', 'kata-clh-nostatic-dv0', 'kata-clh-ovh0', 'kata-clh-pathA', 'kata-clh-pathB', 'kata-dragonball', 'kata-qemu', 'runc', 'runsc', 'runsc-kvm', 'runsc-overlay-none', 'runsc-overlay-self']

=================== 2. ConfigPath placement ===================
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh alpine:3.20 uname -r
6.18.62
[exit=0]

$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh-pathA alpine:3.20 uname -r
6.18.62
[exit=0]

$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh-pathB alpine:3.20 uname -r
6.18.62
[exit=0]


=================== 3/4. virtio-fs cache / DAX ===================
######## kata-clh
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh alpine:3.20 sh -c 'uname -r; echo ---mounts; cat /proc/mounts; echo ---virtiofs; mount | grep -i virtiofs; echo ---nproc; nproc'
6.18.62
---mounts
none / virtiofs rw,nodev,relatime 0 0
proc /proc proc rw,nosuid,nodev,noexec,relatime 0 0
tmpfs /dev tmpfs rw,nosuid,size=65536k,mode=755 0 0
devpts /dev/pts devpts rw,nosuid,noexec,relatime,gid=5,mode=620,ptmxmode=666 0 0
sysfs /sys sysfs ro,nosuid,nodev,noexec,relatime 0 0
cgroup2 /sys/fs/cgroup cgroup2 ro,nosuid,nodev,noexec,relatime,nsdelegate,memory_recursiveprot,memory_hugetlb_accounting 0 0
mqueue /dev/mqueue mqueue rw,nosuid,nodev,noexec,relatime 0 0
shm /dev/shm tmpfs rw,relatime 0 0
kataShared /etc/hostname virtiofs rw,nodev,relatime 0 0
kataShared /etc/hosts virtiofs rw,nodev,relatime 0 0
kataShared /etc/resolv.conf virtiofs rw,nodev,relatime 0 0
tmpfs /proc/acpi tmpfs ro,relatime,size=4k,nr_inodes=1 0 0
tmpfs /proc/interrupts tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /proc/keys tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /proc/timer_list tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /sys/firmware tmpfs ro,relatime,size=4k,nr_inodes=1 0 0
proc /proc/bus proc ro,relatime 0 0
proc /proc/fs proc ro,relatime 0 0
proc /proc/irq proc ro,relatime 0 0
proc /proc/sys proc ro,relatime 0 0
---virtiofs
none on / type virtiofs (rw,nodev,relatime)
kataShared on /etc/hostname type virtiofs (rw,nodev,relatime)
kataShared on /etc/hosts type virtiofs (rw,nodev,relatime)
kataShared on /etc/resolv.conf type virtiofs (rw,nodev,relatime)
---nproc
3
[exit=0]

$ sudo docker run -d --name disc-kata-clh --cpus 2 --memory 2g --runtime kata-clh alpine:3.20 sleep 300
907ce26b30494dd2f2f00847ebc0511d952a4b590239ba4437abf9274f00de1b
[exit=0]

$ ps -eo pid,args | grep -E 'virtiofsd' | grep -v grep
   3069 /opt/kata/libexec/virtiofsd --socket-path /run/kata/907ce26b30494dd2f2f00847ebc0511d952a4b590239ba4437abf9274f00de1b/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/907ce26b30494dd2f2f00847ebc0511d952a4b590239ba4437abf9274f00de1b/ro --cache auto -o announce_submounts
   3071 /opt/kata/libexec/virtiofsd --socket-path /run/kata/907ce26b30494dd2f2f00847ebc0511d952a4b590239ba4437abf9274f00de1b/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/907ce26b30494dd2f2f00847ebc0511d952a4b590239ba4437abf9274f00de1b/ro --cache auto -o announce_submounts
[exit=0]

$ ps -eo pid,args | grep -E 'cloud-hypervisor' | grep -v grep | cut -c1-600
   3073 /opt/kata/bin/cloud-hypervisor --api-socket /run/kata/907ce26b30494dd2f2f00847ebc0511d952a4b590239ba4437abf9274f00de1b/ch-api.sock
[exit=0]

$ sudo docker exec disc-kata-clh sh -c 'cat /proc/mounts | grep -i -E "virtiofs|kataShared"; echo; cat /proc/iomem 2>/dev/null | grep -i -E "dax|virtio" | head; dmesg 2>/dev/null | grep -i -E "dax|virtiofs|virtio_fs" | head'
none / virtiofs rw,nodev,relatime 0 0
kataShared /etc/hostname virtiofs rw,nodev,relatime 0 0
kataShared /etc/hosts virtiofs rw,nodev,relatime 0 0
kataShared /etc/resolv.conf virtiofs rw,nodev,relatime 0 0

    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
[    0.333094] virtiofs virtio2: discovered new tag: kataShared
[    0.337080] virtiofs virtio2: virtio_fs_setup_dax: No cache capability
[exit=0]

######## kata-clh-fs-always
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh-fs-always alpine:3.20 sh -c 'uname -r; echo ---mounts; cat /proc/mounts; echo ---virtiofs; mount | grep -i virtiofs; echo ---nproc; nproc'
6.18.62
---mounts
none / virtiofs rw,nodev,relatime 0 0
proc /proc proc rw,nosuid,nodev,noexec,relatime 0 0
tmpfs /dev tmpfs rw,nosuid,size=65536k,mode=755 0 0
devpts /dev/pts devpts rw,nosuid,noexec,relatime,gid=5,mode=620,ptmxmode=666 0 0
sysfs /sys sysfs ro,nosuid,nodev,noexec,relatime 0 0
cgroup2 /sys/fs/cgroup cgroup2 ro,nosuid,nodev,noexec,relatime,nsdelegate,memory_recursiveprot,memory_hugetlb_accounting 0 0
mqueue /dev/mqueue mqueue rw,nosuid,nodev,noexec,relatime 0 0
shm /dev/shm tmpfs rw,relatime 0 0
kataShared /etc/hostname virtiofs rw,nodev,relatime 0 0
kataShared /etc/hosts virtiofs rw,nodev,relatime 0 0
kataShared /etc/resolv.conf virtiofs rw,nodev,relatime 0 0
tmpfs /proc/acpi tmpfs ro,relatime,size=4k,nr_inodes=1 0 0
tmpfs /proc/interrupts tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /proc/keys tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /proc/timer_list tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /sys/firmware tmpfs ro,relatime,size=4k,nr_inodes=1 0 0
proc /proc/bus proc ro,relatime 0 0
proc /proc/fs proc ro,relatime 0 0
proc /proc/irq proc ro,relatime 0 0
proc /proc/sys proc ro,relatime 0 0
---virtiofs
none on / type virtiofs (rw,nodev,relatime)
kataShared on /etc/hostname type virtiofs (rw,nodev,relatime)
kataShared on /etc/hosts type virtiofs (rw,nodev,relatime)
kataShared on /etc/resolv.conf type virtiofs (rw,nodev,relatime)
---nproc
3
[exit=0]

$ sudo docker run -d --name disc-kata-clh-fs-always --cpus 2 --memory 2g --runtime kata-clh-fs-always alpine:3.20 sleep 300
221ce930e5aa1d2420bccd583bd31bc6ac4518d2ee3e99d70c4e84f8ffe1c795
[exit=0]

$ ps -eo pid,args | grep -E 'virtiofsd' | grep -v grep
   3303 /opt/kata/libexec/virtiofsd --socket-path /run/kata/221ce930e5aa1d2420bccd583bd31bc6ac4518d2ee3e99d70c4e84f8ffe1c795/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/221ce930e5aa1d2420bccd583bd31bc6ac4518d2ee3e99d70c4e84f8ffe1c795/ro --cache always -o announce_submounts
   3305 /opt/kata/libexec/virtiofsd --socket-path /run/kata/221ce930e5aa1d2420bccd583bd31bc6ac4518d2ee3e99d70c4e84f8ffe1c795/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/221ce930e5aa1d2420bccd583bd31bc6ac4518d2ee3e99d70c4e84f8ffe1c795/ro --cache always -o announce_submounts
[exit=0]

$ ps -eo pid,args | grep -E 'cloud-hypervisor' | grep -v grep | cut -c1-600
   3307 /opt/kata/bin/cloud-hypervisor --api-socket /run/kata/221ce930e5aa1d2420bccd583bd31bc6ac4518d2ee3e99d70c4e84f8ffe1c795/ch-api.sock
[exit=0]

$ sudo docker exec disc-kata-clh-fs-always sh -c 'cat /proc/mounts | grep -i -E "virtiofs|kataShared"; echo; cat /proc/iomem 2>/dev/null | grep -i -E "dax|virtio" | head; dmesg 2>/dev/null | grep -i -E "dax|virtiofs|virtio_fs" | head'
none / virtiofs rw,nodev,relatime 0 0
kataShared /etc/hostname virtiofs rw,nodev,relatime 0 0
kataShared /etc/hosts virtiofs rw,nodev,relatime 0 0
kataShared /etc/resolv.conf virtiofs rw,nodev,relatime 0 0

    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
[    0.337782] virtiofs virtio2: discovered new tag: kataShared
[    0.341890] virtiofs virtio2: virtio_fs_setup_dax: No cache capability
[exit=0]

######## kata-clh-fs-dax
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh-fs-dax alpine:3.20 sh -c 'uname -r; echo ---mounts; cat /proc/mounts; echo ---virtiofs; mount | grep -i virtiofs; echo ---nproc; nproc'
6.18.62
---mounts
none / virtiofs rw,nodev,relatime 0 0
proc /proc proc rw,nosuid,nodev,noexec,relatime 0 0
tmpfs /dev tmpfs rw,nosuid,size=65536k,mode=755 0 0
devpts /dev/pts devpts rw,nosuid,noexec,relatime,gid=5,mode=620,ptmxmode=666 0 0
sysfs /sys sysfs ro,nosuid,nodev,noexec,relatime 0 0
cgroup2 /sys/fs/cgroup cgroup2 ro,nosuid,nodev,noexec,relatime,nsdelegate,memory_recursiveprot,memory_hugetlb_accounting 0 0
mqueue /dev/mqueue mqueue rw,nosuid,nodev,noexec,relatime 0 0
shm /dev/shm tmpfs rw,relatime 0 0
kataShared /etc/hostname virtiofs rw,nodev,relatime 0 0
kataShared /etc/hosts virtiofs rw,nodev,relatime 0 0
kataShared /etc/resolv.conf virtiofs rw,nodev,relatime 0 0
tmpfs /proc/acpi tmpfs ro,relatime,size=4k,nr_inodes=1 0 0
tmpfs /proc/interrupts tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /proc/keys tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /proc/timer_list tmpfs rw,nosuid,size=65536k,mode=755 0 0
tmpfs /sys/firmware tmpfs ro,relatime,size=4k,nr_inodes=1 0 0
proc /proc/bus proc ro,relatime 0 0
proc /proc/fs proc ro,relatime 0 0
proc /proc/irq proc ro,relatime 0 0
proc /proc/sys proc ro,relatime 0 0
---virtiofs
none on / type virtiofs (rw,nodev,relatime)
kataShared on /etc/hostname type virtiofs (rw,nodev,relatime)
kataShared on /etc/hosts type virtiofs (rw,nodev,relatime)
kataShared on /etc/resolv.conf type virtiofs (rw,nodev,relatime)
---nproc
3
[exit=0]

$ sudo docker run -d --name disc-kata-clh-fs-dax --cpus 2 --memory 2g --runtime kata-clh-fs-dax alpine:3.20 sleep 300
e3dd673383bec1af85f03592748d72230edfcf933acbc575fa0eeca2ca2189d0
[exit=0]

$ ps -eo pid,args | grep -E 'virtiofsd' | grep -v grep
   3542 /opt/kata/libexec/virtiofsd --socket-path /run/kata/e3dd673383bec1af85f03592748d72230edfcf933acbc575fa0eeca2ca2189d0/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/e3dd673383bec1af85f03592748d72230edfcf933acbc575fa0eeca2ca2189d0/ro --cache always -o announce_submounts
   3544 /opt/kata/libexec/virtiofsd --socket-path /run/kata/e3dd673383bec1af85f03592748d72230edfcf933acbc575fa0eeca2ca2189d0/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/e3dd673383bec1af85f03592748d72230edfcf933acbc575fa0eeca2ca2189d0/ro --cache always -o announce_submounts
[exit=0]

$ ps -eo pid,args | grep -E 'cloud-hypervisor' | grep -v grep | cut -c1-600
   3546 /opt/kata/bin/cloud-hypervisor --api-socket /run/kata/e3dd673383bec1af85f03592748d72230edfcf933acbc575fa0eeca2ca2189d0/ch-api.sock
[exit=0]

$ sudo docker exec disc-kata-clh-fs-dax sh -c 'cat /proc/mounts | grep -i -E "virtiofs|kataShared"; echo; cat /proc/iomem 2>/dev/null | grep -i -E "dax|virtio" | head; dmesg 2>/dev/null | grep -i -E "dax|virtiofs|virtio_fs" | head'
none / virtiofs rw,nodev,relatime 0 0
kataShared /etc/hostname virtiofs rw,nodev,relatime 0 0
kataShared /etc/hosts virtiofs rw,nodev,relatime 0 0
kataShared /etc/resolv.conf virtiofs rw,nodev,relatime 0 0

    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
    00000000-00000000 : virtio-pci-modern
[    0.337380] virtiofs virtio2: discovered new tag: kataShared
[    0.341462] virtiofs virtio2: virtio_fs_setup_dax: No cache capability
[exit=0]

$ sudo journalctl -u containerd --since '-5 min' --no-pager | grep -i -E 'dax|cache_size|error' | tail -20
Dec 06 09:31:36 sandbox-lab-2 kata[3292]: get kata config: TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: Boo ...[truncated, 5298 chars]
Dec 06 09:31:36 sandbox-lab-2 kata[3292]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: B ...[truncated, 5353 chars]
Dec 06 09:31:42 sandbox-lab-2 kata[3383]: get kata config: TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: Boo ...[truncated, 5298 chars]
Dec 06 09:31:42 sandbox-lab-2 kata[3383]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: B ...[truncated, 5353 chars]
Dec 06 09:31:42 sandbox-lab-2 kata[3432]: get config path "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml"
Dec 06 09:31:42 sandbox-lab-2 kata[3432]: load configuration from: /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml
Dec 06 09:31:42 sandbox-lab-2 kata[3432]: get kata config: TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: Boo ...[truncated, 5300 chars]
Dec 06 09:31:42 sandbox-lab-2 kata[3432]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: B ...[truncated, 5355 chars]
Dec 06 09:31:45 sandbox-lab-2 kata[3497]: get config path "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml"
Dec 06 09:31:45 sandbox-lab-2 kata[3497]: load configuration from: /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml
Dec 06 09:31:45 sandbox-lab-2 kata[3497]: get kata config: TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: Boo ...[truncated, 5300 chars]
Dec 06 09:31:45 sandbox-lab-2 kata[3497]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: B ...[truncated, 5355 chars]
Dec 06 09:31:45 sandbox-lab-2 kata[3531]: get config path "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml"
Dec 06 09:31:45 sandbox-lab-2 kata[3531]: load configuration from: /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml
Dec 06 09:31:45 sandbox-lab-2 kata[3531]: get kata config: TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: Boo ...[truncated, 5300 chars]
Dec 06 09:31:45 sandbox-lab-2 kata[3531]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: B ...[truncated, 5355 chars]
Dec 06 09:31:50 sandbox-lab-2 kata[3619]: get config path "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml"
Dec 06 09:31:50 sandbox-lab-2 kata[3619]: load configuration from: /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-disc-fs-dax.toml
Dec 06 09:31:50 sandbox-lab-2 kata[3619]: get kata config: TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: Boo ...[truncated, 5300 chars]
Dec 06 09:31:50 sandbox-lab-2 kata[3619]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_timeout_ms: 90000, kernel_modules: [], container_pipe_size: 1, launch_process_timeout: 0, mem_agent: MemAgent { enable: false, memcg_disable: Some(false), memcg_swap: Some(false), memcg_swappiness_max: Some(50), memcg_period_secs: Some(600), memcg_period_psi_percent_limit: Some(1), memcg_eviction_psi_percent_limit: Some(1), memcg_eviction_run_aging_count_min: Some(3), compact_disable: Some(false), compact_period_secs: Some(600), compact_period_psi_percent_limit: Some(1), compact_psi_percent_limit: Some(5), compact_sec_max: Some(300), compact_order: Some(9), compact_threshold: Some(1024), compact_force_times: Some(9223372036854775807) }, policy: "" }}, hypervisor: {"clh": Hypervisor { path: "/opt/kata/bin/cloud-hypervisor", valid_hypervisor_paths: ["/opt/kata/bin/cloud-hypervisor"], ctlpath: "", valid_ctlpaths: [], jailer_path: "", valid_jailer_paths: [], disable_nesting_checks: false, enable_iothreads: false, indep_iothreads: 0, blockdev_info: BlockDeviceInfo { block_device_driver: "virtio-blk-pci", block_device_aio: "io_uring", block_device_cache_set: false, block_device_cache_direct: false, block_device_cache_noflush: false, block_device_read_only_slots: 1, block_device_logical_sector_size: 0, block_device_physical_sector_size: 0, disable_image_nvdimm: false, memory_offset: 0, enable_vhost_user_store: false, vhost_user_store_path: "", valid_vhost_user_store_paths: [], disk_rate_limiter_bw_max_rate: 0, disk_rate_limiter_bw_one_time_burst: Some(0), disk_rate_limiter_ops_max_rate: 0, disk_rate_limiter_ops_one_time_burst: Some(0), queue_size: 128, num_queues: 1 }, boot_info: B ...[truncated, 5355 chars]
[exit=0]


=================== 5. vCPU parity ===================
######## kata-clh (--cpus 2)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh alpine:3.20 sh -c 'echo nproc=$(nproc); grep -c ^processor /proc/cpuinfo; cat /sys/fs/cgroup/cpu.max 2>/dev/null; cat /sys/devices/system/cpu/online; free -m | head -2'
nproc=3
3
200000 100000
0-2
              total        used        free      shared  buff/cache   available
Mem:           2018          41        1901           5          76        1944
[exit=0]

######## kata-clh-ovh0 (--cpus 2)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh-ovh0 alpine:3.20 sh -c 'echo nproc=$(nproc); grep -c ^processor /proc/cpuinfo; cat /sys/fs/cgroup/cpu.max 2>/dev/null; cat /sys/devices/system/cpu/online; free -m | head -2'
nproc=2
2
200000 100000
0-1
              total        used        free      shared  buff/cache   available
Mem:           2018          46        1898           5          75        1940
[exit=0]

######## kata-clh-dv0 (--cpus 2)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh-dv0 alpine:3.20 sh -c 'echo nproc=$(nproc); grep -c ^processor /proc/cpuinfo; cat /sys/fs/cgroup/cpu.max 2>/dev/null; cat /sys/devices/system/cpu/online; free -m | head -2'
nproc=3
3
200000 100000
0-2
              total        used        free      shared  buff/cache   available
Mem:           2018          44        1898           5          76        1941
[exit=0]

######## kata-clh-nostatic (--cpus 2)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh-nostatic alpine:3.20 sh -c 'echo nproc=$(nproc); grep -c ^processor /proc/cpuinfo; cat /sys/fs/cgroup/cpu.max 2>/dev/null; cat /sys/devices/system/cpu/online; free -m | head -2'
nproc=3
3
200000 100000
0-2
              total        used        free      shared  buff/cache   available
Mem:           4035          73        3888           5          74        3905
[exit=0]

######## kata-clh-nostatic-dv0 (--cpus 2)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh-nostatic-dv0 alpine:3.20 sh -c 'echo nproc=$(nproc); grep -c ^processor /proc/cpuinfo; cat /sys/fs/cgroup/cpu.max 2>/dev/null; cat /sys/devices/system/cpu/online; free -m | head -2'
nproc=3
3
200000 100000
0-2
              total        used        free      shared  buff/cache   available
Mem:           4035          76        3885           5          74        3902
[exit=0]

######## runc reference
$ sudo docker run --rm --cpus 2 --memory 2g alpine:3.20 sh -c 'echo nproc=$(nproc); cat /sys/fs/cgroup/cpu.max'
nproc=8
200000 100000
[exit=0]


=================== 7. gVisor overlay ===================
######## runsc (no /work volume)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime runsc alpine:3.20 sh -c 'df -T / /work /tmp 2>/dev/null; echo ---; cat /proc/mounts | head -20'
Filesystem           Type       1K-blocks      Used Available Use% Mounted on
none                 overlay    9007199254740988         0 9007199254740988   0% /
none                 tmpfs       16429156         0  16429156   0% /tmp
---
none / overlay rw 0 0
none /dev dev rw,nosuid,mode=0755 0 0
none /sys sysfs ro,nosuid,noexec,dentry_cache_limit=1000 0 0
none /proc proc rw,nosuid,noexec,dentry_cache_limit=1000 0 0
none /dev/pts devpts rw,nosuid,noexec 0 0
none /dev/shm tmpfs rw,nosuid,noexec,size=65536k,mode=1777 0 0
none /etc/hosts 9p rw,trans=fd,rfdno=7,wfdno=7,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /etc/hostname 9p rw,trans=fd,rfdno=6,wfdno=6,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /sys/fs/cgroup tmpfs ro,nosuid,noexec 0 0
none /sys/fs/cgroup/cpu cgroup rw,cpu 0 0
none /sys/fs/cgroup/cpuacct cgroup rw,cpuacct 0 0
none /sys/fs/cgroup/cpuset cgroup rw,cpuset 0 0
none /sys/fs/cgroup/devices cgroup rw,devices 0 0
none /sys/fs/cgroup/job cgroup rw,job 0 0
none /sys/fs/cgroup/memory cgroup rw,memory 0 0
none /sys/fs/cgroup/pids cgroup rw,pids 0 0
none /etc/resolv.conf 9p rw,trans=fd,rfdno=8,wfdno=8,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /tmp tmpfs rw,mode=01777 0 0
[exit=0]

######## runsc (with -v volume at /work)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime runsc -v disc-vol:/work alpine:3.20 sh -c 'df -T / /work /tmp 2>/dev/null; echo ---; cat /proc/mounts | head -20'
Filesystem           Type       1K-blocks      Used Available Use% Mounted on
none                 overlay    9007199254740988         0 9007199254740988   0% /
none                 9p         100476656   7144316  93315956   7% /work
none                 tmpfs       16429156         0  16429156   0% /tmp
---
none / overlay rw 0 0
none /dev dev rw,nosuid,mode=0755 0 0
none /sys sysfs ro,nosuid,noexec,dentry_cache_limit=1000 0 0
none /proc proc rw,nosuid,noexec,dentry_cache_limit=1000 0 0
none /work 9p rw,trans=fd,rfdno=6,wfdno=6,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /dev/pts devpts rw,nosuid,noexec 0 0
none /dev/shm tmpfs rw,nosuid,noexec,size=65536k,mode=1777 0 0
none /etc/hosts 9p rw,trans=fd,rfdno=8,wfdno=8,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /etc/hostname 9p rw,trans=fd,rfdno=7,wfdno=7,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /sys/fs/cgroup tmpfs ro,nosuid,noexec 0 0
none /sys/fs/cgroup/cpu cgroup rw,cpu 0 0
none /sys/fs/cgroup/cpuacct cgroup rw,cpuacct 0 0
none /sys/fs/cgroup/cpuset cgroup rw,cpuset 0 0
none /sys/fs/cgroup/devices cgroup rw,devices 0 0
none /sys/fs/cgroup/job cgroup rw,job 0 0
none /sys/fs/cgroup/memory cgroup rw,memory 0 0
none /sys/fs/cgroup/pids cgroup rw,pids 0 0
none /etc/resolv.conf 9p rw,trans=fd,rfdno=9,wfdno=9,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /tmp tmpfs rw,mode=01777 0 0
[exit=0]

######## runsc-overlay-self (no /work volume)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime runsc-overlay-self alpine:3.20 sh -c 'df -T / /work /tmp 2>/dev/null; echo ---; cat /proc/mounts | head -20'
Filesystem           Type       1K-blocks      Used Available Use% Mounted on
none                 overlay    9007199254740988         0 9007199254740988   0% /
none                 tmpfs       16429156         0  16429156   0% /tmp
---
none / overlay rw 0 0
none /dev dev rw,nosuid,mode=0755 0 0
none /sys sysfs ro,nosuid,noexec,dentry_cache_limit=1000 0 0
none /proc proc rw,nosuid,noexec,dentry_cache_limit=1000 0 0
none /dev/pts devpts rw,nosuid,noexec 0 0
none /dev/shm tmpfs rw,nosuid,noexec,size=65536k,mode=1777 0 0
none /etc/hosts 9p rw,trans=fd,rfdno=7,wfdno=7,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /etc/hostname 9p rw,trans=fd,rfdno=6,wfdno=6,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /sys/fs/cgroup tmpfs ro,nosuid,noexec 0 0
none /sys/fs/cgroup/cpu cgroup rw,cpu 0 0
none /sys/fs/cgroup/cpuacct cgroup rw,cpuacct 0 0
none /sys/fs/cgroup/cpuset cgroup rw,cpuset 0 0
none /sys/fs/cgroup/devices cgroup rw,devices 0 0
none /sys/fs/cgroup/job cgroup rw,job 0 0
none /sys/fs/cgroup/memory cgroup rw,memory 0 0
none /sys/fs/cgroup/pids cgroup rw,pids 0 0
none /etc/resolv.conf 9p rw,trans=fd,rfdno=8,wfdno=8,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /tmp tmpfs rw,mode=01777 0 0
[exit=0]

######## runsc-overlay-self (with -v volume at /work)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime runsc-overlay-self -v disc-vol:/work alpine:3.20 sh -c 'df -T / /work /tmp 2>/dev/null; echo ---; cat /proc/mounts | head -20'
Filesystem           Type       1K-blocks      Used Available Use% Mounted on
none                 overlay    9007199254740988         0 9007199254740988   0% /
none                 9p         100476656   7144324  93315948   7% /work
none                 tmpfs       16429156         0  16429156   0% /tmp
---
none / overlay rw 0 0
none /dev dev rw,nosuid,mode=0755 0 0
none /sys sysfs ro,nosuid,noexec,dentry_cache_limit=1000 0 0
none /proc proc rw,nosuid,noexec,dentry_cache_limit=1000 0 0
none /work 9p rw,trans=fd,rfdno=6,wfdno=6,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /dev/pts devpts rw,nosuid,noexec 0 0
none /dev/shm tmpfs rw,nosuid,noexec,size=65536k,mode=1777 0 0
none /etc/hosts 9p rw,trans=fd,rfdno=8,wfdno=8,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /etc/hostname 9p rw,trans=fd,rfdno=7,wfdno=7,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /sys/fs/cgroup tmpfs ro,nosuid,noexec 0 0
none /sys/fs/cgroup/cpu cgroup rw,cpu 0 0
none /sys/fs/cgroup/cpuacct cgroup rw,cpuacct 0 0
none /sys/fs/cgroup/cpuset cgroup rw,cpuset 0 0
none /sys/fs/cgroup/devices cgroup rw,devices 0 0
none /sys/fs/cgroup/job cgroup rw,job 0 0
none /sys/fs/cgroup/memory cgroup rw,memory 0 0
none /sys/fs/cgroup/pids cgroup rw,pids 0 0
none /etc/resolv.conf 9p rw,trans=fd,rfdno=9,wfdno=9,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /tmp tmpfs rw,mode=01777 0 0
[exit=0]

######## runsc-overlay-none (no /work volume)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime runsc-overlay-none alpine:3.20 sh -c 'df -T / /work /tmp 2>/dev/null; echo ---; cat /proc/mounts | head -20'
Filesystem           Type       1K-blocks      Used Available Use% Mounted on
none                 9p         100476656   7144336  93315936   7% /
none                 tmpfs       16429156         0  16429156   0% /tmp
---
none / 9p rw,trans=fd,rfdno=5,wfdno=5,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=fscache,disable_fifo_open,overlayfs_stale_read,directfs 0 0
none /dev dev rw,nosuid,mode=0755 0 0
none /sys sysfs ro,nosuid,noexec,dentry_cache_limit=1000 0 0
none /proc proc rw,nosuid,noexec,dentry_cache_limit=1000 0 0
none /dev/pts devpts rw,nosuid,noexec 0 0
none /dev/shm tmpfs rw,nosuid,noexec,size=65536k,mode=1777 0 0
none /etc/hosts 9p rw,trans=fd,rfdno=7,wfdno=7,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /etc/hostname 9p rw,trans=fd,rfdno=6,wfdno=6,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /sys/fs/cgroup tmpfs ro,nosuid,noexec 0 0
none /sys/fs/cgroup/cpu cgroup rw,cpu 0 0
none /sys/fs/cgroup/cpuacct cgroup rw,cpuacct 0 0
none /sys/fs/cgroup/cpuset cgroup rw,cpuset 0 0
none /sys/fs/cgroup/devices cgroup rw,devices 0 0
none /sys/fs/cgroup/job cgroup rw,job 0 0
none /sys/fs/cgroup/memory cgroup rw,memory 0 0
none /sys/fs/cgroup/pids cgroup rw,pids 0 0
none /etc/resolv.conf 9p rw,trans=fd,rfdno=8,wfdno=8,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /tmp tmpfs rw,mode=01777 0 0
[exit=0]

######## runsc-overlay-none (with -v volume at /work)
$ sudo docker run --rm --cpus 2 --memory 2g --runtime runsc-overlay-none -v disc-vol:/work alpine:3.20 sh -c 'df -T / /work /tmp 2>/dev/null; echo ---; cat /proc/mounts | head -20'
Filesystem           Type       1K-blocks      Used Available Use% Mounted on
none                 9p         100476656   7144348  93315924   7% /
none                 9p         100476656   7144348  93315924   7% /work
none                 tmpfs       16429156         0  16429156   0% /tmp
---
none / 9p rw,trans=fd,rfdno=5,wfdno=5,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=fscache,disable_fifo_open,overlayfs_stale_read,directfs 0 0
none /dev dev rw,nosuid,mode=0755 0 0
none /sys sysfs ro,nosuid,noexec,dentry_cache_limit=1000 0 0
none /proc proc rw,nosuid,noexec,dentry_cache_limit=1000 0 0
none /work 9p rw,trans=fd,rfdno=6,wfdno=6,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /dev/pts devpts rw,nosuid,noexec 0 0
none /dev/shm tmpfs rw,nosuid,noexec,size=65536k,mode=1777 0 0
none /etc/hosts 9p rw,trans=fd,rfdno=8,wfdno=8,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /etc/hostname 9p rw,trans=fd,rfdno=7,wfdno=7,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /sys/fs/cgroup tmpfs ro,nosuid,noexec 0 0
none /sys/fs/cgroup/cpu cgroup rw,cpu 0 0
none /sys/fs/cgroup/cpuacct cgroup rw,cpuacct 0 0
none /sys/fs/cgroup/cpuset cgroup rw,cpuset 0 0
none /sys/fs/cgroup/devices cgroup rw,devices 0 0
none /sys/fs/cgroup/job cgroup rw,job 0 0
none /sys/fs/cgroup/memory cgroup rw,memory 0 0
none /sys/fs/cgroup/pids cgroup rw,pids 0 0
none /etc/resolv.conf 9p rw,trans=fd,rfdno=9,wfdno=9,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
none /tmp tmpfs rw,mode=01777 0 0
[exit=0]

$ sudo docker volume rm disc-vol
disc-vol
[exit=0]

=================== CLEANUP ===================
$ cat /etc/docker/daemon.json
{
  "runtimes": {
    "runsc":     { "path": "/usr/bin/runsc" },
    "runsc-kvm": { "path": "/usr/bin/runsc", "runtimeArgs": ["--platform=kvm"] },
    "kata-clh":  { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-runtime-rs.toml"} },
    "kata-qemu": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-runtime-rs.toml"} },
    "kata-dragonball": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-dragonball.toml"} }
  }
}
$ docker info --format '{{json .Runtimes}}'
['io.containerd.runc.v2', 'kata-clh', 'kata-dragonball', 'kata-qemu', 'runc', 'runsc', 'runsc-kvm']
$ ls /opt/kata/share/defaults/kata-containers/runtime-rs | grep disc; ls /etc/kata-containers
ls: cannot access '/etc/kata-containers': No such file or directory
```

## Script d5.sh: block volume (a)(a')(b)(b')(runc a)(c attempt 1: volume-type=block, both padded+unpadded dirs), QEMU DAX side-check

```bash
#!/bin/bash
# Block-volume discovery on Kata CLH (+ runc reference), and a QEMU DAX side-check. Cleans up loop dev and daemon.json.
set +e
D=/opt/kata/share/defaults/kata-containers/runtime-rs
IMG=/var/tmp/disc-blk.img
DVROOT=/run/kata-containers/shared/direct-volumes
SRC=/var/tmp/disc-dv-src
LOOP=""
run(){ echo "\$ $*"; timeout 180 bash -c "$*" 2>&1; echo "[exit=$?]"; echo; }
cleanup(){
  echo "=================== CLEANUP ==================="
  sudo docker rm -f $(sudo docker ps -aq --filter name=disc-) >/dev/null 2>&1
  [ -n "$LOOP" ] && sudo losetup -d $LOOP
  sudo rm -f $IMG
  sudo rm -rf $DVROOT/disc-* $SRC
  [ -n "$B64P" ] && sudo rm -rf "$DVROOT/$B64P" "$DVROOT/$B64N"
  if [ -f /etc/docker/daemon.json.bak-discovery ]; then sudo cp /etc/docker/daemon.json.bak-discovery /etc/docker/daemon.json; sudo systemctl restart docker; fi
  sudo rm -f $D/configuration-qemu-disc-*.toml
  echo "\$ losetup -a"; sudo losetup -a; echo "[end losetup -a]"
  echo "\$ ls $DVROOT"; sudo ls -la $DVROOT 2>&1
  echo "\$ cat /etc/docker/daemon.json"; cat /etc/docker/daemon.json
  echo "\$ docker info runtimes"; sudo docker info --format '{{json .Runtimes}}' | python3 -c 'import json,sys; print(sorted(json.load(sys.stdin).keys()))'
  echo "\$ ls $D | grep disc"; ls $D | grep disc
}
trap cleanup EXIT
echo "\$ who"; who; echo "\$ docker ps"; sudo docker ps
[ -n "$(sudo docker ps -q)" ] && { echo "CONTAINERS RUNNING - abort"; exit 1; }
echo "\$ losetup -a (before)"; sudo losetup -a; echo "[end]"

R="--cpus 2 --memory 2g"
echo "=================== 6. Block volume ==================="
run "sudo truncate -s 4G $IMG"
LOOP=$(sudo losetup --find --show $IMG); echo "LOOP=$LOOP"
run "sudo mkfs.ext4 -q -F $LOOP && sudo blkid $LOOP"
CHK='echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---stat; stat -c "%F %t:%T" /work; echo ---lsblk; cat /proc/partitions; echo ---write; echo hi > /work/x 2>&1 && echo write-ok; ls /work 2>&1 | head'
echo "######## (a) kata-clh --mount type=bind,source=$LOOP,target=/work"
run "sudo docker run --rm $R --runtime kata-clh --mount type=bind,source=$LOOP,target=/work python:3.12-slim sh -c '$CHK'"
echo "######## (a') kata-clh -v $LOOP:/work"
run "sudo docker run --rm $R --runtime kata-clh -v $LOOP:/work python:3.12-slim sh -c '$CHK'"
echo "######## (b) kata-clh --device $LOOP"
run "sudo docker run --rm $R --runtime kata-clh --device $LOOP python:3.12-slim sh -c '$CHK; echo ---devall; ls -la /dev/ | head -40'"
echo "######## (b') kata-clh --device $LOOP:/dev/vdz"
run "sudo docker run --rm $R --runtime kata-clh --device $LOOP:/dev/xvdw python:3.12-slim sh -c 'ls -la /dev/xvdw /dev/vd* 2>&1; cat /proc/partitions'"
echo "######## (a) runc --mount type=bind,source=$LOOP,target=/work"
run "sudo docker run --rm $R --mount type=bind,source=$LOOP,target=/work python:3.12-slim sh -c '$CHK'"

echo "######## (c) direct-assigned volume"
run "ls /opt/kata/bin/kata-ctl /opt/kata/runtime-rs/bin/ ; which kata-ctl kata-runtime"
run "strings /opt/kata/runtime-rs/bin/containerd-shim-kata-v2 | grep -i -E 'direct-volumes|mountInfo.json|volume-type|directvol' | sort -u | head -20"
# manual equivalent of 'kata-ctl direct-volume add': write mountInfo.json under base64url(volume path)
sudo mkdir -p $SRC
B64P=$(python3 -c 'import base64,sys;print(base64.urlsafe_b64encode(sys.argv[1].encode()).decode())' $SRC)
B64N=${B64P%%=*}
echo "B64 padded=$B64P unpadded=$B64N"
for d in "$B64P" "$B64N"; do sudo mkdir -p "$DVROOT/$d"; echo "{\"volume-type\":\"block\",\"device\":\"$LOOP\",\"fstype\":\"ext4\",\"metadata\":{},\"options\":[]}" | sudo tee "$DVROOT/$d/mountInfo.json" >/dev/null; done
run "sudo find $DVROOT -type f -exec sh -c 'echo {}; cat {}; echo' \;"
run "sudo docker run --rm $R --runtime kata-clh -v $SRC:/work python:3.12-slim sh -c '$CHK'"
run "sudo docker run --rm $R --runtime kata-clh --mount type=bind,source=$SRC,target=/work python:3.12-slim sh -c '$CHK'"
run "sudo journalctl -u containerd --since '-3 min' --no-pager | grep -i -E 'direct|volume|block|error|warn' | grep -v 'get kata config' | cut -c1-400 | tail -30"

echo "=================== 4b. DAX side-check on kata-qemu runtime-rs ==================="
run "grep -n -E '^(shared_fs|virtio_fs_cache|virtio_fs_cache_size|virtio_fs_extra_args|overhead_vcpus|default_vcpus|static_sandbox_resource_mgmt) ' $D/configuration-qemu-runtime-rs.toml"
sudo cp /etc/docker/daemon.json /etc/docker/daemon.json.bak-discovery
sudo cp $D/configuration-qemu-runtime-rs.toml $D/configuration-qemu-disc-dax.toml
sudo sed -i -E 's/^virtio_fs_cache = .*/virtio_fs_cache = "always"/; s/^virtio_fs_cache_size = .*/virtio_fs_cache_size = 1024/' $D/configuration-qemu-disc-dax.toml
run "diff $D/configuration-qemu-runtime-rs.toml $D/configuration-qemu-disc-dax.toml"
sudo python3 -c "
import json;p='/etc/docker/daemon.json';d=json.load(open(p))
d['runtimes']['kata-qemu-disc-dax']={'runtimeType':'io.containerd.kata.v2','options':{'ConfigPath':'$D/configuration-qemu-disc-dax.toml'}}
json.dump(d,open(p,'w'),indent=2)"
sudo systemctl restart docker; sleep 2
for rt in kata-qemu kata-qemu-disc-dax; do
  echo "######## $rt"
  run "sudo docker run --rm $R --runtime $rt alpine:3.20 sh -c 'uname -r; nproc; grep -i virtiofs /proc/mounts; dmesg | grep -i -E \"dax|virtiofs\"'"
done
run "sudo docker run -d --name disc-qdax $R --runtime kata-qemu-disc-dax alpine:3.20 sleep 120"
sleep 3
run "ps -eo pid,args | grep -E 'virtiofsd|qemu-system' | grep -v grep | cut -c1-1500"
```

```text
Using private SSH key [<redacted>] to log in.
$ who
$ docker ps
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
$ losetup -a (before)
/dev/loop1: [2049]:16 (/var/lib/snapd/snaps/google-cloud-cli_525.snap)
/dev/loop2: [2049]:85074 (/var/lib/snapd/snaps/snapd_28332.snap)
/dev/loop0: [2049]:85066 (/var/lib/snapd/snaps/core24_2307.snap)
[end]
=================== 6. Block volume ===================
$ sudo truncate -s 4G /var/tmp/disc-blk.img
[exit=0]

LOOP=/dev/loop3
$ sudo mkfs.ext4 -q -F /dev/loop3 && sudo blkid /dev/loop3
/dev/loop3: UUID="a13930cd-559a-4583-bdfb-aee275dc896f" BLOCK_SIZE="4096" TYPE="ext4"
[exit=0]

######## (a) kata-clh --mount type=bind,source=/dev/loop3,target=/work
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh --mount type=bind,source=/dev/loop3,target=/work python:3.12-slim sh -c 'echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---stat; stat -c "%F %t:%T" /work; echo ---lsblk; cat /proc/partitions; echo ---write; echo hi > /work/x 2>&1 && echo write-ok; ls /work 2>&1 | head'
docker: Error response from daemon: failed to create task for container: failed to create shim task: Others("failed to handle message create container\n\nCaused by:\n    0: agent create container\n    1: rpc status: Status { code: INTERNAL, message: \"failed to mount /dev/vdb to /run/kata-containers/shared/containers/passthrough/dev_36c23d-a707235e-work, with error: EINVAL: Invalid argument\\n\\nStack backtrace:\\n   0: <unknown>\\n   1: <unknown>\\n   2: <unknown>\\n   3: <unknown>\\n   4: <unknown>\\n   5: <unknown>\\n   6: <unknown>\\n   7: <unknown>\\n   8: <unknown>\\n   9: <unknown>\\n  10: <unknown>\\n  11: <unknown>\\n  12: <unknown>\\n  13: <unknown>\\n  14: <unknown>\\n  15: <unknown>\\n  16: <unknown>\\n  17: <unknown>\\n  18: <unknown>\\n  19: <unknown>\\n  20: <unknown>\\n  21: <unknown>\\n  22: <unknown>\\n  23: <unknown>\\n  24: <unknown>\\n  25: <unknown>\\n  26: <unknown>\\n  27: <unknown>\\n  28: <unknown>\", details: [], special_fields: SpecialFields { unknown_fields: UnknownFields { fields: None }, cached_size: CachedSize { size: 0 } } }\n\nStack backtrace:\n   0: <anyhow::Error as core::convert::From<ttrpc::error::Error>>::from\n   1: <agent::kata::KataAgent as agent::Agent>::create_container::{closure#0}::{closure#0}\n   2: <agent::kata::KataAgent as agent::Agent>::create_container::{closure#0}\n   3: <virt_container::container_manager::container::Container>::create::{closure#0}\n   4: <virt_container::container_manager::manager::VirtContainerManager as common::container_manager::ContainerManager>::create_container::{closure#0}::{closure#0}\n   5: <virt_container::container_manager::manager::VirtContainerManager as common::container_manager::ContainerManager>::create_container::{closure#0}\n   6: <runtimes::manager::RuntimeHandlerManager>::handler_task_message::{closure#0}::{closure#0}\n   7: <runtimes::manager::RuntimeHandlerManager>::handler_task_message::{closure#0}\n   8: <service::task_service::TaskService as containerd_shim_protos::shim:: ...[truncated, 3343 chars]

Run 'docker run --help' for more information
[exit=125]

######## (a') kata-clh -v /dev/loop3:/work
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh -v /dev/loop3:/work python:3.12-slim sh -c 'echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---stat; stat -c "%F %t:%T" /work; echo ---lsblk; cat /proc/partitions; echo ---write; echo hi > /work/x 2>&1 && echo write-ok; ls /work 2>&1 | head'
docker: Error response from daemon: failed to create task for container: failed to create shim task: Others("failed to handle message create container\n\nCaused by:\n    0: agent create container\n    1: rpc status: Status { code: INTERNAL, message: \"failed to mount /dev/vdb to /run/kata-containers/shared/containers/passthrough/dev_2c15e7-a637362d-work, with error: EINVAL: Invalid argument\\n\\nStack backtrace:\\n   0: <unknown>\\n   1: <unknown>\\n   2: <unknown>\\n   3: <unknown>\\n   4: <unknown>\\n   5: <unknown>\\n   6: <unknown>\\n   7: <unknown>\\n   8: <unknown>\\n   9: <unknown>\\n  10: <unknown>\\n  11: <unknown>\\n  12: <unknown>\\n  13: <unknown>\\n  14: <unknown>\\n  15: <unknown>\\n  16: <unknown>\\n  17: <unknown>\\n  18: <unknown>\\n  19: <unknown>\\n  20: <unknown>\\n  21: <unknown>\\n  22: <unknown>\\n  23: <unknown>\\n  24: <unknown>\\n  25: <unknown>\\n  26: <unknown>\\n  27: <unknown>\\n  28: <unknown>\", details: [], special_fields: SpecialFields { unknown_fields: UnknownFields { fields: None }, cached_size: CachedSize { size: 0 } } }\n\nStack backtrace:\n   0: <anyhow::Error as core::convert::From<ttrpc::error::Error>>::from\n   1: <agent::kata::KataAgent as agent::Agent>::create_container::{closure#0}::{closure#0}\n   2: <agent::kata::KataAgent as agent::Agent>::create_container::{closure#0}\n   3: <virt_container::container_manager::container::Container>::create::{closure#0}\n   4: <virt_container::container_manager::manager::VirtContainerManager as common::container_manager::ContainerManager>::create_container::{closure#0}::{closure#0}\n   5: <virt_container::container_manager::manager::VirtContainerManager as common::container_manager::ContainerManager>::create_container::{closure#0}\n   6: <runtimes::manager::RuntimeHandlerManager>::handler_task_message::{closure#0}::{closure#0}\n   7: <runtimes::manager::RuntimeHandlerManager>::handler_task_message::{closure#0}\n   8: <service::task_service::TaskService as containerd_shim_protos::shim:: ...[truncated, 3343 chars]

Run 'docker run --help' for more information
[exit=125]

######## (b) kata-clh --device /dev/loop3
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh --device /dev/loop3 python:3.12-slim sh -c 'echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---stat; stat -c "%F %t:%T" /work; echo ---lsblk; cat /proc/partitions; echo ---write; echo hi > /work/x 2>&1 && echo write-ok; ls /work 2>&1 | head; echo ---devall; ls -la /dev/ | head -40'
---findmnt
---mounts
---lsdev
ls: cannot access '/dev/vd*': No such file or directory
---stat
stat: cannot statx '/work': No such file or directory
---lsblk
major minor  #blocks  name

   1        0       4096 ram0
   1        1       4096 ram1
   1        2       4096 ram2
   1        3       4096 ram3
   1        4       4096 ram4
   1        5       4096 ram5
   1        6       4096 ram6
   1        7       4096 ram7
   1        8       4096 ram8
   1        9       4096 ram9
   1       10       4096 ram10
   1       11       4096 ram11
   1       12       4096 ram12
   1       13       4096 ram13
   1       14       4096 ram14
   1       15       4096 ram15
 254        0      99328 vda
 254        1      95232 vda1
 254        2       1024 vda2
 254       16    4194304 vdb
---write
sh: 1: cannot create /work/x: Directory nonexistent
ls: cannot access '/work': No such file or directory
---devall
total 4
drwxr-xr-x 5 root root     340 Dec  6 09:33 .
drwxr-xr-x 1 root root    4096 Dec  6 09:33 ..
lrwxrwxrwx 1 root root      13 Dec  6 09:33 fd -> /proc/self/fd
crw-rw-rw- 1 root root   1,  7 Dec  6 09:33 full
brw-rw---- 1 root disk 254, 16 Dec  6 09:33 loop3
drwxrwxrwt 2 root root      40 Dec  6 09:33 mqueue
crw-rw-rw- 1 root root   1,  3 Dec  6 09:33 null
lrwxrwxrwx 1 root root       8 Dec  6 09:33 ptmx -> pts/ptmx
drwxr-xr-x 2 root root       0 Dec  6 09:33 pts
crw-rw-rw- 1 root root   1,  8 Dec  6 09:33 random
drwxrwxrwt 2 root root      40 Dec  6 09:33 shm
lrwxrwxrwx 1 root root      15 Dec  6 09:33 stderr -> /proc/self/fd/2
lrwxrwxrwx 1 root root      15 Dec  6 09:33 stdin -> /proc/self/fd/0
lrwxrwxrwx 1 root root      15 Dec  6 09:33 stdout -> /proc/self/fd/1
crw-rw-rw- 1 root root   5,  0 Dec  6 09:33 tty
crw-rw-rw- 1 root root   1,  9 Dec  6 09:33 urandom
crw-rw-rw- 1 root root   1,  5 Dec  6 09:33 zero
[exit=0]

######## (b') kata-clh --device /dev/loop3:/dev/vdz
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh --device /dev/loop3:/dev/xvdw python:3.12-slim sh -c 'ls -la /dev/xvdw /dev/vd* 2>&1; cat /proc/partitions'
ls: cannot access '/dev/vd*': No such file or directory
brw-rw---- 1 root disk 254, 16 Dec  6 09:33 /dev/xvdw
major minor  #blocks  name

   1        0       4096 ram0
   1        1       4096 ram1
   1        2       4096 ram2
   1        3       4096 ram3
   1        4       4096 ram4
   1        5       4096 ram5
   1        6       4096 ram6
   1        7       4096 ram7
   1        8       4096 ram8
   1        9       4096 ram9
   1       10       4096 ram10
   1       11       4096 ram11
   1       12       4096 ram12
   1       13       4096 ram13
   1       14       4096 ram14
   1       15       4096 ram15
 254        0      99328 vda
 254        1      95232 vda1
 254        2       1024 vda2
 254       16    4194304 vdb
[exit=0]

######## (a) runc --mount type=bind,source=/dev/loop3,target=/work
$ sudo docker run --rm --cpus 2 --memory 2g --mount type=bind,source=/dev/loop3,target=/work python:3.12-slim sh -c 'echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---stat; stat -c "%F %t:%T" /work; echo ---lsblk; cat /proc/partitions; echo ---write; echo hi > /work/x 2>&1 && echo write-ok; ls /work 2>&1 | head'
---findmnt
TARGET SOURCE           FSTYPE   OPTIONS
/work  devtmpfs[/loop3] devtmpfs rw,nosuid,noexec,relatime,size=15105392k,nr_inodes=3776348,mode=755,inode64
---mounts
overlay / overlay rw,relatime,lowerdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/665/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/5/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/4/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/3/fs:/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/2/fs,upperdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/666/fs,workdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/666/work,nouserxattr 0 0
devtmpfs /work devtmpfs rw,nosuid,noexec,relatime,size=15105392k,nr_inodes=3776348,mode=755,inode64 0 0
---lsdev
ls: cannot access '/dev/vd*': No such file or directory
---stat
block special file 7:3
---lsblk
major minor  #blocks  name

   7        0      68444 loop0
   7        1     281248 loop1
   7        2      33292 loop2
   7        3    4194304 loop3
   8        0  104857600 sda
   8        1  103807983 sda1
   8       14       4096 sda14
   8       15     108544 sda15
 259        0     934912 sda16
---write
sh: 1: cannot create /work/x: Directory nonexistent
/work
[exit=0]

######## (c) direct-assigned volume
$ ls /opt/kata/bin/kata-ctl /opt/kata/runtime-rs/bin/ ; which kata-ctl kata-runtime
ls: cannot access '/opt/kata/bin/kata-ctl': No such file or directory
/opt/kata/runtime-rs/bin/:
containerd-shim-kata-v2
[exit=1]

$ strings /opt/kata/runtime-rs/bin/containerd-shim-kata-v2 | grep -i -E 'direct-volumes|mountInfo.json|volume-type|directvol' | sort -u | head -20
Skip to scan network from netns due to the none network modelSkip to scan network for empty netnsget entity from netnsopen binary loggerbinary logger did not exit after EOF; terminating itbinary logger ignored SIGTERM; killing itopen stdinpassfdopen stdoutopen stderrmountinfo.json is invalid://stat socket failednum queues parse usize failed.num queues parse u32 failed.generate host-guest shared path failedget vfio device failed.handle neighboursGet mac addr of tapnew network interface pair failed.error creating new NetworkPairerror creating new networkInterfacePairtonic/0.14.6user-agent should be validupdate sandbox cgroups after start vmhypervisor cannot be moved to sandbox cgroupdestroy sandbox cgroupdestroy overhead cgroup
X-kata.dmverity-enabled=trueX-containerd.dmverityfailed to stat dm-verity metadata filefailed to read dm-verity metadata filefailed to parse dm-verity metadata JSONbase64 decodegz decoder failedparse initdatainitdata_annotation is emptydecoding initdata annotation failedroot_hashMissing kernel_verity_params root_hashdata_blocksdata_block_sizehash_block_sizeMissing kernel_verity_params saltInvalid kernel_verity_params data_blocks: must be non-zeroInvalid kernel_verity_params data_block_size: must be non-zeroInvalid kernel_verity_params hash_block_size: must be non-zerodrop-in cfg file can only be a regular file or a symlinkbase cfg file path too shortsrc/libs/kata-types/src/gpt_disk.rskata_types::gpt_disksrc/libs/kata-types/src/rootless.rskata_types::rootlesssrc/libs/kata-types/src/config/mod.rskata_types::configsrc/libs/kata-types/src/annotations/mod.rskata_types::annotationssrc/libs/kata-types/src/config/hypervisor/mod.rskata_types::config::hypervisorsrc/libs/kata-types/src/initdata.rskata_types::initdata/etc/kata-containers/runtime-rs/configuration.toml/usr/share/defaults/kata-containers/runtime-rs/configuration.toml/opt/kata/share/defaults/kata-containers/runtime-rs/configuration.tomlshared-fspod_containerpod_sandboxinternal error: entered unreachable code: splice should not return > 0 bytes on the fallback pathstruct DirectVolumeMountInfostruct NydusExtraOptionsstruct DmVerityInfostruct DirectAssignedVolumestruct ImagePullVolumestruct NydusImageVolumestruct KataVirtualVolumestruct TomlConfigstruct DmVerityMetadatastruct PodLinuxResourcesstruct GuestExtensionImagestruct RootlessUserstruct Factorystruct Hypervisorstruct MemAgentstruct Agentstruct Runtimestruct TokenBucketConfigstruct RateLimiterConfigstruct SharedMountSeekErrorWriteErrorReadErrorInvalidGptSignatureInvalidCRC32ChecksumWritingToWrongLbaInvalidMBRSignatureInvalidPartitionLengthinputCreatingInitializedDiskNotEnoughSpaceOverflowPartitionCountPartitionCountWouldChangePartitionIdAlreadyUsed/run/vc/vm/tem ...[truncated, 3810 chars]
_RINvNtCs7x1JxYRm7tp_4core3ptr9drop_glueINtNtB4_6result6ResultNtNtCsh7KW11Q612o_10kata_types5mount21DirectVolumeMountInfoNtNtCs7Lj0fEED7eF_10serde_json5error5ErrorEEB11_
_RINvNtCs7x1JxYRm7tp_4core3ptr9drop_glueNtNtCsh7KW11Q612o_10kata_types5mount21DirectVolumeMountInfoEBF_
_RNvXs_NtCsaBT7z899MsF_10serde_core2deNtNvXNvNtCsh7KW11Q612o_10kata_types5mounts1_1__NtBG_21DirectVolumeMountInfoNtB4_11Deserialize11deserialize9___VisitorNtB4_8Expected3fmtBI_
both of image and initrd isn't setNo PCIe ports available for VM.Invalid PCIe configuration or no topology available.get vmm master tidrelease the netns pinno-portroot-portfailed to query Pod Resources CDI devicesset up the network before start vminitdata.imageSEV protection requires a path to firmawarereverting to SEV even though SEV-SNP is available as requested by 'sev_snp_guest'SEV-SNP protection requires a path to firmawareconfidential_guest requested by configuration but no supported protection availableconfig.json/dev/uvcreate the factory network after start vmset up factory network after start vmvirtio-blk-pciread host timesync guest timewait for swap taskcheck_mkswapinvalid SETTINGS framegenerate path failedJoinHandle polled after completioninternal error: entered unreachable code: unexpected stagesandboxcopy file to guestget or create volumecopy directory to guestget name of mounted infoupgrade mountmount shared volumeshare fs is unavailablenew share fs rootfsnew multi-layer erofs rootfskata virtual volume failed.await the network creation taskrescan get interfacesapply network to agentnetns poll task joinnetns pollno network interfaces after rescan timeout; networking may rely on hooks onlyblkwrite direct-volume mountInfo.jsonhandle block emptyDir block volume
partition table CRC mismatchvolume-typeblocksizehash_typeno_superblockvolume_typedirect_volumeimage_pullnydus_imagedm_verityhashoffsetcpu_periodcpu_quotacpu_sharesmemory_limit_in_bytesdbg_monitor_socketdata did not match any variant of untagged enum __HugePageTypeDeUntaggedvariant index 0 <= i < 2field index 0 <= i < 4u64 value was too largeinteger number overflowedstruct DirectVolumeMountInfo with 5 elementsstruct NydusExtraOptions with 4 elementsstruct DmVerityInfo with 9 elementsstruct KataVirtualVolume with 8 elementsstruct DmVerityMetadata with 3 elementsstruct GuestExtensionImage with 3 elementsno more values in next_value_seed, internal error in ValueDeserializermap with a single keystring or mapnext_value_seed called before next_key_seedio.kubernetes.cri-o.PodLinuxResourcesextraoption=Failed to read dm-verity salt from superblock, using containerd default salt (32 zero bytes)XDG_RUNTIME_DIR is not set yethypervisor not foundagent.container_pipe_sizeagent.launch_process_timeoutagent.cdh_api_timeoutagent.debug_consoleagent.debug_console_vportagent.visible_cdi_devicesagent.mem_agent_enableagent.mem_agent_memcg_disableagent.mem_agent_memcg_swapagent.mem_agent_memcg_swappiness_maxagent.mem_agent_memcg_period_secsagent.mem_agent_memcg_period_psi_percent_limitagent.mem_agent_memcg_eviction_psi_percent_limitagent.mem_agent_memcg_eviction_run_aging_count_minagent.mem_agent_compact_disableagent.mem_agent_compact_period_secsagent.mem_agent_compact_period_psi_percent_limitagent.mem_agent_compact_psi_percent_limitagent.mem_agent_compact_sec_maxagent.mem_agent_compact_orderagent.mem_agent_compact_thresholdagent.mem_agent_compact_force_timessha256sha384sha512/dev/mshvshared_mount: field 'name' couldn't be empty.shared_mount: field 'src_ctr' couldn't be empty.shared_mount: field 'dst_ctr' couldn't be empty.shared_mount: field 'src_path' couldn't be empty.shared_mount: field 'dst_path' couldn't be empty.^(/[-\w.]+)+/?$
rootfs image has no DOS disk signatureread rootfs GPTinvalid rootfs MBR signatureio.kubernetes.cri-o.ContainerNameio.kubernetes.docker.typeio.kubernetes.cri-o.SandboxIDio.kubernetes.cri.sandbox-idio.kubernetes.sandbox.idVMDK contains no extentsVMDK contains no non-empty extentsVMDK extent sector count overflowfailed to base64 encode KataVirtualVolumemountInfo.jsonfailed to serialize DirectVolumeMountInfo/run/kata-containers/shared/direct-volumesfailed to seek source filefailed to pre-allocate output filefailed to copy file rangeno EROFS layers provided for GPT metadata generationgpt_meta_full.imgfailed to generate full GPT imagegpt_meta_head.imgfailed to extract GPT head metadatafailed to patch primary GPT headercannot create zero-size padding filefailed to pre-allocate padding filefailed to pre-allocate full GPT imagefailed to write Protective MBRfailed to initialize GPT config
[exit=0]

B64 padded=L3Zhci90bXAvZGlzYy1kdi1zcmM= unpadded=L3Zhci90bXAvZGlzYy1kdi1zcmM
$ sudo find /run/kata-containers/shared/direct-volumes -type f -exec sh -c 'echo {}; cat {}; echo' \;
/run/kata-containers/shared/direct-volumes/L3Zhci90bXAvZGlzYy1kdi1zcmM/mountInfo.json
{"volume-type":"block","device":"/dev/loop3","fstype":"ext4","metadata":{},"options":[]}

/run/kata-containers/shared/direct-volumes/L3Zhci90bXAvZGlzYy1kdi1zcmM=/mountInfo.json
{"volume-type":"block","device":"/dev/loop3","fstype":"ext4","metadata":{},"options":[]}

[exit=0]

$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh -v /var/tmp/disc-dv-src:/work python:3.12-slim sh -c 'echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---stat; stat -c "%F %t:%T" /work; echo ---lsblk; cat /proc/partitions; echo ---write; echo hi > /work/x 2>&1 && echo write-ok; ls /work 2>&1 | head'
docker: Error response from daemon: failed to create task for container: failed to create shim task: Others("failed to handle message create container\n\nCaused by:\n    0: handler volumes\n    1: handle direct volume\n    2: new sid \"7e2306e11c45bb56f4e332c1cb7d6bde1e63ad8de14aaeb3dd7918036d7b8dcc\" rawblock volume Mount { destination: \"/work\", typ: Some(\"bind\"), source: Some(\"/var/tmp/disc-dv-src\"), options: Some([\"rbind\", \"rprivate\"]), uid_mappings: None, gid_mappings: None }\n    3: volume type \"block\" is invalid\n\nStack backtrace:\n   0: <anyhow::Error>::msg::<alloc::string::String>\n   1: resource::volume::direct_volume::handle_direct_volume::{closure#0}\n   2: <resource::volume::VolumeResource>::add_volumes::{closure#0}\n   3: <virt_container::container_manager::container::Container>::create::{closure#0}\n   4: <virt_container::container_manager::manager::VirtContainerManager as common::container_manager::ContainerManager>::create_container::{closure#0}::{closure#0}\n   5: <virt_container::container_manager::manager::VirtContainerManager as common::container_manager::ContainerManager>::create_container::{closure#0}\n   6: <runtimes::manager::RuntimeHandlerManager>::handler_task_message::{closure#0}::{closure#0}\n   7: <runtimes::manager::RuntimeHandlerManager>::handler_task_message::{closure#0}\n   8: <service::task_service::TaskService as containerd_shim_protos::shim::shim_ttrpc_async::Task>::create::{closure#0}\n   9: <containerd_shim_protos::shim::shim_ttrpc_async::CreateMethod as ttrpc::asynchronous::utils::MethodHandler>::handler::{closure#0}\n  10: <ttrpc::asynchronous::server::HandlerContext>::handle_request::{closure#0}\n  11: <ttrpc::asynchronous::server::ServerReader as ttrpc::asynchronous::connection::ReaderDelegate>::handle_msg::{closure#0}::{closure#0}\n  12: tokio::runtime::task::raw::poll::<<ttrpc::asynchronous::server::ServerReader as ttrpc::asynchronous::connection::ReaderDelegate>::handle_msg::{closure#0}::{closure#0}, alloc::s ...[truncated, 2756 chars]

Run 'docker run --help' for more information
[exit=125]

$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh --mount type=bind,source=/var/tmp/disc-dv-src,target=/work python:3.12-slim sh -c 'echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---stat; stat -c "%F %t:%T" /work; echo ---lsblk; cat /proc/partitions; echo ---write; echo hi > /work/x 2>&1 && echo write-ok; ls /work 2>&1 | head'
docker: Error response from daemon: failed to create task for container: failed to create shim task: Others("failed to handle message create container\n\nCaused by:\n    0: handler volumes\n    1: handle direct volume\n    2: new sid \"b4ff9a337fe69064f51563d3119662c3a8cc41615908e0867c5fcfd9f5628cc0\" rawblock volume Mount { destination: \"/work\", typ: Some(\"bind\"), source: Some(\"/var/tmp/disc-dv-src\"), options: Some([\"rbind\", \"rprivate\"]), uid_mappings: None, gid_mappings: None }\n    3: volume type \"block\" is invalid\n\nStack backtrace:\n   0: <anyhow::Error>::msg::<alloc::string::String>\n   1: resource::volume::direct_volume::handle_direct_volume::{closure#0}\n   2: <resource::volume::VolumeResource>::add_volumes::{closure#0}\n   3: <virt_container::container_manager::container::Container>::create::{closure#0}\n   4: <virt_container::container_manager::manager::VirtContainerManager as common::container_manager::ContainerManager>::create_container::{closure#0}::{closure#0}\n   5: <virt_container::container_manager::manager::VirtContainerManager as common::container_manager::ContainerManager>::create_container::{closure#0}\n   6: <runtimes::manager::RuntimeHandlerManager>::handler_task_message::{closure#0}::{closure#0}\n   7: <runtimes::manager::RuntimeHandlerManager>::handler_task_message::{closure#0}\n   8: <service::task_service::TaskService as containerd_shim_protos::shim::shim_ttrpc_async::Task>::create::{closure#0}\n   9: <containerd_shim_protos::shim::shim_ttrpc_async::CreateMethod as ttrpc::asynchronous::utils::MethodHandler>::handler::{closure#0}\n  10: <ttrpc::asynchronous::server::HandlerContext>::handle_request::{closure#0}\n  11: <ttrpc::asynchronous::server::ServerReader as ttrpc::asynchronous::connection::ReaderDelegate>::handle_msg::{closure#0}::{closure#0}\n  12: tokio::runtime::task::raw::poll::<<ttrpc::asynchronous::server::ServerReader as ttrpc::asynchronous::connection::ReaderDelegate>::handle_msg::{closure#0}::{closure#0}, alloc::s ...[truncated, 2756 chars]

Run 'docker run --help' for more information
[exit=125]

$ sudo journalctl -u containerd --since '-3 min' --no-pager | grep -i -E 'direct|volume|block|error|warn' | grep -v 'get kata config' | cut -c1-400 | tail -30
Dec 06 09:33:22 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:22.086551495Z" level=warning msg="failed to clean up after shim disconnected" error="fork/exec /usr/local/bin/containerd-shim-kata-v2: no such file or directory" id=a82afed139dafce2ee2b3d05316e311d3e5e01321baa7a26d90a627500c3da9c namespace=moby
Dec 06 09:33:22 sandbox-lab-2 kata[5588]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_t
Dec 06 09:33:22 sandbox-lab-2 kata[5588]: source: virtiofsd [2026-12-06T09:33:22Z WARN  virtiofsd] Use of deprecated option format '-o': Please specify options without it (e.g., '--cache auto' instead of '-o cache=auto')
Dec 06 09:33:22 sandbox-lab-2 kata[5588]: "cloud-hypervisor:   0.052076s: <vmm> WARN:virtio-devices/src/block.rs:838 -- sparse=on requested but backend does not support sparse operations"
Dec 06 09:33:24 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:24.337884883Z" level=error msg="failed to delete task" error="rpc error: code = Unknown desc = Others(\"failed to handle message handler TaskRequest\\n\\nCaused by:\\n    0: do delete\\n    1: failed to find container 8b422e75d9d3bc6c8eff4689cc925b04176f69c7c0543c531f779b309baeb430\\n\\nStack backtrace:\\n   0: <anyhow::Error as
Dec 06 09:33:24 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:24.338154178Z" level=error msg="failed to clean up shim" error="Others(\"failed to handle message handler TaskRequest\\n\\nCaused by:\\n    0: do delete\\n    1: failed to find container 8b422e75d9d3bc6c8eff4689cc925b04176f69c7c0543c531f779b309baeb430\\n\\nStack backtrace:\\n   0: <anyhow::Error as core::convert::From<common::er
Dec 06 09:33:24 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:24.338651320Z" level=error msg="failed to delete dead shim" cmd="/usr/local/bin/containerd-shim-kata-v2 -namespace moby -address /run/containerd/containerd.sock -publish-binary /usr/bin/containerd -id 8b422e75d9d3bc6c8eff4689cc925b04176f69c7c0543c531f779b309baeb430 -bundle /run/containerd/io.containerd.runtime.v2.task/moby/8b422
Dec 06 09:33:24 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:24.338668625Z" level=warning msg="failed to clean up after shim disconnected" error="fork/exec /usr/local/bin/containerd-shim-kata-v2: no such file or directory" id=8b422e75d9d3bc6c8eff4689cc925b04176f69c7c0543c531f779b309baeb430 namespace=moby
Dec 06 09:33:24 sandbox-lab-2 kata[5644]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_t
Dec 06 09:33:24 sandbox-lab-2 kata[5644]: source: virtiofsd [2026-12-06T09:33:24Z WARN  virtiofsd] Use of deprecated option format '-o': Please specify options without it (e.g., '--cache auto' instead of '-o cache=auto')
Dec 06 09:33:24 sandbox-lab-2 kata[5644]: "cloud-hypervisor:   0.052267s: <vmm> WARN:virtio-devices/src/block.rs:838 -- sparse=on requested but backend does not support sparse operations"
Dec 06 09:33:27 sandbox-lab-2 kata[5712]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_t
Dec 06 09:33:27 sandbox-lab-2 kata[5755]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_t
Dec 06 09:33:27 sandbox-lab-2 kata[5755]: source: virtiofsd [2026-12-06T09:33:27Z WARN  virtiofsd] Use of deprecated option format '-o': Please specify options without it (e.g., '--cache auto' instead of '-o cache=auto')
Dec 06 09:33:27 sandbox-lab-2 kata[5755]: "cloud-hypervisor:   0.058164s: <vmm> WARN:virtio-devices/src/block.rs:838 -- sparse=on requested but backend does not support sparse operations"
Dec 06 09:33:30 sandbox-lab-2 kata[5809]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_t
Dec 06 09:33:31 sandbox-lab-2 kata[5985]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_t
Dec 06 09:33:31 sandbox-lab-2 kata[5985]: source: virtiofsd [2026-12-06T09:33:31Z WARN  virtiofsd] Use of deprecated option format '-o': Please specify options without it (e.g., '--cache auto' instead of '-o cache=auto')
Dec 06 09:33:31 sandbox-lab-2 kata[5985]: "cloud-hypervisor:   0.058159s: <vmm> WARN:virtio-devices/src/block.rs:838 -- sparse=on requested but backend does not support sparse operations"
Dec 06 09:33:33 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:33.184667859Z" level=error msg="failed to delete task" error="rpc error: code = Unknown desc = Others(\"failed to handle message handler TaskRequest\\n\\nCaused by:\\n    0: do delete\\n    1: failed to find container 7e2306e11c45bb56f4e332c1cb7d6bde1e63ad8de14aaeb3dd7918036d7b8dcc\\n\\nStack backtrace:\\n   0: <anyhow::Error as
Dec 06 09:33:33 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:33.184878604Z" level=error msg="failed to clean up shim" error="Others(\"failed to handle message handler TaskRequest\\n\\nCaused by:\\n    0: do delete\\n    1: failed to find container 7e2306e11c45bb56f4e332c1cb7d6bde1e63ad8de14aaeb3dd7918036d7b8dcc\\n\\nStack backtrace:\\n   0: <anyhow::Error as core::convert::From<common::er
Dec 06 09:33:33 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:33.185510872Z" level=error msg="failed to delete dead shim" cmd="/usr/local/bin/containerd-shim-kata-v2 -namespace moby -address /run/containerd/containerd.sock -publish-binary /usr/bin/containerd -id 7e2306e11c45bb56f4e332c1cb7d6bde1e63ad8de14aaeb3dd7918036d7b8dcc -bundle /run/containerd/io.containerd.runtime.v2.task/moby/7e230
Dec 06 09:33:33 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:33.185543972Z" level=warning msg="failed to clean up after shim disconnected" error="fork/exec /usr/local/bin/containerd-shim-kata-v2: no such file or directory" id=7e2306e11c45bb56f4e332c1cb7d6bde1e63ad8de14aaeb3dd7918036d7b8dcc namespace=moby
Dec 06 09:33:33 sandbox-lab-2 kata[6037]: get config content TomlConfig { agent: {"kata": Agent { debug: false, log_level: "info", enable_tracing: false, debug_console_enabled: false, visible_cdi_devices: false, server_port: 1024, log_port: 1025, passfd_listener_port: 1027, dial_timeout_ms: 10, reconnect_timeout_ms: 3000, cdh_api_timeout_ms: 50000, request_timeout_ms: 30000, health_check_request_t
Dec 06 09:33:33 sandbox-lab-2 kata[6037]: source: virtiofsd [2026-12-06T09:33:33Z WARN  virtiofsd] Use of deprecated option format '-o': Please specify options without it (e.g., '--cache auto' instead of '-o cache=auto')
Dec 06 09:33:33 sandbox-lab-2 kata[6037]: "cloud-hypervisor:   0.052433s: <vmm> WARN:virtio-devices/src/block.rs:838 -- sparse=on requested but backend does not support sparse operations"
Dec 06 09:33:35 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:35.407180962Z" level=error msg="failed to delete task" error="rpc error: code = Unknown desc = Others(\"failed to handle message handler TaskRequest\\n\\nCaused by:\\n    0: do delete\\n    1: failed to find container b4ff9a337fe69064f51563d3119662c3a8cc41615908e0867c5fcfd9f5628cc0\\n\\nStack backtrace:\\n   0: <anyhow::Error as
Dec 06 09:33:35 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:35.407437828Z" level=error msg="failed to clean up shim" error="Others(\"failed to handle message handler TaskRequest\\n\\nCaused by:\\n    0: do delete\\n    1: failed to find container b4ff9a337fe69064f51563d3119662c3a8cc41615908e0867c5fcfd9f5628cc0\\n\\nStack backtrace:\\n   0: <anyhow::Error as core::convert::From<common::er
Dec 06 09:33:35 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:35.407934714Z" level=error msg="failed to delete dead shim" cmd="/usr/local/bin/containerd-shim-kata-v2 -namespace moby -address /run/containerd/containerd.sock -publish-binary /usr/bin/containerd -id b4ff9a337fe69064f51563d3119662c3a8cc41615908e0867c5fcfd9f5628cc0 -bundle /run/containerd/io.containerd.runtime.v2.task/moby/b4ff9
Dec 06 09:33:35 sandbox-lab-2 containerd[829]: time="2026-12-06T09:33:35.407962650Z" level=warning msg="failed to clean up after shim disconnected" error="fork/exec /usr/local/bin/containerd-shim-kata-v2: no such file or directory" id=b4ff9a337fe69064f51563d3119662c3a8cc41615908e0867c5fcfd9f5628cc0 namespace=moby
[exit=0]

=================== 4b. DAX side-check on kata-qemu runtime-rs ===================
$ grep -n -E '^(shared_fs|virtio_fs_cache|virtio_fs_cache_size|virtio_fs_extra_args|overhead_vcpus|default_vcpus|static_sandbox_resource_mgmt) ' /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-runtime-rs.toml
86:default_vcpus = 1
95:overhead_vcpus = 0.2
177:shared_fs = "virtio-fs"
188:virtio_fs_cache_size = 0
201:virtio_fs_extra_args = ["-o", "announce_submounts"]
216:virtio_fs_cache = "auto"
758:static_sandbox_resource_mgmt = true
[exit=0]

$ diff /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-runtime-rs.toml /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-disc-dax.toml
188c188
< virtio_fs_cache_size = 0
---
> virtio_fs_cache_size = 1024
216c216
< virtio_fs_cache = "auto"
---
> virtio_fs_cache = "always"
[exit=1]

######## kata-qemu
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-qemu alpine:3.20 sh -c 'uname -r; nproc; grep -i virtiofs /proc/mounts; dmesg | grep -i -E "dax|virtiofs"'
6.18.62
3
none / virtiofs rw,nodev,relatime 0 0
kataShared /etc/hostname virtiofs rw,nodev,relatime 0 0
kataShared /etc/hosts virtiofs rw,nodev,relatime 0 0
kataShared /etc/resolv.conf virtiofs rw,nodev,relatime 0 0
[    0.675672] virtiofs virtio3: discovered new tag: kataShared
[    0.679477] virtiofs virtio3: virtio_fs_setup_dax: No cache capability
[exit=0]

######## kata-qemu-disc-dax
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-qemu-disc-dax alpine:3.20 sh -c 'uname -r; nproc; grep -i virtiofs /proc/mounts; dmesg | grep -i -E "dax|virtiofs"'
6.18.62
3
none / virtiofs rw,nodev,relatime 0 0
kataShared /etc/hostname virtiofs rw,nodev,relatime 0 0
kataShared /etc/hosts virtiofs rw,nodev,relatime 0 0
kataShared /etc/resolv.conf virtiofs rw,nodev,relatime 0 0
[    0.713671] virtiofs virtio3: discovered new tag: kataShared
[    0.717517] virtiofs virtio3: virtio_fs_setup_dax: No cache capability
[exit=0]

$ sudo docker run -d --name disc-qdax --cpus 2 --memory 2g --runtime kata-qemu-disc-dax alpine:3.20 sleep 120
54b5f550db59815549af82ca6724f39b2db6bcb1448c98e24914cacc9964912a
[exit=0]

$ ps -eo pid,args | grep -E 'virtiofsd|qemu-system' | grep -v grep | cut -c1-1500
   6567 /opt/kata/libexec/virtiofsd --socket-path /run/kata/54b5f550db59815549af82ca6724f39b2db6bcb1448c98e24914cacc9964912a/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/54b5f550db59815549af82ca6724f39b2db6bcb1448c98e24914cacc9964912a/ro --cache always -o announce_submounts
   6569 /opt/kata/libexec/virtiofsd --socket-path /run/kata/54b5f550db59815549af82ca6724f39b2db6bcb1448c98e24914cacc9964912a/root/virtiofsd.sock --shared-dir /run/kata-containers/shared/sandboxes/54b5f550db59815549af82ca6724f39b2db6bcb1448c98e24914cacc9964912a/ro --cache always -o announce_submounts
   6571 /opt/kata/bin/qemu-system-x86_64 -name sandbox-54b5f550db59815549af82ca6724f39b2db6bcb1448c98e24914cacc9964912a -kernel /opt/kata/share/kata-containers/vmlinux-6.18.62-211 -append reboot=k panic=1 systemd.unit=kata-containers.target systemd.mask=systemd-networkd.service systemd.mask=systemd-networkd.socket root=PARTUUID=98475355-01 rootflags=ro rootfstype=erofs rootwait agent.cdh_api_timeout=50 cgroup_no_v1=all systemd.unified_cgroup_hierarchy=1 selinux=0 console=hvc0 -smp 3 -machine q35,accel=kvm,kernel_irqchip=on,memory-backend=entire-guest-memory-share -cpu host,pmu=off -m 2080M -object memory-backend-file,id=entire-guest-memory-share,mem-path=/dev/shm,size=2080M,share=on,prealloc=off,readonly=off -qmp unix:fd=19,server=on,wait=off -rtc base=utc,clock=host,driftfix=slew -object rng-random,id=rng0,filename=/dev/urandom -device virtio-rng-pci,rng=rng0 -device pci-bridge,bus=pcie.0,id=pci-bridge-0,chassis_nr=1,shpc=off,addr=2,io-reserve=4k,mem-reserve=1m,pref64-reserve=1m -device virtio-scsi-pci,id=scsi0,disable-modern=true -device vhost-vsock-pci,disable-modern=true,vhostfd=20,guest-cid=932437891 -chardev socket,id=virtiofsd-chardev,path=/run/kata/54b5f550db59815549af82ca6724f39b2db6bcb1448c98e24914cacc9964912a/root/virtiofsd.sock -device vhost-user-fs-pci,chardev=virtiofsd-chardev,tag=kataShared,queue-size=1024 -add-fd fd=21,set=1,opaque=kata-block:dev_a0798235cb154147:block-source -blockdev driver=file,node-name=image-dev_a0798235cb154147,filename=/dev/fdset/1,aio=
[exit=0]

=================== CLEANUP ===================
$ losetup -a
/dev/loop1: [2049]:16 (/var/lib/snapd/snaps/google-cloud-cli_525.snap)
/dev/loop2: [2049]:85074 (/var/lib/snapd/snaps/snapd_28332.snap)
/dev/loop0: [2049]:85066 (/var/lib/snapd/snaps/core24_2307.snap)
[end losetup -a]
$ ls /run/kata-containers/shared/direct-volumes
total 0
drwxr-xr-x 2 root root 40 Dec  6 09:33 .
drwxr-xr-x 4 root root 80 Dec  6 09:33 ..
$ cat /etc/docker/daemon.json
{
  "runtimes": {
    "runsc":     { "path": "/usr/bin/runsc" },
    "runsc-kvm": { "path": "/usr/bin/runsc", "runtimeArgs": ["--platform=kvm"] },
    "kata-clh":  { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-clh-runtime-rs.toml"} },
    "kata-qemu": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-runtime-rs.toml"} },
    "kata-dragonball": { "runtimeType": "io.containerd.kata.v2", "options": {"ConfigPath": "/opt/kata/share/defaults/kata-containers/runtime-rs/configuration-dragonball.toml"} }
  }
}
$ docker info runtimes
['io.containerd.runc.v2', 'kata-clh', 'kata-dragonball', 'kata-qemu', 'runc', 'runsc', 'runsc-kvm']
$ ls /opt/kata/share/defaults/kata-containers/runtime-rs | grep disc
```

## Script d6.sh (first version): direct volume attempt 2, volume-type=directvol, UNPADDED base64url dir only -> not detected, falls back to virtiofs

```bash
#!/bin/bash
# Retry Kata direct-assigned volume, volume-type "directvol", PADDED base64url dir name (manual equivalent of kata-ctl direct-volume add).
set +e
IMG=/var/tmp/disc-blk.img; DVROOT=/run/kata-containers/shared/direct-volumes; SRC=/var/tmp/disc-dv-src; LOOP=""; B64N=""
run(){ echo "\$ $*"; timeout 180 bash -c "$*" 2>&1 | cut -c1-1500; echo "[exit=${PIPESTATUS[0]}]"; echo; }
cleanup(){ echo "=================== CLEANUP ==================="
  sudo docker rm -f $(sudo docker ps -aq --filter name=disc-) >/dev/null 2>&1
  [ -n "$LOOP" ] && sudo losetup -d $LOOP; sudo rm -f $IMG; sudo rm -rf $SRC; [ -n "$B64N" ] && sudo rm -rf "$DVROOT/$B64N"
  echo "\$ losetup -a"; sudo losetup -a; echo "[end]"; echo "\$ ls -la $DVROOT"; sudo ls -la $DVROOT; ls -la $IMG 2>&1; }
trap cleanup EXIT
echo "\$ who"; who; echo "\$ docker ps"; sudo docker ps
[ -n "$(sudo docker ps -q)" ] && { echo "CONTAINERS RUNNING - abort"; exit 1; }
sudo truncate -s 4G $IMG; LOOP=$(sudo losetup --find --show $IMG); echo "LOOP=$LOOP"; sudo mkfs.ext4 -q -F $LOOP; sudo blkid $LOOP
sudo mkdir -p $SRC
B64N=$(python3 -c 'import base64,sys;print(base64.urlsafe_b64encode(sys.argv[1].encode()).decode())' $SRC)
sudo mkdir -p "$DVROOT/$B64N"
echo "{\"volume-type\":\"directvol\",\"device\":\"$LOOP\",\"fstype\":\"ext4\",\"metadata\":{},\"options\":[]}" | sudo tee "$DVROOT/$B64N/mountInfo.json"
CHK='echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---partitions; grep vd /proc/partitions; echo ---write; echo hi > /work/x && echo write-ok; ls -la /work; id; cat /proc/self/status | grep CapEff'
R="--cpus 2 --memory 2g"
run "sudo docker run --rm $R --runtime kata-clh -v $SRC:/work python:3.12-slim sh -c '$CHK'"
run "sudo docker run --rm $R --runtime kata-clh --mount type=bind,source=$SRC,target=/work python:3.12-slim sh -c 'findmnt -T /work; grep work /proc/mounts'"
echo "######## host-side: loop device content after guest write (mount ro on host)"
sudo mkdir -p /mnt/disc-chk; run "sudo mount -o ro $LOOP /mnt/disc-chk && ls -la /mnt/disc-chk && cat /mnt/disc-chk/x; sudo umount /mnt/disc-chk"; sudo rmdir /mnt/disc-chk
echo "######## runc with same -v (direct-volume metadata is Kata-only; runc sees host dir)"
run "sudo docker run --rm $R -v $SRC:/work python:3.12-slim sh -c 'findmnt -T /work'"
echo "######## default runsc with same -v"
run "sudo docker run --rm $R --runtime runsc -v $SRC:/work python:3.12-slim sh -c 'cat /proc/mounts | grep work'"
```

```text
Using private SSH key [<redacted>] to log in.
$ who
$ docker ps
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
LOOP=/dev/loop3
/dev/loop3: UUID="25ccbf11-0bf7-4a79-baf7-d4451c0e11bd" BLOCK_SIZE="4096" TYPE="ext4"
{"volume-type":"directvol","device":"/dev/loop3","fstype":"ext4","metadata":{},"options":[]}
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh -v /var/tmp/disc-dv-src:/work python:3.12-slim sh -c 'echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---partitions; grep vd /proc/partitions; echo ---write; echo hi > /work/x && echo write-ok; ls -la /work; id; cat /proc/self/status | grep CapEff'
---findmnt
TARGET SOURCE FSTYPE   OPTIONS
/work  none   virtiofs rw,nodev,relatime
---mounts
none /work virtiofs rw,nodev,relatime 0 0
---lsdev
ls: cannot access '/dev/vd*': No such file or directory
---partitions
 254        0      99328 vda
 254        1      95232 vda1
 254        2       1024 vda2
---write
write-ok
total 12
drwxr-xr-x 2 root root 4096 Dec  6  2026 .
drwxr-xr-x 1 root root 4096 Dec  6 09:35 ..
-rw-r--r-- 1 root root    3 Dec  6  2026 x
uid=0(root) gid=0(root) groups=0(root)
CapEff:	00000000a80425fb
[exit=0]

$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh --mount type=bind,source=/var/tmp/disc-dv-src,target=/work python:3.12-slim sh -c 'findmnt -T /work; grep work /proc/mounts'
TARGET SOURCE FSTYPE   OPTIONS
/work  none   virtiofs rw,nodev,relatime
none /work virtiofs rw,nodev,relatime 0 0
[exit=0]

######## host-side: loop device content after guest write (mount ro on host)
$ sudo mount -o ro /dev/loop3 /mnt/disc-chk && ls -la /mnt/disc-chk && cat /mnt/disc-chk/x; sudo umount /mnt/disc-chk
total 24
drwxr-xr-x 3 root root  4096 Dec  6 09:35 .
drwxr-xr-x 3 root root  4096 Dec  6 09:35 ..
drwx------ 2 root root 16384 Dec  6 09:35 lost+found
cat: /mnt/disc-chk/x: No such file or directory
[exit=0]

######## runc with same -v (direct-volume metadata is Kata-only; runc sees host dir)
$ sudo docker run --rm --cpus 2 --memory 2g -v /var/tmp/disc-dv-src:/work python:3.12-slim sh -c 'findmnt -T /work'
TARGET SOURCE                          FSTYPE OPTIONS
/work  /dev/root[/var/tmp/disc-dv-src] ext4   rw,relatime,discard,errors=remount-ro,commit=30
[exit=0]

######## default runsc with same -v
$ sudo docker run --rm --cpus 2 --memory 2g --runtime runsc -v /var/tmp/disc-dv-src:/work python:3.12-slim sh -c 'cat /proc/mounts | grep work'
none /work 9p rw,trans=fd,rfdno=6,wfdno=6,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
[exit=0]

=================== CLEANUP ===================
$ losetup -a
/dev/loop1: [2049]:16 (/var/lib/snapd/snaps/google-cloud-cli_525.snap)
/dev/loop2: [2049]:85074 (/var/lib/snapd/snaps/snapd_28332.snap)
/dev/loop0: [2049]:85066 (/var/lib/snapd/snaps/core24_2307.snap)
[end]
$ ls -la /run/kata-containers/shared/direct-volumes
total 0
drwxr-xr-x 2 root root 40 Dec  6 09:35 .
drwxr-xr-x 4 root root 80 Dec  6 09:33 ..
ls: cannot access '/var/tmp/disc-blk.img': No such file or directory
```

## Script d6b.sh (= d6.sh with padded base64url dir): direct volume attempt 3 -> works

(d6b.sh is d6.sh with `.decode().rstrip("=")` replaced by `.decode()`; the d6.sh listed above is already the padded version since the local file was edited in place; the first d6 run used rstrip.)

```text
Using private SSH key [<redacted>] to log in.
$ who
$ docker ps
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
LOOP=/dev/loop3
/dev/loop3: UUID="b04b991e-d697-485e-8546-129178aad821" BLOCK_SIZE="4096" TYPE="ext4"
{"volume-type":"directvol","device":"/dev/loop3","fstype":"ext4","metadata":{},"options":[]}
$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh -v /var/tmp/disc-dv-src:/work python:3.12-slim sh -c 'echo ---findmnt; findmnt -T /work; echo ---mounts; grep work /proc/mounts; echo ---lsdev; ls -la /dev/vd* 2>&1; echo ---partitions; grep vd /proc/partitions; echo ---write; echo hi > /work/x && echo write-ok; ls -la /work; id; cat /proc/self/status | grep CapEff'
---findmnt
TARGET SOURCE   FSTYPE OPTIONS
/work  /dev/vdb ext4   rw,relatime
---mounts
/dev/vdb /work ext4 rw,relatime 0 0
---lsdev
ls: cannot access '/dev/vd*': No such file or directory
---partitions
 254        0      99328 vda
 254        1      95232 vda1
 254        2       1024 vda2
 254       16    4194304 vdb
---write
write-ok
total 28
drwxr-xr-x 3 root root  4096 Dec  6 09:36 .
drwxr-xr-x 1 root root  4096 Dec  6 09:36 ..
drwx------ 2 root root 16384 Dec  6 09:36 lost+found
-rw-r--r-- 1 root root     3 Dec  6 09:36 x
uid=0(root) gid=0(root) groups=0(root)
CapEff:	00000000a80425fb
[exit=0]

$ sudo docker run --rm --cpus 2 --memory 2g --runtime kata-clh --mount type=bind,source=/var/tmp/disc-dv-src,target=/work python:3.12-slim sh -c 'findmnt -T /work; grep work /proc/mounts'
TARGET SOURCE   FSTYPE OPTIONS
/work  /dev/vdb ext4   rw,relatime
/dev/vdb /work ext4 rw,relatime 0 0
[exit=0]

######## host-side: loop device content after guest write (mount ro on host)
$ sudo mount -o ro /dev/loop3 /mnt/disc-chk && ls -la /mnt/disc-chk && cat /mnt/disc-chk/x; sudo umount /mnt/disc-chk
total 28
drwxr-xr-x 3 root root  4096 Dec  6 09:36 .
drwxr-xr-x 3 root root  4096 Dec  6 09:36 ..
drwx------ 2 root root 16384 Dec  6 09:36 lost+found
-rw-r--r-- 1 root root     3 Dec  6 09:36 x
hi
[exit=0]

######## runc with same -v (direct-volume metadata is Kata-only; runc sees host dir)
$ sudo docker run --rm --cpus 2 --memory 2g -v /var/tmp/disc-dv-src:/work python:3.12-slim sh -c 'findmnt -T /work'
TARGET SOURCE                          FSTYPE OPTIONS
/work  /dev/root[/var/tmp/disc-dv-src] ext4   rw,relatime,discard,errors=remount-ro,commit=30
[exit=0]

######## default runsc with same -v
$ sudo docker run --rm --cpus 2 --memory 2g --runtime runsc -v /var/tmp/disc-dv-src:/work python:3.12-slim sh -c 'cat /proc/mounts | grep work'
none /work 9p rw,trans=fd,rfdno=6,wfdno=6,aname=/,dfltuid=4294967294,dfltgid=4294967294,dcache=1000,cache=remote_revalidating,disable_fifo_open,directfs 0 0
[exit=0]

=================== CLEANUP ===================
$ losetup -a
/dev/loop1: [2049]:16 (/var/lib/snapd/snaps/google-cloud-cli_525.snap)
/dev/loop2: [2049]:85074 (/var/lib/snapd/snaps/snapd_28332.snap)
/dev/loop0: [2049]:85066 (/var/lib/snapd/snaps/core24_2307.snap)
[end]
$ ls -la /run/kata-containers/shared/direct-volumes
total 0
drwxr-xr-x 2 root root 40 Dec  6 09:36 .
drwxr-xr-x 4 root root 80 Dec  6 09:33 ..
ls: cannot access '/var/tmp/disc-blk.img': No such file or directory
```

## Final state verification

```text
Using private SSH key [<redacted>] to log in.
Sun Dec  6 09:36:37 UTC 2026
CONTAINER ID   IMAGE              COMMAND                  CREATED        STATUS                    PORTS     NAMES
b1da7649f68b   alpine:3.20        "cat /host/root/HOST…"   16 hours ago   Exited (0) 16 hours ago             dazzling_ellis
1341401edc5b   alpine:3.20        "cat /host/root/HOST…"   16 hours ago   Exited (0) 16 hours ago             lucid_meitner
09f772c9bca0   alpine:3.20        "cat /host/root/HOST…"   16 hours ago   Created                             stoic_ritchie
e0365c8abd58   alpine:3.20        "cat /host/root/HOST…"   16 hours ago   Exited (0) 16 hours ago             tender_goldwasser
ac1669fb2fbc   sandbench:latest   "sleep 300"              37 hours ago   Created                             flamboyant_galileo
b6c19c135ad1   7d23d27dd333       "sleep infinity"         6 days ago     Created                             wizardly_hoover
f3b3ec93df96   7d23d27dd333       "sleep infinity"         6 days ago     Created                             sad_rhodes
/dev/loop1: [2049]:16 (/var/lib/snapd/snaps/google-cloud-cli_525.snap)
/dev/loop2: [2049]:85074 (/var/lib/snapd/snaps/snapd_28332.snap)
/dev/loop0: [2049]:85066 (/var/lib/snapd/snaps/core24_2307.snap)
daemon.json-identical-to-backup
['io.containerd.runc.v2', 'kata-clh', 'kata-dragonball', 'kata-qemu', 'runc', 'runsc', 'runsc-kvm']
ls: cannot access '/etc/kata-containers': No such file or directory
0
```

