// Syscall / kernel-path microbenchmark. Prints one JSON object.
// Each test isolates a kernel path that sandboxes intercept differently:
//   getpid      - minimal syscall round trip (seccomp/Sentry/VM-exit cost)
//   open_close  - VFS path walk + fd table
//   stat        - path lookup only
//   read_4k     - data copy from /dev/zero
//   pipe_pingpong - IPC + scheduler wakeups between two processes
//   fork_wait   - process creation (agents spawn shells constantly)
//   mmap_touch  - page-fault handling (1 MiB mapping, every page touched)
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return ts.tv_sec * 1e9 + ts.tv_nsec;
}

#define BENCH(name, iters, body)                                   \
  do {                                                             \
    double t0 = now_ns();                                          \
    for (long i = 0; i < (iters); i++) { body; }                   \
    double ns = (now_ns() - t0) / (iters);                         \
    printf("%s\"%s\": %.1f", first ? "" : ", ", name, ns);         \
    first = 0;                                                     \
  } while (0)

int main(int argc, char **argv) {
  double scale = argc > 1 ? atof(argv[1]) : 1.0;  // shrink for slow runtimes
  int first = 1;
  char buf[4096];
  const char *path = "/etc/hostname";
  int zero = open("/dev/zero", O_RDONLY);
  int p1[2], p2[2];
  pipe(p1); pipe(p2);

  printf("{");
  BENCH("getpid_ns", (long)(1000000 * scale), syscall(SYS_getpid));
  BENCH("open_close_ns", (long)(100000 * scale), { int fd = open(path, O_RDONLY); close(fd); });
  struct stat st;
  BENCH("stat_ns", (long)(100000 * scale), stat(path, &st));
  BENCH("read_4k_ns", (long)(200000 * scale), read(zero, buf, sizeof buf));

  pid_t child = fork();
  if (child == 0) {
    char c;
    close(p1[1]);  // otherwise the child holds its own write end and never sees EOF
    while (read(p1[0], &c, 1) == 1) write(p2[1], &c, 1);
    _exit(0);
  }
  BENCH("pipe_pingpong_ns", (long)(20000 * scale), { char c = 'x'; write(p1[1], &c, 1); read(p2[0], &c, 1); });
  close(p1[1]);
  waitpid(child, NULL, 0);

  BENCH("fork_wait_ns", (long)(2000 * scale), {
    pid_t p = fork();
    if (p == 0) _exit(0);
    waitpid(p, NULL, 0);
  });
  long page = sysconf(_SC_PAGESIZE);
  BENCH("mmap_touch_1MiB_ns", (long)(2000 * scale), {
    char *m = mmap(NULL, 1 << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    for (long off = 0; off < (1 << 20); off += page) m[off] = 1;
    munmap(m, 1 << 20);
  });
  printf("}\n");
  return 0;
}
