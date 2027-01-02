// Only fixed profile files cross this boundary. No page can choose a path.
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>

static char *profile_file(uint32_t which) {
    static const char *const names[] = {"session.json", "library.json", "preferences.json", "hidden.json", "downloads.json", "todo.json", "reminders.json", "history.tsv", "flags.json", "sync.json"};
    return which < G_N_ELEMENTS(names) ? g_build_filename(data_dir, names[which], NULL) : NULL;
}

// One writer per profile, for both session.json and the engine's website store.
// 0 when another Ichor has it, -1 when it can't be opened at all.
static int take_lock(void) {
    static int locked = -1;
    if (locked >= 0) return 1;
    g_autofree char *path = g_build_filename(data_dir, ".lock", NULL);
    int fd = open(path, O_CREAT | O_CLOEXEC | O_NOFOLLOW | O_RDWR, 0600);
    if (fd < 0 || flock(fd, LOCK_EX | LOCK_NB) != 0) {
        int why = errno;
        if (fd >= 0) close(fd);
        return why == EWOULDBLOCK ? 0 : -1;
    }
    locked = fd;
    sweep_jars();
    return 1;
}

int32_t ic_lock_profile(void) {
    if (take_lock() == 1) return 1;
    g_printerr("ichor: profile in use or inaccessible\n");
    return 0;
}

// Treat an unreadable, oversized or empty file differently from a first visit.
int32_t ic_profile_exists(uint32_t which) {
    g_autofree char *path = profile_file(which);
    struct stat st;
    return path && (lstat(path, &st) == 0 || errno != ENOENT);
}

// A small first call returns the required length if the destination is too small.
uint64_t ic_read_profile(uint32_t which, uint8_t *out, size_t n) {
    g_autofree char *path = profile_file(which);
    if (!path) return 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return 0;
    struct stat st;
    size_t size = 0;
    if (fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0 && st.st_size <= 8 * 1024 * 1024) {
        size = (size_t)st.st_size;
        if (size <= n) {
            size_t pos = 0;
            while (pos < size) {
                ssize_t count = read(fd, out + pos, size - pos);
                if (count < 0 && errno == EINTR) continue;
                if (count <= 0) { size = 0; break; }
                pos += (size_t)count;
            }
        }
    }
    close(fd);
    return size;
}

int32_t ic_write_profile(uint32_t which, const uint8_t *json, size_t n) {
    g_autofree char *path = profile_file(which);
    if (!path || !n || n > 8 * 1024 * 1024) return 0;
    g_autoptr(GError) error = NULL;
    if (g_file_set_contents_full(path, (const char *)json, (gssize)n, G_FILE_SET_CONTENTS_CONSISTENT, 0600, &error)) return 1;
    g_printerr("ichor: couldn't save profile: %s\n", error->message);
    return 0;
}

// Adds lines at the end. What a crash cuts off is only the last of them.
int32_t ic_append_profile(uint32_t which, const uint8_t *lines, size_t n) {
    g_autofree char *path = profile_file(which);
    int fd = path && n && n <= 1024 * 1024 ? open(path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC | O_NOFOLLOW, 0600) : -1;
    if (fd < 0) return n == 0;
    ssize_t done = write(fd, lines, n);
    return close(fd) == 0 && done == (ssize_t)n;
}

// Puts a file nobody could read aside, so that nothing writes over it. Returns whether there was one.
int32_t ic_keep_profile(uint32_t which) {
    g_autofree char *path = profile_file(which), *aside = path ? g_strdup_printf("%s.kept-%ld", path, (long)(g_get_real_time() / G_USEC_PER_SEC)) : NULL;
    return path && !g_file_test(aside, G_FILE_TEST_EXISTS) && rename(path, aside) == 0;
}
