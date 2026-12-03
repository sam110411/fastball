// macOS (Darwin ARM64) implementation of platform.h, derived from linux.c.
#include <copyfile.h>
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <execinfo.h>
#include <fcntl.h>
#include <libproc.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <mach/arm/thread_status.h>
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <mach/mach_vm.h>
#include <os/os_sync_wait_on_address.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <sys/ucontext.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include <SDL3/SDL_clipboard.h>
#include <SDL3/SDL_init.h>
#include <SDL3/SDL_messagebox.h>

#include "platform.h"

extern char **environ;

static int g_argc;
static char **g_argv;
static uint64_t g_proc_start_ns;

void plat_set_args(int argc, char **argv) {
    g_argc = argc;
    g_argv = argv;
    if (!g_proc_start_ns) g_proc_start_ns = plat_now_ns();
}

// ---- threads

struct PlatThread {
    pthread_t t;
    PlatThreadFn fn;
    void *arg;
    volatile uint32_t tid;
    char name[16];
};

static void alt_stack(void) {
    stack_t cur;
    if (!sigaltstack(NULL, &cur) && !(cur.ss_flags & SS_DISABLE)) return;
    size_t size = 64 << 10;
    void *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (p == MAP_FAILED) return;
    stack_t ss = {.ss_sp = p, .ss_size = size};
    sigaltstack(&ss, NULL);
}

static void *thread_main(void *p) {
    PlatThread *t = p;
    alt_stack();
    uint64_t tid = 0;
    pthread_threadid_np(NULL, &tid);
    __atomic_store_n(&t->tid, (uint32_t)tid, __ATOMIC_RELEASE);
    if (t->name[0]) pthread_setname_np(t->name);
    t->fn(t->arg);
    return NULL;
}

PlatThread *plat_thread_new(PlatThreadFn fn, void *arg, const char *name) {
    return plat_thread_new_ex(fn, arg, name, 0);
}

PlatThread *plat_thread_new_ex(PlatThreadFn fn, void *arg, const char *name, size_t stack) {
    PlatThread *t = calloc(1, sizeof *t);
    if (!t) return NULL;
    t->fn = fn;
    t->arg = arg;
    if (name) snprintf(t->name, sizeof t->name, "%s", name);
    pthread_attr_t a;
    pthread_attr_init(&a);
    pthread_attr_setstacksize(&a, stack ? stack : PLAT_STACK_DEFAULT);
    int e = pthread_create(&t->t, &a, thread_main, t);
    pthread_attr_destroy(&a);
    if (e) { free(t); return NULL; }
    return t;
}

int plat_cpu_cores(uint64_t *all, uint64_t *first) {
    uint32_t n = plat_cpu_count();
    uint64_t mask = n >= 64 ? ~0ull : ((1ull << n) - 1);
    *all = mask;
    *first = mask;
    return (int)n;
}

int plat_process_affinity(uint64_t mask) {
    (void)mask;
    return 1;
}

uint64_t plat_thread_cpu_ns(uint32_t tid) {
    if (tid != plat_thread_id()) return 0;
    thread_basic_info_data_t info;
    mach_msg_type_number_t cnt = THREAD_BASIC_INFO_COUNT;
    if (thread_info(mach_thread_self(), THREAD_BASIC_INFO, (thread_info_t)&info, &cnt) != KERN_SUCCESS) return 0;
    uint64_t us = (uint64_t)info.user_time.seconds * 1000000ull + info.user_time.microseconds +
                  (uint64_t)info.system_time.seconds * 1000000ull + info.system_time.microseconds;
    return us * 1000ull;
}

// ---- thread interruption (SIGUSR2 handshake)

enum { INTR_IDLE, INTR_REQ, INTR_STOPPED, INTR_GO };
#define INTR_WAIT_NS 200000u

struct PlatIntr {
    pthread_t pt;
    volatile int32_t state;
    uint64_t rip, rsp, to;
};

static __thread PlatIntr *intr_me;
static int intr_sig;

