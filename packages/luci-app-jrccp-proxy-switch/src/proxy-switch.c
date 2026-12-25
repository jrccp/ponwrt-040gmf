/* Narrow process helper. No command from RPC; only exact engine identity. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/syscall.h>

#ifndef PROC_ROOT
#define PROC_ROOT "/proc"
#endif
#ifndef CORE_LOCK
#define CORE_LOCK "/var/lock/jrccp-proxy-core.lock"
#endif

struct engine { const char *name, *exe, *arg; };
static const struct engine engines[] = {
    {"dae", "/usr/bin/dae", "run"},
    {"honk", "/usr/bin/honk-core", "--config"},
    {"daed", "/usr/bin/daed", NULL}
};

static int identify(int pid, const struct engine *e) {
    char path[512], actual[512], deleted[512], line[4096];
    ssize_t n;
    int fd;
    if (snprintf(path,sizeof(path),"%s/%d/exe",PROC_ROOT,pid) >= (int)sizeof(path))
        return 0;
    n=readlink(path,actual,sizeof(actual)-1);
    if (n < 0 || n >= (ssize_t)sizeof(actual)-1) return 0;
    actual[n]=0;
    snprintf(deleted,sizeof(deleted),"%s (deleted)",e->exe);
    if (strcmp(actual,e->exe) && strcmp(actual,deleted)) return 0;
    if (!e->arg) return 1; /* read-only legacy daemon check */
    snprintf(path,sizeof(path),"%s/%d/cmdline",PROC_ROOT,pid);
    fd=open(path,O_RDONLY|O_CLOEXEC);
    if (fd<0) return 0;
    n=read(fd,line,sizeof(line));
    close(fd);
    if (n<=0) return 0;
    char *a=memchr(line,0,(size_t)n);
    if (!a || ++a>=line+n) return 0;
    if (!memchr(a,0,(size_t)(line+n-a))) return 0;
    if (!strcmp(a,e->arg)) return 1;
    if (!strcmp(e->name,"honk") && !strncmp(a,"--config=",9) && a[9]) return 1;
    return 0;
}

static int safe_signal(int pid,const struct engine *e,int sig) {
#ifdef JRCCP_SWITCH_TEST
    /* Unit tests use a synthetic proc tree; no real signals ever. */
    if (!identify(pid,e)) return 0;
    fprintf(stderr,"mock signal %d pid %d\n",sig,pid);
    return 0;
#elif defined(SYS_pidfd_open) && defined(SYS_pidfd_send_signal)
    int fd=(int)syscall(SYS_pidfd_open,pid,0);
    if (fd<0) return errno==ESRCH ? 0 : -1;
    int rc=0;
    /* Re-read after pinning the process identity; a recycled PID isn't signalled. */
    if (identify(pid,e) && syscall(SYS_pidfd_send_signal,fd,sig,NULL,0)<0 && errno!=ESRCH)
        rc=-1;
    close(fd);
    return rc;
#else
    (void)pid; (void)e; (void)sig;
    return -1; /* never fall back to numeric PID signalling */
#endif
}

static int scan(const struct engine *e,int sig) {
    DIR *dir=opendir(PROC_ROOT);
    if (!dir) return 3;
    struct dirent *ent;
    unsigned count=0;
    int bad=0;
    for (;;) {
        errno=0; ent=readdir(dir);
        if (!ent) { if (errno) bad=1; break; }
        char *end;
        long pid=strtol(ent->d_name,&end,10);
        if (!*ent->d_name || *end || pid<2 || pid>INT_MAX) continue;
        if (!identify((int)pid,e)) continue;
        count++;
        if (sig && safe_signal((int)pid,e,sig)<0) bad=1;
    }
    closedir(dir);
    if (bad) return 3;
    printf("%u\n",count);
    return 0;
}

static int lock_status(void) {
    int fd=open(CORE_LOCK,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if (fd<0) {
        puts(errno==ENOENT ? "free" : "unknown");
        return 0;
    }
    if (flock(fd,LOCK_EX|LOCK_NB)==0) {
        puts("free"); close(fd); return 0;
    }
    puts(errno==EWOULDBLOCK || errno==EAGAIN ? "busy" : "unknown");
    close(fd); return 0;
}

int main(int argc,char **argv) {
    if (argc==2 && !strcmp(argv[1],"lock")) return lock_status();
    if (argc!=3) return 2;
    int sig;
    if (!strcmp(argv[1],"count")) sig=0;
    else if (!strcmp(argv[1],"term")) sig=SIGTERM;
    else if (!strcmp(argv[1],"kill")) sig=SIGKILL;
    else return 2;
    for (size_t i=0;i<sizeof(engines)/sizeof(engines[0]);i++) {
        if (strcmp(argv[2],engines[i].name)) continue;
        if (sig && !engines[i].arg) return 2;
        return scan(&engines[i],sig);
    }
    return 2;
}
