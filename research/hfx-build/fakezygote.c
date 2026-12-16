/* Fake Android secondary (32-bit) zygote for redroid-arm64 without zygote32.
 *
 * Speaks the real ZygoteConnection protocol (frameworks/base ZygoteProcess.java):
 *   client -> server:  "<argc>\n" then argc argument lines
 *   server -> client:  DataInputStream (big-endian):
 *       --query-abi-list : int32 byteLen + ASCII bytes  (must contain armeabi-v7a
 *                          so ZygoteState.matches("armeabi-v7a") succeeds)
 *       --get-pid        : int32 byteLen + ASCII pid
 *       all other cmds   : int32 status (0 = OK); --boot-completed result is
 *                          ignored by the client but the 4 bytes must arrive.
 *
 * Handles multiple concurrent connections with poll() because system_server may
 * die/reconnect while an older half-open connection is idle.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
#include <poll.h>
#include <errno.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>

#define MAXCONN 16
#define LINEBUF 8192
#define MAXARGS 16

struct conn {
    int fd;                 /* -1 = free slot */
    int argc;               /* -1 = waiting for argc line */
    int got;                /* arg lines collected so far */
    char args[MAXARGS][LINEBUF];
    char buf[LINEBUF];
    size_t have;
};

static struct conn conns[MAXCONN];

static void send_int(int fd, int v) {
    unsigned char b[4] = {
        (unsigned char)((v >> 24) & 0xff), (unsigned char)((v >> 16) & 0xff),
        (unsigned char)((v >> 8) & 0xff),  (unsigned char)(v & 0xff)
    };
    ssize_t w = write(fd, b, 4);
    (void)w;
}

static void send_str(int fd, const char *s) {
    int n = (int)strlen(s);
    send_int(fd, n);
    if (n > 0) {
        ssize_t w = write(fd, s, (size_t)n);
        (void)w;
    }
}

static FILE *glog;

static void dispatch(struct conn *c) {
    char all[LINEBUF];
    all[0] = '\0';
    for (int i = 0; i < c->got; i++) {
        strncat(all, c->args[i], sizeof(all) - strlen(all) - 1);
        strncat(all, " ", sizeof(all) - strlen(all) - 1);
    }
    if (glog) { fprintf(glog, "CMD: %s\n", all); fflush(glog); }

    if (strstr(all, "--query-abi-list")) {
        send_str(c->fd, "armeabi-v7a,armeabi");
    } else if (strstr(all, "--get-pid")) {
        send_str(c->fd, "1234");
    } else if (strstr(all, "--boot-completed")) {
        /* handleBootCompleted(): writeInt(0) only */
        send_int(c->fd, 0);
    } else if (strstr(all, "--setuid=") || strstr(all, "--runtime-args") ||
               strstr(all, "--target-sdk-version=")) {
        /* Fork/start command: real zygote replies int32 pid + bool usingWrapper.
         * We cannot fork a 32-bit process, so report fork failure (-1); the
         * client throws ZygoteStartFailedEx("fork() failed") after reading both
         * fields, which fails the start cleanly instead of hanging AMS. */
        send_int(c->fd, -1);
        {
            unsigned char z = 0;
            ssize_t w = write(c->fd, &z, 1);
            (void)w;
        }
        if (glog) { fprintf(glog, "  -> replied fork-fail (-1, false)\n"); fflush(glog); }
    } else {
        /* Single-int reply commands (api-denylist, hidden-api rates, usap
         * status, preload...): stateChangeWithUsapPoolReset writes writeInt(0). */
        send_int(c->fd, 0);
    }
    c->argc = -1;
    c->got = 0;
}

/* Consume complete lines from c->buf; dispatch each complete command. */
static void process(struct conn *c) {
    size_t i = 0;
    while (i < c->have) {
        char *nl = memchr(c->buf + i, '\n', c->have - i);
        if (!nl) break;
        size_t rawlen = (size_t)(nl - (c->buf + i));
        size_t linelen = rawlen;
        if (linelen > 0 && c->buf[i + linelen - 1] == '\r') linelen--;
        if (linelen >= LINEBUF) linelen = LINEBUF - 1;
        char line[LINEBUF];
        memcpy(line, c->buf + i, linelen);
        line[linelen] = '\0';
        i += rawlen + 1;

        if (c->argc < 0) {
            c->argc = atoi(line);
            c->got = 0;
            if (c->argc < 0) c->argc = 0;
            if (c->argc > MAXARGS) c->argc = MAXARGS;
            if (c->argc == 0) dispatch(c);
        } else {
            snprintf(c->args[c->got], LINEBUF, "%s", line);
            c->got++;
            if (c->got >= c->argc) dispatch(c);
        }
    }
    if (i > 0) {
        memmove(c->buf, c->buf + i, c->have - i);
        c->have -= i;
    }
}

int main(void) {
    signal(SIGPIPE, SIG_IGN);
    glog = fopen("/data/fakezygote.log", "a");
    const char *path = "/dev/socket/zygote_secondary";
    unlink(path);
    int ls = socket(AF_UNIX, SOCK_STREAM, 0);
    if (ls < 0) { perror("socket"); return 1; }
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, path, sizeof(addr.sun_path) - 1);
    if (bind(ls, (struct sockaddr *)&addr, sizeof(addr)) < 0) { perror("bind"); return 1; }
    chmod(path, 0666);
    if (listen(ls, 16) < 0) { perror("listen"); return 1; }
    for (int i = 0; i < MAXCONN; i++) conns[i].fd = -1;
    fprintf(stderr, "fake zygote_secondary (protocol-aware) listening on %s\n", path);

    for (;;) {
        struct pollfd pfds[MAXCONN + 1];
        pfds[0].fd = ls;
        pfds[0].events = POLLIN;
        int n = 1;
        int idxmap[MAXCONN + 1];
        for (int i = 0; i < MAXCONN; i++) {
            if (conns[i].fd >= 0) {
                pfds[n].fd = conns[i].fd;
                pfds[n].events = POLLIN;
                idxmap[n] = i;
                n++;
            }
        }
        if (poll(pfds, (nfds_t)n, -1) < 0) {
            if (errno == EINTR) continue;
            perror("poll");
            break;
        }
        if (pfds[0].revents & POLLIN) {
            int cfd = accept(ls, NULL, NULL);
            if (cfd >= 0) {
                int slot = -1;
                for (int i = 0; i < MAXCONN; i++)
                    if (conns[i].fd < 0) { slot = i; break; }
                if (slot < 0) {
                    close(cfd); /* table full: drop */
                } else {
                    conns[slot].fd = cfd;
                    conns[slot].argc = -1;
                    conns[slot].got = 0;
                    conns[slot].have = 0;
                }
            }
        }
        for (int p = 1; p < n; p++) {
            if (!(pfds[p].revents & (POLLIN | POLLHUP | POLLERR))) continue;
            struct conn *c = &conns[idxmap[p]];
            if (pfds[p].revents & (POLLHUP | POLLERR)) {
                close(c->fd); c->fd = -1; continue;
            }
            ssize_t r = read(c->fd, c->buf + c->have, sizeof(c->buf) - c->have - 1);
            if (r <= 0) {
                close(c->fd); c->fd = -1; continue;
            }
            c->have += (size_t)r;
            if (c->have >= sizeof(c->buf) - 1) {
                /* pathologically large line: drop connection rather than overflow */
                close(c->fd); c->fd = -1; continue;
            }
            process(c);
        }
    }
    return 0;
}
