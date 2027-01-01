// One Ichor for each profile. Whoever starts it again, by its icon or by a link in another program, means the one that
// runs: the new one gives it the addresses and ends. This comes before anything graphical starts.
#include <sys/socket.h>
#include <sys/un.h>
#define MOST_ASKED 65536

static int knocks = -1;  // where the one that runs hears about it

static gboolean make_dirs(void) {
    umask(0077);
    if (!data_dir) data_dir = g_build_filename(g_get_user_data_dir(), "ichor", NULL);
    if (!cache_dir) cache_dir = g_build_filename(g_get_user_cache_dir(), "ichor", NULL);
    return !g_mkdir_with_parents(data_dir, 0700) && !g_mkdir_with_parents(cache_dir, 0700);
}

// It lies in the profile, so another profile has another Ichor. A path that is too long for it means doing without.
static int door(struct sockaddr_un *at) {
    g_autofree char *path = g_build_filename(data_dir, ".open", NULL);
    *at = (struct sockaddr_un){ .sun_family = AF_UNIX };
    if (g_strlcpy(at->sun_path, path, sizeof at->sun_path) >= sizeof at->sun_path) return -1;
    return socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
}

// Only the one with the lock does this, so whatever lies there is from one that is gone.
static void open_door(void) {
    struct sockaddr_un at;
    int fd = door(&at);
    if (fd < 0) return;
    unlink(at.sun_path);
    if (bind(fd, (struct sockaddr *)&at, sizeof at) || listen(fd, 32) || fcntl(fd, F_SETFL, O_NONBLOCK)) close(fd);
    else knocks = fd;
}

enum { NOBODY, TAKEN };

// Tells the one that runs. Once it has all of it, it opens the pages even if it is too busy to say so at once.
static int knock(const char *words, size_t n) {
    struct sockaddr_un at;
    int fd = door(&at), result = NOBODY;
    if (fd < 0) return NOBODY;
    struct timeval wait = { .tv_sec = 5 };
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &wait, sizeof wait);
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &wait, sizeof wait);
    if (!connect(fd, (struct sockaddr *)&at, sizeof at)) {
        size_t done = 0;
        while (done < n) {
            ssize_t some = send(fd, words + done, n - done, MSG_NOSIGNAL);
            if (some <= 0) break;
            done += (size_t)some;
        }
        char answer;
        if (done == n && !shutdown(fd, SHUT_WR)) {
            ssize_t got = recv(fd, &answer, 1, 0);
            if (got == 1 || (got < 0 && (errno == EAGAIN || errno == EWOULDBLOCK))) result = TAKEN;
        }
    }
    close(fd);
    return result;
}

// The desktop's proof that the person asked for this start. GTK takes it out of the environment as soon as its library is
// loaded, before any code of ours runs, but what this process was started with stays readable here.
static char *start_token(void) {
    g_autofree char *all = NULL;
    gsize n = 0;
    if (!g_file_get_contents("/proc/self/environ", &all, &n, NULL)) return g_strdup("");
    for (int k = 0; k < 2; k++) {
        const char *name = k ? "DESKTOP_STARTUP_ID=" : "XDG_ACTIVATION_TOKEN=";
        for (const char *at = all; at < all + n; at += strlen(at) + 1) {
            const char *token = at + strlen(name);
            if (!g_str_has_prefix(at, name) || !*token || strlen(token) >= 512 || strchr(token, '\n') || !g_utf8_validate(token, -1, NULL)) continue;
            return g_strdup(token);
        }
    }
    return g_strdup("");
}

// `words` are addresses, one in each line. 1: this one is the browser. 0: the one that runs has taken them.
// -1: there is one, but it doesn't answer. One that is just closing leaves its place to this one.
int32_t ic_first(const uint8_t *words, size_t n) {
    if (!make_dirs() || n > MOST_ASKED - 1024) return 1;
    g_autofree char *token = start_token();
    g_autoptr(GString) all = g_string_new(token);
    g_string_append_c(all, '\n');
    g_string_append_len(all, (const char *)words, (gssize)n);
    for (gint64 end = g_get_monotonic_time() + 6 * G_USEC_PER_SEC; g_get_monotonic_time() < end; g_usleep(30000)) {
        if (take_lock() != 0) { open_door(); return 1; }
        if (knock(all->str, all->len) == TAKEN) return 0;
    }
    g_printerr("ichor: Ichor runs already, but doesn't answer\n");
    return -1;
}

// ---------------------------------------------------------------- the one that runs

typedef struct { int fd; GString *said; } Caller;

static gboolean on_said(int fd, GIOCondition why, gpointer data) {
    (void)why;
    Caller *c = data;
    char some[4096];
    ssize_t n = recv(fd, some, sizeof some, MSG_DONTWAIT);
    if (n < 0 && (errno == EAGAIN || errno == EINTR)) return G_SOURCE_CONTINUE;
    if (n > 0 && c->said->len + (size_t)n <= MOST_ASKED) { g_string_append_len(c->said, some, n); return G_SOURCE_CONTINUE; }
    if (n == 0 && g_utf8_validate(c->said->str, (gssize)c->said->len, NULL)) {
        push(EV_STARTED, 0, 0, 0, c->said->str);
        send(fd, "k", 1, MSG_NOSIGNAL | MSG_DONTWAIT);
    }
    close(fd);
    g_string_free(c->said, TRUE);
    g_free(c);
    return G_SOURCE_REMOVE;
}

static gboolean on_knock(int fd, GIOCondition why, gpointer data) {
    (void)why; (void)data;
    int one = accept4(fd, NULL, NULL, SOCK_CLOEXEC | SOCK_NONBLOCK);
    if (one < 0) return G_SOURCE_CONTINUE;
    struct ucred who = {0};
    socklen_t size = sizeof who;
    if (getsockopt(one, SOL_SOCKET, SO_PEERCRED, &who, &size) || who.uid != geteuid()) { close(one); return G_SOURCE_CONTINUE; }
    Caller *c = g_new(Caller, 1);
    *c = (Caller){ one, g_string_new(NULL) };
    g_unix_fd_add(one, G_IO_IN | G_IO_HUP | G_IO_ERR, on_said, c);
    return G_SOURCE_CONTINUE;
}

static void hear_knocks(void) { if (knocks >= 0) g_unix_fd_add(knocks, G_IO_IN, on_knock, NULL); }

// Brings the window to the front. `token` is the desktop's proof that the person asked for that in another program.
void ic_window_call(uint32_t id, const uint8_t *token, size_t n) {
    GtkWidget *w = WIDGET(id);
    g_autofree char *proof = DUP(token, n);
    if (!w || !GTK_IS_WINDOW(w)) return;
    if (*proof) gtk_window_set_startup_id(GTK_WINDOW(w), proof);
    gtk_window_present(GTK_WINDOW(w));
}
