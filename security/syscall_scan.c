// Defensive attack-surface probe: which syscall numbers reach an implementation?
// Every syscall is invoked with deliberately invalid arguments (all -1 / NULL)
// so nothing meaningful executes; we only classify the errno:
//   ENOSYS -> not implemented / filtered to ENOSYS (gVisor unimplemented, seccomp)
//   EPERM  -> blocked by policy (Docker seccomp default returns EPERM)
//   other  -> reachable: the kernel (host, Sentry, or guest) parsed the call.
// Dangerous-by-nature numbers (exit, reboot, kill-family, fork-family, pause,
// blocking waits, and anything that could stall the probe) are skipped.
#define _GNU_SOURCE
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static int skip(long n) {
  switch (n) {
    case SYS_exit: case SYS_exit_group: case SYS_reboot: case SYS_kill:
    case SYS_tkill: case SYS_tgkill: case SYS_fork: case SYS_vfork:
    case SYS_clone: case SYS_clone3: case SYS_pause: case SYS_rt_sigsuspend:
    case SYS_rt_sigreturn: case SYS_execve: case SYS_execveat:
    case SYS_vhangup: case SYS_munmap: case SYS_mremap: case SYS_brk:
    case SYS_set_tid_address: case SYS_set_robust_list: case SYS_rseq:
    case SYS_sched_yield: case SYS_nanosleep: case SYS_clock_nanosleep:
    case SYS_select: case SYS_pselect6: case SYS_poll: case SYS_ppoll:
    case SYS_epoll_wait: case SYS_epoll_pwait: case SYS_epoll_pwait2:
    case SYS_wait4: case SYS_waitid: case SYS_futex: case SYS_rt_sigtimedwait:
    case SYS_io_getevents: case SYS_io_pgetevents: case SYS_msgrcv: case SYS_semtimedop:
    case SYS_semop: case SYS_accept: case SYS_accept4: case SYS_recvfrom: case SYS_recvmsg:
    case SYS_recvmmsg: case SYS_read: case SYS_readv: case SYS_pread64: case SYS_preadv:
    case SYS_preadv2: case SYS_close_range: case SYS_close: case SYS_seccomp:
    case SYS_prctl: case SYS_arch_prctl: case SYS_setsid: case SYS_setpgid:
    case SYS_alarm: case SYS_setitimer:
    case 335: case 336:  // uretprobe/uprobe: SIGILL by design outside a probe trampoline
      return 1;
  }
  return 0;
}

int main(void) {
  int reachable = 0, enosys = 0, eperm = 0, skipped = 0;
  printf("{\"per_syscall\": {");
  int first = 1;
  for (long n = 0; n < 460; n++) {
    if (skip(n)) { skipped++; continue; }
    errno = 0;
    long r = syscall(n, -1L, -1L, -1L, -1L, -1L, -1L);
    int e = r == -1 ? errno : 0;
    const char *cls = e == ENOSYS ? "ENOSYS" : e == EPERM ? "EPERM" : "reachable";
    if (e == ENOSYS) enosys++; else if (e == EPERM) eperm++; else reachable++;
    printf("%s\"%ld\": \"%s\"", first ? "" : ", ", n, cls);
    first = 0;
  }
  printf("}, \"reachable\": %d, \"enosys\": %d, \"eperm\": %d, \"skipped\": %d}\n",
         reachable, enosys, eperm, skipped);
  return 0;
}