static void intr_handler(int sig, siginfo_t *si, void *uc) {
    (void)sig, (void)si;
    PlatIntr *t = intr_me;
    ucontext_t *u = (ucontext_t *)uc;
    if (!t) return;
    t->rip = (uint64_t)arm_thread_state64_get_pc(u->uc_mcontext->__ss);
    t->rsp = (uint64_t)arm_thread_state64_get_sp(u->uc_mcontext->__ss);
    int32_t req = INTR_REQ;
    if (!__atomic_compare_exchange_n(&t->state, &req, INTR_STOPPED, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) return;
    while (__atomic_load_n(&t->state, __ATOMIC_ACQUIRE) != INTR_GO) plat_pause();
    if (t->to) arm_thread_state64_set_pc_fptr(u->uc_mcontext->__ss, (void *)(uintptr_t)t->to);
    __atomic_store_n(&t->state, INTR_IDLE, __ATOMIC_RELEASE);
}

PlatIntr *plat_intr_self(void) {
    static PlatMutex install = PLAT_MUTEX_INIT;
    if (!__atomic_load_n(&intr_sig, __ATOMIC_ACQUIRE)) {
        plat_mutex_lock(&install);
        if (!intr_sig) {
            int sig = SIGUSR2;
            struct sigaction sa = {.sa_sigaction = intr_handler, .sa_flags = SA_SIGINFO | SA_RESTART | SA_ONSTACK};
            sigemptyset(&sa.sa_mask);
            if (!sigaction(sig, &sa, NULL)) __atomic_store_n(&intr_sig, sig, __ATOMIC_RELEASE);
        }
        plat_mutex_unlock(&install);
    }
    if (!intr_sig) return NULL;
    PlatIntr *t = calloc(1, sizeof *t);
    if (!t) return NULL;
    t->pt = pthread_self();
    intr_me = t;
    return t;
}

void plat_intr_free(PlatIntr *t) {
    if (!t) return;
    if (intr_me == t) intr_me = NULL;
    free(t);
}

int plat_intr_stop(PlatIntr *t, uint64_t *rip, uint64_t *rsp) {
    int32_t idle = INTR_IDLE;
    if (!__atomic_compare_exchange_n(&t->state, &idle, INTR_REQ, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) return 0;
    if (pthread_kill(t->pt, intr_sig)) {
        __atomic_store_n(&t->state, INTR_IDLE, __ATOMIC_RELEASE);
        return 0;
    }
    uint64_t end = plat_now_ns() + INTR_WAIT_NS;
    while (__atomic_load_n(&t->state, __ATOMIC_ACQUIRE) != INTR_STOPPED) {
        if (plat_now_ns() < end) {
            plat_pause();
            continue;
        }
        int32_t req = INTR_REQ;
        if (__atomic_compare_exchange_n(&t->state, &req, INTR_IDLE, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) return 0;
    }
    *rip = t->rip;
    *rsp = t->rsp;
    return 1;
}

int plat_intr_resume(PlatIntr *t, uint64_t to) {
    t->to = to;
    __atomic_store_n(&t->state, INTR_GO, __ATOMIC_RELEASE);
    return 1;
}

// ---- fibers (ARM64 Mach-O)

struct PlatFiber {
    void *sp;
    void *stack;
    size_t size;
};

void plat_fiber_swap(void **save, void *load);
void plat_fiber_entry(void);
__asm__(".text\n"
        ".globl _plat_fiber_swap\n"
        ".p2align 2\n"
        "_plat_fiber_swap:\n"
        "    sub sp, sp, #176\n"
        "    stp x19, x20, [sp, #0]\n"
        "    stp x21, x22, [sp, #16]\n"
        "    stp x23, x24, [sp, #32]\n"
        "    stp x25, x26, [sp, #48]\n"
        "    stp x27, x28, [sp, #64]\n"
        "    stp x29, x30, [sp, #80]\n"
        "    stp d8,  d9,  [sp, #96]\n"
        "    stp d10, d11, [sp, #112]\n"
        "    stp d12, d13, [sp, #128]\n"
        "    stp d14, d15, [sp, #144]\n"
        "    mrs x9, fpcr\n"
        "    str x9, [sp, #160]\n"
        "    mov x9, sp\n"
        "    str x9, [x0]\n"
        "    mov sp, x1\n"
        "    ldr x9, [sp, #160]\n"
        "    msr fpcr, x9\n"
        "    ldp d14, d15, [sp, #144]\n"
        "    ldp d12, d13, [sp, #128]\n"
        "    ldp d10, d11, [sp, #112]\n"
        "    ldp d8,  d9,  [sp, #96]\n"
        "    ldp x29, x30, [sp, #80]\n"
        "    ldp x27, x28, [sp, #64]\n"
        "    ldp x25, x26, [sp, #48]\n"
        "    ldp x23, x24, [sp, #32]\n"
        "    ldp x21, x22, [sp, #16]\n"
        "    ldp x19, x20, [sp, #0]\n"
        "    add sp, sp, #176\n"
        "    ret\n"
        ".globl _plat_fiber_entry\n"
        ".p2align 2\n"
        "_plat_fiber_entry:\n"
        "    mov x0, x20\n"
        "    blr x19\n"
        "    brk #0\n");

static __thread PlatFiber *fiber_cur;
static __thread PlatFiber fiber_own;

PlatFiber *plat_fiber_self(void) {
    fiber_own = (PlatFiber){0};
    fiber_cur = &fiber_own;
    return &fiber_own;
}

void plat_fiber_unself(void) { fiber_cur = NULL; }

PlatFiber *plat_fiber_new(size_t stack, void (*fn)(void *arg), void *arg) {
    PlatFiber *f = calloc(1, sizeof *f);
    if (!f) return NULL;
    size_t hpg = 16384;
    stack = (stack + hpg - 1) & ~(hpg - 1);
    void *m = mmap(NULL, stack, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (m == MAP_FAILED) { free(f); return NULL; }
    mprotect(m, hpg, PROT_NONE);
    f->stack = m, f->size = stack;
    uint64_t *top = (uint64_t *)(((uintptr_t)m + stack) & ~(uintptr_t)15);
    uint64_t *sp = top - 22;   // 176 bytes = 22 uint64_ts
    memset(sp, 0, 176);
    sp[0] = (uint64_t)(uintptr_t)fn;    // x19
    sp[1] = (uint64_t)(uintptr_t)arg;   // x20
    sp[11] = (uint64_t)(uintptr_t)plat_fiber_entry; // x30 (lr)
    f->sp = sp;
    return f;
}

void plat_fiber_switch(PlatFiber *to) {
    PlatFiber *from = fiber_cur;
    fiber_cur = to;
    plat_fiber_swap(&from->sp, to->sp);
}

void plat_fiber_free(PlatFiber *f) {
    if (!f) return;
    if (f->stack) munmap(f->stack, f->size);
    free(f);
}

int plat_thread_spawn(PlatThreadFn fn, void *arg, const char *name, size_t stack) {
    PlatThread *t = plat_thread_new_ex(fn, arg, name, stack);
    if (!t) return 0;
    plat_thread_detach(t);
    return 1;
}

void plat_thread_join(PlatThread *t) {
    pthread_join(t->t, NULL);
    free(t);
}

int plat_thread_join_ns(PlatThread *t, uint64_t ns) {
    uint64_t end = plat_now_ns() + ns;
    while (plat_now_ns() < end) {
        if (pthread_kill(t->t, 0) == ESRCH) {
            pthread_join(t->t, NULL);
            free(t);
            return 1;
        }
        plat_sleep_ms(1);
    }
    return 0;
}

void plat_thread_detach(PlatThread *t) {
    pthread_detach(t->t);
}

uint64_t plat_thread_affinity(PlatThread *t, uint64_t mask) {
    (void)t;
    return mask;
}

uint32_t plat_cpu_count(void) {
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    return n > 0 ? (uint32_t)n : 1;
}

uint32_t plat_cpu_usable(void) { return plat_cpu_count(); }

void plat_thread_priority(int prio) { (void)prio; }
void plat_thread_set_priority(PlatThread *t, int prio) { (void)t, (void)prio; }
int plat_thread_priority_get(void) { return 0; }
void plat_yield(void) { sched_yield(); }

// ---- time

uint64_t plat_now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_UPTIME_RAW, &t);
    return (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
}

uint64_t plat_counter(void) { return plat_now_ns(); }
uint64_t plat_counter_hz(void) { return 1000000000ull; }
void plat_timer_1ms(void) {}

void plat_sleep_ns(uint64_t ns) {
    struct timespec req = {(time_t)(ns / 1000000000ull), (long)(ns % 1000000000ull)}, rem;
    while (nanosleep(&req, &rem) == -1 && errno == EINTR) req = rem;
}

void plat_wait_ns(uint64_t ns) { plat_sleep_ns(ns); }
void plat_sleep_ms(uint32_t ms) { plat_sleep_ns((uint64_t)ms * 1000000ull); }

// ---- locks and condition variables (os_sync_wait_on_address)

#define LK_W 0x80000000u
#define LK_S 0x40000000u
#define LK_R 0x3fffffffu
#define LK_SPINS 64

static inline volatile uint32_t *lk(PlatMutex *m) { return (volatile uint32_t *)&m->p; }

static void lk_sleep(volatile uint32_t *w, uint32_t s) {
    if (!(s & LK_S) && !__atomic_compare_exchange_n(w, &s, s | LK_S, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) return;
    os_sync_wait_on_address((void *)w, s | LK_S, 4, OS_SYNC_WAIT_ON_ADDRESS_NONE);
}

static void lk_wake(volatile uint32_t *w) {
    __atomic_fetch_and(w, ~LK_S, __ATOMIC_RELAXED);
    os_sync_wake_by_address_all((void *)w, 4, OS_SYNC_WAKE_BY_ADDRESS_NONE);
}

void plat_mutex_init(PlatMutex *m) { m->p = 0; }

int plat_mutex_trylock(PlatMutex *m) {
    volatile uint32_t *w = lk(m);
    uint32_t s = __atomic_load_n(w, __ATOMIC_RELAXED);
    while (!(s & (LK_W | LK_R)))
        if (__atomic_compare_exchange_n(w, &s, s | LK_W, 1, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) return 1;
    return 0;
}

void plat_mutex_lock(PlatMutex *m) {
    volatile uint32_t *w = lk(m);
    for (int spin = 0;; spin++) {
        uint32_t s = __atomic_load_n(w, __ATOMIC_RELAXED);
        if (!(s & (LK_W | LK_R))) {
            if (__atomic_compare_exchange_n(w, &s, s | LK_W, 1, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) return;
            continue;
        }
        if (spin < LK_SPINS) plat_pause();
        else lk_sleep(w, s);
    }
}

void plat_mutex_unlock(PlatMutex *m) {
    volatile uint32_t *w = lk(m);
    uint32_t s = __atomic_fetch_and(w, ~LK_W, __ATOMIC_RELEASE);
    if (s & LK_S) lk_wake(w);
}

int plat_mutex_trylock_shared(PlatMutex *m) {
    volatile uint32_t *w = lk(m);
    uint32_t s = __atomic_load_n(w, __ATOMIC_RELAXED);
    while (!(s & (LK_W | LK_S)))
        if (__atomic_compare_exchange_n(w, &s, s + 1, 1, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) return 1;
    return 0;
}

void plat_mutex_lock_shared(PlatMutex *m) {
    volatile uint32_t *w = lk(m);
    for (int spin = 0;; spin++) {
        uint32_t s = __atomic_load_n(w, __ATOMIC_RELAXED);
        if (!(s & (LK_W | LK_S))) {
            if (__atomic_compare_exchange_n(w, &s, s + 1, 1, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) return;
            continue;
        }
        if (spin < LK_SPINS) plat_pause();
        else lk_sleep(w, s);
    }
}

void plat_mutex_unlock_shared(PlatMutex *m) {
    volatile uint32_t *w = lk(m);
    uint32_t s = __atomic_sub_fetch(w, 1, __ATOMIC_RELEASE);
    if (!(s & LK_R) && (s & LK_S)) lk_wake(w);
}

static inline volatile uint32_t *cv(PlatCond *c) { return (volatile uint32_t *)&c->p; }

void plat_cond_init(PlatCond *c) { c->p = 0; }

void plat_cond_wait(PlatCond *c, PlatMutex *m) {
    uint32_t seq = __atomic_load_n(cv(c), __ATOMIC_RELAXED);
    plat_mutex_unlock(m);
    os_sync_wait_on_address((void *)cv(c), seq, 4, OS_SYNC_WAIT_ON_ADDRESS_NONE);
    plat_mutex_lock(m);
}

int plat_cond_wait_ns(PlatCond *c, PlatMutex *m, uint64_t ns) {
    uint32_t seq = __atomic_load_n(cv(c), __ATOMIC_RELAXED);
    plat_mutex_unlock(m);
    int r = os_sync_wait_on_address_with_timeout((void *)cv(c), seq, 4, OS_SYNC_WAIT_ON_ADDRESS_NONE,
                                                 OS_CLOCK_MACH_ABSOLUTE_TIME, ns);
    int timed_out = (r == -1 && errno == ETIMEDOUT);
    plat_mutex_lock(m);
    return !timed_out;
}

void plat_cond_signal(PlatCond *c) {
    __atomic_add_fetch(cv(c), 1, __ATOMIC_RELEASE);
    os_sync_wake_by_address_any((void *)cv(c), 4, OS_SYNC_WAKE_BY_ADDRESS_NONE);
}

void plat_cond_broadcast(PlatCond *c) {
    __atomic_add_fetch(cv(c), 1, __ATOMIC_RELEASE);
    os_sync_wake_by_address_all((void *)cv(c), 4, OS_SYNC_WAKE_BY_ADDRESS_NONE);
}

// ---- files

int plat_file_exists(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 && S_ISREG(st.st_mode);
}

int plat_dir_exists(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 && S_ISDIR(st.st_mode);
}

int plat_full_path(const char *path, char *out, size_t cap) {
    char buf[PATH_MAX];
    if (!realpath(path, buf)) return 0;
    return snprintf(out, cap, "%s", buf) < (int)cap;
}

void plat_file_mkdir_p(const char *path) {
    char tmp[PATH_MAX];
    size_t n = strlen(path);
    if (!n || n >= sizeof tmp) return;
    memcpy(tmp, path, n + 1);
    for (char *p = tmp + 1; *p; p++)
        if (*p == '/') { *p = 0; mkdir(tmp, 0755); *p = '/'; }
    mkdir(tmp, 0755);
}

static int write_all(int fd, const void *data, size_t n) {
    const uint8_t *p = data;
    while (n) {
        ssize_t k = write(fd, p, n);
        if (k < 0) { if (errno == EINTR) continue; return 0; }
        p += k, n -= (size_t)k;
    }
    return 1;
}

uint8_t *plat_file_read(const char *path, uint64_t *size) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return NULL;
    struct stat st;
    uint8_t *buf = NULL;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size > 0 && st.st_size < (1ll << 30)) {
        buf = malloc((size_t)st.st_size + 1);
        size_t got = 0;
        while (buf && got < (size_t)st.st_size) {
            ssize_t k = read(fd, buf + got, (size_t)st.st_size - got);
            if (k < 0 && errno == EINTR) continue;
            if (k <= 0) break;
            got += (size_t)k;
        }
        if (buf && got != (size_t)st.st_size) {
            free(buf);
            buf = NULL;
        }
        if (buf) {
            buf[st.st_size] = 0;
            *size = (uint64_t)st.st_size;
        }
    }
    close(fd);
    return buf;
}

int plat_file_write(const char *path, const void *data, size_t n) {
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0) return 0;
    int ok = write_all(fd, data, n);
    close(fd);
    return ok;
}

PlatAppend *plat_append_open(const char *path) {
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_APPEND | O_CLOEXEC, 0644);
    return fd < 0 ? NULL : (PlatAppend *)(intptr_t)(fd + 1);
}

int plat_append_write(PlatAppend *f, const void *data, size_t n) {
    return f ? write_all((int)(intptr_t)f - 1, data, n) : 0;
}

static void sync_dir_of(const char *path) {
    const char *s = strrchr(path, '/');
    char dir[PATH_MAX];
    if (!s) strcpy(dir, ".");
    else { size_t n = (size_t)(s - path); if (n >= sizeof dir) return; memcpy(dir, path, n); dir[n] = 0; }
    int dfd = open(dir, O_RDONLY | O_CLOEXEC);
    if (dfd >= 0) { fsync(dfd); close(dfd); }
}

int plat_file_replace(const char *from, const char *to) {
    return rename(from, to) == 0;
}

int plat_file_write_atomic(const char *path, const void *data, size_t n) {
    char tmp[PATH_MAX];
    if (snprintf(tmp, sizeof tmp, "%s.tmp.%d", path, (int)getpid()) >= (int)sizeof tmp) return 0;
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0) return 0;
    int ok = write_all(fd, data, n) && fsync(fd) == 0;
    close(fd);
    if (ok) ok = rename(tmp, path) == 0;
    if (!ok) unlink(tmp);
    else sync_dir_of(path);
    return ok;
}

int plat_file_flush(const char *path) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    int ok = fsync(fd) == 0;
    close(fd);
    return ok;
}

int plat_file_sync(FILE *f) { return !fflush(f) && !fsync(fileno(f)); }
void plat_file_delete(const char *path) { unlink(path); }
int plat_file_truncate(const char *path, uint64_t size) { return truncate(path, (off_t)size) == 0; }

int plat_file_set_readonly(const char *path, int on) {
    struct stat st;
    if (stat(path, &st)) return 0;
    mode_t m = on ? (st.st_mode & ~(mode_t)0222) : (st.st_mode | 0200);
    return chmod(path, m) == 0;
}

int plat_file_list(const char *dir, const char *ext, int (*cb)(const char *name, void *ctx), void *ctx) {
    DIR *d = opendir(dir);
    if (!d) return 0;
    size_t elen = ext ? strlen(ext) : 0;
    struct dirent *e;
    while ((e = readdir(d))) {
        if (e->d_name[0] == '.' && (!e->d_name[1] || (e->d_name[1] == '.' && !e->d_name[2]))) continue;
        if (elen) {
            size_t n = strlen(e->d_name);
            if (n < elen || strcmp(e->d_name + n - elen, ext)) continue;
        }
        if (!cb(e->d_name, ctx)) break;
    }
    closedir(d);
    return 1;
}

// ---- virtual memory (4 KiB guest pages over 16 KiB Apple Silicon host pages + lock-free write-watch)

#define PG 4096ull
#define HPG 16384ull
#define PS_LIMIT (1ull << 39)
#define HPG_COUNT (PS_LIMIT / HPG)

enum { PS_FREE = 0, PS_RESERVED = 1, PS_NONE = 2, PS_READ = 2 + PLAT_PROT_READ, PS_RW = 2 + PLAT_PROT_RW };
enum { WW_CLEAN = 0, WW_DIRTY = 1, WW_REARM = 2 };

static uint8_t *pstate;
static uint8_t *ww_watched;
static volatile uint8_t *ww_state;
static int ww_enabled = -1;
static PlatMutex vm_lock = PLAT_MUTEX_INIT;

static void vm_tables_init(void) {
    if (ww_enabled >= 0) return;
    const char *e = getenv("MLB_DARWIN_WW");
    ww_enabled = !(e && !strcmp(e, "0"));
    pstate = mmap(NULL, PS_LIMIT / PG, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    ww_watched = mmap(NULL, HPG_COUNT, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    ww_state = mmap(NULL, HPG_COUNT, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (pstate == MAP_FAILED) pstate = NULL;
    if (ww_watched == MAP_FAILED) ww_watched = NULL;
    if (ww_state == MAP_FAILED) ww_state = NULL;
}

static void ps_set(uint64_t addr, uint64_t n, uint8_t v) {
    if (!pstate || addr >= PS_LIMIT) return;
    uint64_t end = addr + n < PS_LIMIT ? addr + n : PS_LIMIT;
    for (uint64_t p = addr & ~(PG - 1); p < end; p += PG) pstate[p / PG] = v;
}

static void host_page_sync(uint64_t h) {
    if (!pstate || h >= PS_LIMIT) return;
    uint64_t g = h / PG;
    int any_rw = 0, any_r = 0;
    for (int i = 0; i < 4; i++) {
        uint8_t s = pstate[g + i];
        if (s == PS_RW) any_rw = 1;
        else if (s == PS_READ) any_r = 1;
    }
    int prot = PROT_NONE;
    if (any_rw) {
        uint64_t hi = h / HPG;
        if (ww_enabled && ww_watched && ww_state && __atomic_load_n(&ww_watched[hi], __ATOMIC_RELAXED) &&
            __atomic_load_n(&ww_state[hi], __ATOMIC_ACQUIRE) == WW_CLEAN)
            prot = PROT_READ;
        else
            prot = PROT_READ | PROT_WRITE;
    } else if (any_r) {
        prot = PROT_READ;
    }
    mprotect((void *)(uintptr_t)h, HPG, prot);
}

static void darwin_ww_touch_range(uint64_t addr, uint64_t n) {
    if (!ww_enabled || !ww_watched || !ww_state || !n || addr >= PS_LIMIT) return;
    uint64_t lo = addr & ~(HPG - 1);
    uint64_t hi_end = (addr + n + HPG - 1) & ~(HPG - 1);
    if (hi_end > PS_LIMIT) hi_end = PS_LIMIT;
    for (uint64_t h = lo; h < hi_end; h += HPG) {
        uint64_t hi = h / HPG;
        if (!__atomic_load_n(&ww_watched[hi], __ATOMIC_RELAXED)) continue;
        for (;;) {
            uint8_t st = __atomic_load_n(&ww_state[hi], __ATOMIC_ACQUIRE);
            if (st == WW_DIRTY) break;
            if (st == WW_REARM) { plat_pause(); continue; }
            if (__atomic_compare_exchange_n(&ww_state[hi], &st, WW_DIRTY, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
                mprotect((void *)(uintptr_t)h, HPG, PROT_READ | PROT_WRITE);
                break;
            }
        }
    }
}

int plat_mem_reserve(uint64_t addr, uint64_t n, int watch) {
    if ((addr & (HPG - 1)) || (n & (HPG - 1))) return 0;
    plat_mutex_lock(&vm_lock);
    vm_tables_init();
    mach_vm_address_t va = (mach_vm_address_t)addr;
    kern_return_t kr = mach_vm_allocate(mach_task_self(), &va, (mach_vm_size_t)n, VM_FLAGS_FIXED);
    int ok = (kr == KERN_SUCCESS && va == addr);
    if (ok) {
        mach_vm_protect(mach_task_self(), va, (mach_vm_size_t)n, FALSE, VM_PROT_NONE);
        ps_set(addr, n, PS_RESERVED);
        if (watch && ww_watched && addr < PS_LIMIT) {
            uint64_t end = addr + n < PS_LIMIT ? addr + n : PS_LIMIT;
            for (uint64_t h = addr; h < end; h += HPG)
                __atomic_store_n(&ww_watched[h / HPG], 1, __ATOMIC_RELEASE);
        }
    }
    plat_mutex_unlock(&vm_lock);
    return ok;
}

void *plat_mem_alloc(size_t n) {
    void *p = mmap(NULL, n, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    return p == MAP_FAILED ? NULL : p;
}

int plat_mem_commit(uint64_t addr, size_t n) {
    if (!n) return 1;
    plat_mutex_lock(&vm_lock);
    ps_set(addr, n, PS_RW);
    uint64_t lo = addr & ~(HPG - 1);
    uint64_t hi = (addr + n + HPG - 1) & ~(HPG - 1);
    for (uint64_t h = lo; h < hi; h += HPG) host_page_sync(h);
    plat_mutex_unlock(&vm_lock);
    return 1;
}

int plat_mem_decommit(uint64_t addr, uint64_t n) {
    if (!n) return 1;
    plat_mutex_lock(&vm_lock);
    uint64_t lo = addr & ~(HPG - 1);
    uint64_t hi = (addr + n + HPG - 1) & ~(HPG - 1);
    for (uint64_t h = lo; h < hi; h += HPG) mprotect((void *)(uintptr_t)h, HPG, PROT_READ | PROT_WRITE);
    memset((void *)(uintptr_t)addr, 0, (size_t)n);
    ps_set(addr, n, PS_RESERVED);
    for (uint64_t h = lo; h < hi; h += HPG) {
        uint64_t g = h / PG;
        int all_res = 1;
        for (int i = 0; i < 4; i++)
            if (pstate && pstate[g + i] != PS_RESERVED) { all_res = 0; break; }
        if (all_res) {
            if (ww_state && h < PS_LIMIT) __atomic_store_n(&ww_state[h / HPG], WW_CLEAN, __ATOMIC_RELEASE);
            madvise((void *)(uintptr_t)h, HPG, MADV_DONTNEED);
            mprotect((void *)(uintptr_t)h, HPG, PROT_NONE);
        } else {
            host_page_sync(h);
        }
    }
    plat_mutex_unlock(&vm_lock);
    return 1;
}

int plat_mem_protect(uint64_t addr, uint64_t n, int prot) {
    if (!n) return 1;
    plat_mutex_lock(&vm_lock);
    ps_set(addr, n, (uint8_t)(PS_NONE + prot));
    uint64_t lo = addr & ~(HPG - 1);
    uint64_t hi = (addr + n + HPG - 1) & ~(HPG - 1);
    for (uint64_t h = lo; h < hi; h += HPG) host_page_sync(h);
    plat_mutex_unlock(&vm_lock);
    return 1;
}

int plat_mem_state(uint64_t addr, uint64_t limit, uint64_t *end) {
    if (!pstate || addr >= PS_LIMIT) {
        *end = limit;
        return PLAT_MEM_FREE;
    }
    uint64_t lim = limit < PS_LIMIT ? limit : PS_LIMIT, i = addr / PG;
    uint8_t v = pstate[i];
    while ((i + 1) * PG < lim && pstate[i + 1] == v) i++;
    *end = (i + 1) * PG < lim ? (i + 1) * PG : lim;
    return v == PS_FREE ? PLAT_MEM_FREE : v == PS_RESERVED ? PLAT_MEM_RESERVED : v - PS_NONE;
}

uint64_t plat_mem_written(uint64_t addr, uint64_t n, uint64_t *pages, uint64_t max, int reset) {
    if (!max || !n) return 0;
    if (!ww_enabled || !ww_watched || !ww_state || addr >= PS_LIMIT) return UINT64_MAX;
    uint64_t end = addr + n < PS_LIMIT ? addr + n : PS_LIMIT;
    uint64_t lo_h = addr & ~(HPG - 1);
    uint64_t hi_h = (end + HPG - 1) & ~(HPG - 1);
    uint64_t got = 0, run_lo = 0, run_hi = 0;
    for (uint64_t h = lo_h; h < hi_h && got < max; h += HPG) {
        if (got + 4 > max && got > 0) break;
        uint64_t hi = h / HPG;
        if (!__atomic_load_n(&ww_watched[hi], __ATOMIC_RELAXED) ||
            __atomic_load_n(&ww_state[hi], __ATOMIC_ACQUIRE) != WW_DIRTY) {
            if (run_hi > run_lo) {
                mprotect((void *)(uintptr_t)run_lo, (size_t)(run_hi - run_lo), PROT_READ);
                for (uint64_t r = run_lo; r < run_hi; r += HPG)
                    __atomic_store_n(&ww_state[r / HPG], WW_CLEAN, __ATOMIC_RELEASE);
                run_lo = run_hi = 0;
            }
            continue;
        }
        if (reset) {
            uint8_t expected = WW_DIRTY;
            if (!__atomic_compare_exchange_n(&ww_state[hi], &expected, WW_REARM, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
                if (run_hi > run_lo) {
                    mprotect((void *)(uintptr_t)run_lo, (size_t)(run_hi - run_lo), PROT_READ);
                    for (uint64_t r = run_lo; r < run_hi; r += HPG)
                        __atomic_store_n(&ww_state[r / HPG], WW_CLEAN, __ATOMIC_RELEASE);
                    run_lo = run_hi = 0;
                }
                continue;
            }
        }
        uint64_t g0 = h > addr ? h : (addr & ~(PG - 1));
        uint64_t g1 = h + HPG < end ? h + HPG : ((end + PG - 1) & ~(PG - 1));
        for (uint64_t p = g0; p < g1 && got < max; p += PG) {
            if (!pstate || pstate[p / PG] == PS_RW) pages[got++] = p;
        }
        if (reset) {
            if (run_hi == h) run_hi = h + HPG;
            else {
                if (run_hi > run_lo) {
                    mprotect((void *)(uintptr_t)run_lo, (size_t)(run_hi - run_lo), PROT_READ);
                    for (uint64_t r = run_lo; r < run_hi; r += HPG)
                        __atomic_store_n(&ww_state[r / HPG], WW_CLEAN, __ATOMIC_RELEASE);
                }
                run_lo = h;
                run_hi = h + HPG;
            }
            if (run_hi - run_lo >= 64 * HPG) {
                mprotect((void *)(uintptr_t)run_lo, (size_t)(run_hi - run_lo), PROT_READ);
                for (uint64_t r = run_lo; r < run_hi; r += HPG)
                    __atomic_store_n(&ww_state[r / HPG], WW_CLEAN, __ATOMIC_RELEASE);
                run_lo = run_hi = 0;
            }
        }
    }
    if (run_hi > run_lo) {
        mprotect((void *)(uintptr_t)run_lo, (size_t)(run_hi - run_lo), PROT_READ);
        for (uint64_t r = run_lo; r < run_hi; r += HPG)
            __atomic_store_n(&ww_state[r / HPG], WW_CLEAN, __ATOMIC_RELEASE);
    }
    return got;
}

// ---- synchronous fault & crash handler (SIGBUS + SIGSEGV on Apple Silicon)

static int (*fault_hook)(uint64_t addr);
static void (*crash_fn)(const PlatCrash *c);

static void fault_handler(int sig, siginfo_t *si, void *uc) {
    ucontext_t *u = (ucontext_t *)uc;
    uint64_t far = (uint64_t)(uintptr_t)si->si_addr;
    uint64_t esr = u->uc_mcontext->__es.__esr;
    int is_write = (esr & (1u << 6)) != 0;

    if ((sig == SIGBUS || sig == SIGSEGV) && is_write && far < PS_LIMIT) {
        if (ww_enabled && ww_watched && ww_state && __atomic_load_n(&ww_watched[far / HPG], __ATOMIC_RELAXED) &&
            pstate && pstate[far / PG] == PS_RW) {
            uint64_t hi = far / HPG;
            uint64_t h = hi * HPG;
            for (;;) {
                uint8_t st = __atomic_load_n(&ww_state[hi], __ATOMIC_ACQUIRE);
                if (st == WW_DIRTY) {
                    mprotect((void *)(uintptr_t)h, HPG, PROT_READ | PROT_WRITE);
                    return;
                }
                if (st == WW_REARM) { plat_pause(); continue; }
                if (__atomic_compare_exchange_n(&ww_state[hi], &st, WW_DIRTY, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
                    mprotect((void *)(uintptr_t)h, HPG, PROT_READ | PROT_WRITE);
                    return;
                }
            }
        }
        if (fault_hook && fault_hook(far)) return;
    }

    uintptr_t rip = (uintptr_t)arm_thread_state64_get_pc(u->uc_mcontext->__ss);
    Dl_info at, self;
    if (crash_fn) {
        int found = dladdr((void *)rip, &at) && at.dli_fname;
        PlatCrash c = {sig == SIGSEGV ? "access violation" : sig == SIGBUS ? "bus error"
                       : sig == SIGILL ? "illegal instruction" : "arithmetic exception",
                       (uint32_t)sig, rip, found ? rip - (uintptr_t)at.dli_fbase : rip, -1, 0};
        if (!found) {
            c.module = "";
        } else if (!dladdr((void *)plat_crash_hook, &self) || at.dli_fbase != self.dli_fbase) {
            const char *n = strrchr(at.dli_fname, '/');
            c.module = n ? n + 1 : at.dli_fname;
        }
        if (sig == SIGSEGV || sig == SIGBUS)
            c.access = is_write ? 1 : 0, c.addr = far;
        void *bt[16];
        int nbt = backtrace(bt, 16);
        int max_f = (int)(sizeof c.frames / sizeof *c.frames);
        if (nbt > max_f) nbt = max_f;
        for (int i = 0; i < nbt; i++) {
            uintptr_t fa = (uintptr_t)bt[i];
            c.frames[i] = fa;
            Dl_info fi;
            if (dladdr((void *)fa, &fi) && fi.dli_fname) {
                if (!dladdr((void *)plat_crash_hook, &self) || fi.dli_fbase != self.dli_fbase) {
                    const char *fn = strrchr(fi.dli_fname, '/');
                    c.frame_module[i] = fn ? fn + 1 : fi.dli_fname;
                }
                c.frame_offset[i] = fa - (uintptr_t)fi.dli_fbase;
            } else {
                c.frame_module[i] = "";
                c.frame_offset[i] = fa;
            }
        }
        c.nframes = nbt;
        crash_fn(&c);
    }
    signal(sig, SIG_DFL);
}

static void fault_install(void) {
    static int done;
    if (done) return;
    done = 1;
    alt_stack();
    struct sigaction sa = {.sa_sigaction = fault_handler, .sa_flags = SA_SIGINFO | SA_ONSTACK};
    sigemptyset(&sa.sa_mask);
    sigaction(SIGSEGV, &sa, NULL);
    sigaction(SIGBUS, &sa, NULL);
    sigaction(SIGILL, &sa, NULL);
    sigaction(SIGFPE, &sa, NULL);
}

void plat_mem_fault_hook(int (*fn)(uint64_t addr)) {
    fault_hook = fn;
    fault_install();
}

void plat_crash_hook(void (*fn)(const PlatCrash *c)) {
    crash_fn = fn;
    fault_install();
}

// ---- process & introspection

void plat_reexec(void) {
    char exe[PATH_MAX];
    if (!plat_exe_path(exe, sizeof exe) || !g_argv || !g_argv[0]) _exit(70);
    fflush(stdout);
    fflush(stderr);
    execv(exe, g_argv);
    fprintf(stderr, "FATAL: re-running the process failed (%s)\n", strerror(errno));
    _exit(70);
}

int plat_mem_read(uint64_t addr, void *out, size_t n) {
    mach_vm_size_t got = 0;
    return mach_vm_read_overwrite(mach_task_self(), (mach_vm_address_t)addr, (mach_vm_size_t)n,
                                  (mach_vm_address_t)out, &got) == KERN_SUCCESS && got == n;
}

int plat_screen_size(int *w, int *h) {
    (void)w, (void)h;
    return 0;
}

int plat_mem_readable(uint64_t addr, uint64_t n) {
    uint8_t b;
    uint64_t end = addr + (n ? n : 1);
    for (uint64_t a = addr; a < end; a = (a | 4095) + 1)
        if (!plat_mem_read(a, &b, 1)) return 0;
    return 1;
}

void *plat_aligned_alloc(size_t size, size_t align) {
    void *p = NULL;
    return posix_memalign(&p, align < sizeof(void *) ? sizeof(void *) : align, size) ? NULL : p;
}

void plat_aligned_free(void *p) { free(p); }

PlatFile *plat_file_open(const char *path) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    return fd < 0 ? NULL : (PlatFile *)(intptr_t)(fd + 1);
}

PlatFile *plat_file_open_unbuffered(const char *path) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) fcntl(fd, F_NOCACHE, 1);
    return fd < 0 ? NULL : (PlatFile *)(intptr_t)(fd + 1);
}

static int fd_of(PlatFile *f) { return (int)(intptr_t)f - 1; }
void plat_file_close(PlatFile *f) { if (f) close(fd_of(f)); }

int64_t plat_file_pread(PlatFile *f, void *buf, uint32_t n, uint64_t off) {
    darwin_ww_touch_range((uint64_t)(uintptr_t)buf, n);
    ssize_t k;
    do k = pread(fd_of(f), buf, n, (off_t)off);
    while (k < 0 && errno == EINTR);
    return k >= 0 ? k : errno == EFAULT ? -2 : -1;
}

int plat_file_id(PlatFile *f, PlatFileId *out) {
    struct stat st;
    if (fstat(fd_of(f), &st)) return 0;
    *out = (PlatFileId){(uint64_t)st.st_dev, (uint64_t)st.st_ino, (uint64_t)st.st_size,
                        (uint64_t)st.st_mtimespec.tv_sec * 1000000000ull + (uint64_t)st.st_mtimespec.tv_nsec,
                        (uint64_t)st.st_ctimespec.tv_sec * 1000000000ull + (uint64_t)st.st_ctimespec.tv_nsec};
    return 1;
}

const void *plat_file_map(PlatFile *f) {
    struct stat st;
    if (fstat(fd_of(f), &st) || !st.st_size) return NULL;
    void *v = mmap(NULL, (size_t)st.st_size, PROT_READ, MAP_SHARED, fd_of(f), 0);
    return v == MAP_FAILED ? NULL : v;
}

int plat_fs_os_error(void) { return errno; }

static int fs_err(int e) {
    switch (e) {
    case ENOENT: case ENOTDIR: return PLAT_FS_NOT_FOUND;
    case EEXIST: return PLAT_FS_EXISTS;
    case ENOTEMPTY: return PLAT_FS_NOT_EMPTY;
    case EBUSY: case ETXTBSY: return PLAT_FS_BUSY;
    default: return PLAT_FS_ERROR;
    }
}

int plat_fs_kind(const char *path) {
    struct stat st;
    if (lstat(path, &st)) return PLAT_FS_MISSING;
    return S_ISLNK(st.st_mode) ? PLAT_FS_LINK : S_ISDIR(st.st_mode) ? PLAT_FS_DIR : PLAT_FS_FILE;
}

int plat_fs_mkdir(const char *path) { return mkdir(path, 0755) ? fs_err(errno) : PLAT_FS_OK; }

int plat_fs_rmdir(const char *path) {
    struct stat st;
    if (!lstat(path, &st) && S_ISLNK(st.st_mode)) return unlink(path) ? fs_err(errno) : PLAT_FS_OK;
    return rmdir(path) ? fs_err(errno) : PLAT_FS_OK;
}

int plat_fs_unlink(const char *path) { return unlink(path) ? fs_err(errno) : PLAT_FS_OK; }

int plat_fs_rename(const char *from, const char *to, int durable) {
    if (renamex_np(from, to, RENAME_EXCL)) return fs_err(errno);
    if (durable) { sync_dir_of(from); sync_dir_of(to); }
    return PLAT_FS_OK;
}

int plat_fs_link(const char *existing, const char *link_path) {
    return link(existing, link_path) ? fs_err(errno) : PLAT_FS_OK;
}

int plat_fs_links(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 ? (int)st.st_nlink : 0;
}

void plat_fs_sync_dir(const char *path) {
    int dfd = open(path, O_RDONLY | O_CLOEXEC);
    if (dfd >= 0) { fsync(dfd); close(dfd); }
}

void plat_fs_busy_reason(const char *dir, char *out, size_t cap) {
    (void)dir;
    if (cap) out[0] = 0;
}

int plat_fs_list(const char *dir, int (*cb)(const char *name, int kind, uint64_t size, void *ctx), void *ctx) {
    DIR *d = opendir(dir);
    if (!d) return fs_err(errno);
    struct dirent *e;
    char full[PATH_MAX];
    while ((e = readdir(d))) {
        if (e->d_name[0] == '.' && (!e->d_name[1] || (e->d_name[1] == '.' && !e->d_name[2]))) continue;
        struct stat st;
        int kind = PLAT_FS_FILE;
        uint64_t sz = 0;
        if (snprintf(full, sizeof full, "%s/%s", dir, e->d_name) < (int)sizeof full && lstat(full, &st) == 0) {
            kind = S_ISLNK(st.st_mode) ? PLAT_FS_LINK : S_ISDIR(st.st_mode) ? PLAT_FS_DIR : PLAT_FS_FILE;
            sz = (uint64_t)st.st_size;
        }
        if (!cb(e->d_name, kind, sz, ctx)) break;
    }
    closedir(d);
    return PLAT_FS_OK;
}

PlatFile *plat_fs_open(const char *path, int write, int *err) {
    int fd = open(path, (write ? O_RDWR : O_RDONLY) | O_CLOEXEC);
    if (fd < 0) { if (err) *err = fs_err(errno); return NULL; }
    if (err) *err = PLAT_FS_OK;
    return (PlatFile *)(intptr_t)(fd + 1);
}

PlatFile *plat_fs_create(const char *path, int *err) {
    int fd = open(path, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
    if (fd < 0) { if (err) *err = fs_err(errno); return NULL; }
    if (err) *err = PLAT_FS_OK;
    return (PlatFile *)(intptr_t)(fd + 1);
}

PlatFile *plat_fs_lock(const char *path, int *err) {
    int fd = open(path, O_CREAT | O_RDWR | O_CLOEXEC, 0644);
    if (fd < 0) { if (err) *err = fs_err(errno); return NULL; }
    if (flock(fd, LOCK_EX | LOCK_NB)) {
        if (err) *err = (errno == EWOULDBLOCK || errno == EAGAIN) ? PLAT_FS_BUSY : fs_err(errno);
        close(fd);
        return NULL;
    }
    if (err) *err = PLAT_FS_OK;
    return (PlatFile *)(intptr_t)(fd + 1);
}

int64_t plat_file_pwrite(PlatFile *f, const void *buf, uint32_t n, uint64_t off) {
    ssize_t k;
    do k = pwrite(fd_of(f), buf, n, (off_t)off);
    while (k < 0 && errno == EINTR);
    return k >= 0 ? k : -1;
}

int plat_file_set_size(PlatFile *f, uint64_t size) {
    return ftruncate(fd_of(f), (off_t)size) == 0 ? PLAT_FS_OK : fs_err(errno);
}

int plat_file_fsync(PlatFile *f) { return fsync(fd_of(f)) == 0; }

int64_t plat_file_size(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 ? (int64_t)st.st_size : -1;
}

int plat_temp_dir(char *out, size_t cap) {
    const char *t = getenv("TMPDIR");
    if (!t || !*t) t = "/tmp";
    size_t n = strlen(t);
    while (n > 1 && t[n - 1] == '/') n--;
    if (n >= cap) return 0;
    memcpy(out, t, n);
    out[n] = 0;
    return 1;
}

int plat_exe_path(char *out, size_t cap) {
    char raw[PATH_MAX];
    uint32_t sz = sizeof raw;
    if (_NSGetExecutablePath(raw, &sz) != 0) return 0;
    return plat_full_path(raw, out, cap);
}

uintptr_t plat_exe_base(void) {
    return (uintptr_t)_dyld_get_image_header(0);
}

int plat_module_of(uintptr_t addr, char *name, size_t cap, uintptr_t *base) {
    Dl_info info;
    if (!dladdr((void *)addr, &info) || !info.dli_fname) return 0;
    const char *s = strrchr(info.dli_fname, '/');
    snprintf(name, cap, "%s", s ? s + 1 : info.dli_fname);
    if (base) *base = (uintptr_t)info.dli_fbase;
    return 1;
}

size_t plat_getenv(const char *name, char *out, size_t cap) {
    const char *v = getenv(name);
    if (!v) return 0;
    size_t n = strlen(v);
    if (cap) {
        size_t c = n < cap - 1 ? n : cap - 1;
        memcpy(out, v, c);
        out[c] = 0;
    }
    return n;
}

const char *plat_ui_language(void) { return "en-US"; }
const char *plat_user_locale(void) { return "en_US.UTF-8"; }
int plat_font_path(const char *lang, char *out, size_t cap) { (void)lang, (void)out, (void)cap; return 0; }
int plat_os_version(char *out, size_t cap) {
    return snprintf(out, cap, "macOS (Darwin arm64)") < (int)cap;
}
int plat_is_wine(void) { return 0; }
int plat_stderr_path(char *out, size_t cap) { (void)out, (void)cap; return 0; }
_Noreturn void plat_exit(int code) { _exit(code); }

int plat_setenv(const char *name, const char *value) {
    return (value ? setenv(name, value, 1) : unsetenv(name)) == 0;
}

uint32_t plat_process_id(void) { return (uint32_t)getpid(); }
uint32_t plat_thread_id(void) {
    uint64_t tid = 0;
    pthread_threadid_np(NULL, &tid);
    return (uint32_t)tid;
}

typedef struct { SDL_MessageBoxFlags flags; const char *title, *text; } DarwinMsgBox;
static void darwin_msgbox_cb(void *arg) {
    DarwinMsgBox *m = arg;
    SDL_ShowSimpleMessageBox(m->flags, m->title, m->text, NULL);
}
static void darwin_show_msgbox(SDL_MessageBoxFlags flags, const char *title, const char *text) {
    DarwinMsgBox m = {flags, title, text};
    if (pthread_main_np()) darwin_msgbox_cb(&m);
    else SDL_RunOnMainThread(darwin_msgbox_cb, &m, true);
}

void plat_fatal_notice(const char *what) {
    static volatile int shown;
    if (isatty(2) || __atomic_exchange_n(&shown, 1, __ATOMIC_SEQ_CST)) return;
    char text[1200];
    snprintf(text, sizeof text, "The game stopped because of an error:\n\n%.700s\n\nThe details are in logs/mlb.log.", what);
    darwin_show_msgbox(SDL_MESSAGEBOX_ERROR, "Error", text);
}

int plat_console_attach(void) { return 1; }
void plat_beep(void) {}
int plat_renderdoc_loaded(void) { return 0; }

void plat_message(const char *title, const char *text) {
    fprintf(stderr, "%s: %s\n", title, text);
    if (!isatty(2)) darwin_show_msgbox(SDL_MESSAGEBOX_INFORMATION, title, text);
}

uint64_t plat_process_cpu_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t)) return 0;
    return (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
}

uint64_t plat_process_uptime_ns(void) {
    uint64_t now = plat_now_ns();
    return g_proc_start_ns && now > g_proc_start_ns ? now - g_proc_start_ns : 0;
}

uint64_t plat_unix_time_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    return (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
}

void plat_local_time(struct tm *out) {
    time_t t = time(NULL);
    localtime_r(&t, out);
}

#define PLAT_TIME_MAX 32535215999ll

int plat_localtime(int64_t unix_s, struct tm *out) {
    time_t t = (time_t)unix_s;
    return unix_s >= 0 && unix_s <= PLAT_TIME_MAX && localtime_r(&t, out) != NULL;
}

int plat_gmtime(int64_t unix_s, struct tm *out) {
    time_t t = (time_t)unix_s;
    return unix_s >= 0 && unix_s <= PLAT_TIME_MAX && gmtime_r(&t, out) != NULL;
}

long plat_tz_west(void) {
    tzset();
    return timezone;
}

int plat_run_self(const char *env_name, const char *env_value, char *out, size_t cap, uint32_t timeout_ms) {
    char exe[PATH_MAX];
    if (!g_argv || !g_argv[0] || !plat_exe_path(exe, sizeof exe)) return -1;
    int p[2];
    if (pipe(p)) return -1;
    fcntl(p[0], F_SETFD, FD_CLOEXEC);
    fcntl(p[1], F_SETFD, FD_CLOEXEC);
    posix_spawn_file_actions_t fa;
    posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_adddup2(&fa, p[1], 1);
    posix_spawn_file_actions_adddup2(&fa, p[1], 2);
    setenv(env_name, env_value, 1);
    pid_t pid;
    int e = posix_spawn(&pid, exe, &fa, NULL, g_argv, environ);
    unsetenv(env_name);
    posix_spawn_file_actions_destroy(&fa);
    close(p[1]);
    if (e) { close(p[0]); return -1; }
    size_t len = 0;
    ssize_t k;
    while (len + 1 < cap && (k = read(p[0], out + len, cap - 1 - len)) != 0)
        if (k > 0) len += (size_t)k;
        else if (errno != EINTR) break;
    if (cap) out[len] = 0;
    close(p[0]);
    int status = 0;
    uint64_t end = plat_now_ns() + (uint64_t)timeout_ms * 1000000ull;
    while (waitpid(pid, &status, WNOHANG) == 0) {
        if (plat_now_ns() >= end) { kill(pid, SIGKILL); waitpid(pid, &status, 0); return -1; }
        plat_sleep_ms(10);
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

int plat_random(void *out, size_t n) {
    arc4random_buf(out, n);
    return 1;
}

int plat_clipboard_set(const char *utf8) { return SDL_SetClipboardText(utf8); }

int plat_open_folder(const char *path) {
    char *const argv[] = {"/usr/bin/open", (char *)path, NULL};
    pid_t pid;
    return posix_spawn(&pid, "/usr/bin/open", NULL, NULL, argv, environ) == 0;
}

void *plat_lib_open(const char *name) { return dlopen(name, RTLD_NOW | RTLD_LOCAL); }
void *plat_lib_sym(void *lib, const char *name) { return lib ? dlsym(lib, name) : NULL; }
void plat_lib_error(char *out, size_t cap) {
    const char *e = dlerror();
    snprintf(out, cap, "%s", e ? e : "");
}

int plat_ngx_core_path(char *out, size_t cap) { (void)out, (void)cap; return 0; }
int plat_exe_dir_wide(wchar_t *out, size_t cap) { (void)out, (void)cap; return 0; }

// ---- machine load & memory info

struct PlatLoad { int dummy; };
PlatLoad *plat_load_open(const uint8_t *gpu_luid, int pci_bus) { (void)gpu_luid, (void)pci_bus; return calloc(1, sizeof(PlatLoad)); }
void plat_load_close(PlatLoad *l) { free(l); }
void plat_cpu_load(PlatLoad *l, float *total_pct, float *proc_pct, float *temp_c) {
    (void)l; *total_pct = 0.0f; *proc_pct = 0.0f; *temp_c = 0.0f;
}
void plat_gpu_load(PlatLoad *l, float *load_pct, float *vram_used_mb) {
    (void)l; *load_pct = 0.0f; *vram_used_mb = 0.0f;
}

void plat_mem_info(float *used_mb, float *total_mb, float *proc_mb) {
    uint64_t total = 0;
    size_t sz = sizeof total;
    sysctlbyname("hw.memsize", &total, &sz, NULL, 0);
    *total_mb = (float)(total >> 20);
    uint64_t res = 0, priv = 0;
    plat_process_memory(&res, &priv);
    *proc_mb = (float)(res >> 20);
    *used_mb = *proc_mb;
}

void plat_process_memory(uint64_t *resident, uint64_t *private_bytes) {
    mach_task_basic_info_data_t info;
    mach_msg_type_number_t cnt = MACH_TASK_BASIC_INFO_COUNT;
    if (task_info(mach_task_self(), MACH_TASK_BASIC_INFO, (task_info_t)&info, &cnt) == KERN_SUCCESS) {
        *resident = info.resident_size;
        *private_bytes = info.resident_size;
    } else {
        *resident = 0;
        *private_bytes = 0;
    }
}

void plat_commit_info(double *proc_mb, double *used_mb, double *limit_mb) {
    uint64_t res = 0, priv = 0;
    plat_process_memory(&res, &priv);
    *proc_mb = (double)(res >> 20);
    *used_mb = *proc_mb;
    uint64_t total = 0;
    size_t sz = sizeof total;
    sysctlbyname("hw.memsize", &total, &sz, NULL, 0);
    *limit_mb = (double)(total >> 20);
}

// ---- child processes

struct PlatChild {
    pid_t pid;
    int in, out;
};

PlatChild *plat_child_start(const char *exe, const char *arg, uint32_t *err) {
    if (err) *err = 0;
    int p_in[2], p_out[2];
    if (pipe(p_in) || pipe(p_out)) { if (err) *err = (uint32_t)errno; return NULL; }
    fcntl(p_in[0], F_SETFD, FD_CLOEXEC);
    fcntl(p_in[1], F_SETFD, FD_CLOEXEC);
    fcntl(p_out[0], F_SETFD, FD_CLOEXEC);
    fcntl(p_out[1], F_SETFD, FD_CLOEXEC);
    posix_spawn_file_actions_t fa;
    posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_adddup2(&fa, p_in[0], 0);
    posix_spawn_file_actions_adddup2(&fa, p_out[1], 1);
    posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addclose(&fa, p_in[0]);
    posix_spawn_file_actions_addclose(&fa, p_out[1]);
    char *const argv[] = {(char *)exe, (char *)arg, NULL};
    pid_t pid = 0;
    int e = posix_spawn(&pid, exe, &fa, NULL, argv, environ);
    posix_spawn_file_actions_destroy(&fa);
    close(p_in[0]);
    close(p_out[1]);
    if (e) { close(p_in[1]); close(p_out[0]); if (err) *err = (uint32_t)e; return NULL; }
    PlatChild *c = malloc(sizeof *c);
    if (!c) {
        kill(pid, SIGKILL);
        waitpid(pid, NULL, 0);
        close(p_in[1]);
        close(p_out[0]);
        return NULL;
    }
    c->pid = pid;
    c->in = p_in[1];
    c->out = p_out[0];
    return c;
}

void plat_child_stop(PlatChild *c) {
    if (!c) return;
    close(c->in);
    close(c->out);
    kill(c->pid, SIGKILL);
    int st = 0;
    waitpid(c->pid, &st, 0);
    free(c);
}

int plat_child_write(PlatChild *c, const void *data, size_t n) {
    return c ? write_all(c->in, data, n) : 0;
}

long plat_child_read(PlatChild *c, void *buf, size_t n) {
    if (!c) return -1;
    ssize_t k;
    do k = read(c->out, buf, n);
    while (k < 0 && errno == EINTR);
    return (long)k;
}

// ---- local IPC (Unix domain socket)

struct PlatIpc { int fd; };

PlatIpc *plat_ipc_connect(const char *name) {
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return NULL;
    struct sockaddr_un sa = {.sun_family = AF_UNIX};
    const char *tmp = getenv("TMPDIR");
    snprintf(sa.sun_path, sizeof sa.sun_path, "%s%s", tmp ? tmp : "/tmp/", name);
    if (connect(fd, (struct sockaddr *)&sa, sizeof sa)) { close(fd); return NULL; }
    PlatIpc *p = malloc(sizeof *p);
    if (!p) { close(fd); return NULL; }
    p->fd = fd;
    return p;
}

int plat_ipc_read(PlatIpc *p, void *buf, size_t n, uint32_t ms) {
    struct pollfd pf = {.fd = p->fd, .events = POLLIN};
    if (poll(&pf, 1, (int)ms) <= 0) return 0;
    ssize_t k = read(p->fd, buf, n);
    return k > 0 ? (int)k : -1;
}

int plat_ipc_write(PlatIpc *p, const void *buf, size_t n) {
    return write_all(p->fd, buf, n) ? 1 : 0;
}

void plat_ipc_close(PlatIpc *p) {
    if (p) { close(p->fd); free(p); }
}

// ---- restart

int plat_restart(void) {
    plat_reexec();
    return 0;
}

int plat_spawn(const char *const *argv, const char *cwd) {
    (void)cwd;
    pid_t pid = 0;
    return posix_spawn(&pid, argv[0], NULL, NULL, (char *const *)argv, environ) == 0;
}

int plat_restart_wait(uint32_t timeout_ms) {
    (void)timeout_ms;
    return 1;
}
