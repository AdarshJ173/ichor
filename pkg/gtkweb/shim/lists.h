// Shared by GTK and the sandboxed extension. The updater writes by rename, so a live
// mapping is immutable. The first 32 bytes detect truncation and disk corruption.
#pragma once
#include <fcntl.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <openssl/sha.h>

static GMappedFile *checked_list(const char *dir, const char *file, gsize unit) {
    if (!dir || !*dir) return NULL;
    g_autofree char *path = g_build_filename(dir, file, NULL);
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return NULL;
    struct stat st;
    GMappedFile *map = NULL;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_uid == geteuid() && !(st.st_mode & 0022) &&
        st.st_size > 32 && st.st_size <= 32 + 64 * 1024 * 1024 && (st.st_size - 32) % unit == 0)
        map = g_mapped_file_new_from_fd(fd, FALSE, NULL);
    close(fd);
    if (!map) return NULL;
    gsize n = g_mapped_file_get_length(map);
    const guint8 *p = (const guint8 *)g_mapped_file_get_contents(map);
    guint8 sum[32];
    if (n != (gsize)st.st_size || !SHA256(p + 32, n - 32, sum) || memcmp(sum, p, 32)) {
        g_mapped_file_unref(map);
        return NULL;
    }
    return map;
}

// A compact, sorted list of exact hostnames, independent of the ad-blocker switch.
static GMappedFile *reports;

static void read_reports(const char *dir) {
    GMappedFile *next = checked_list(dir, "hosts.bin", 16);
    if (!next) return;
    g_clear_pointer(&reports, g_mapped_file_unref);
    reports = next;
}

static int compare_host(const void *a, const void *b) { return memcmp(a, b, 16); }

static gboolean reported_site(const char *url) {
    if (!reports || !url || !(g_str_has_prefix(url, "https://") || g_str_has_prefix(url, "http://"))) return FALSE;
    g_autoptr(GUri) uri = g_uri_parse(url, G_URI_FLAGS_ENCODED | G_URI_FLAGS_PARSE_RELAXED, NULL);
    const char *host = uri ? g_uri_get_host(uri) : NULL;
    if (!host || !*host) return FALSE;
    g_autofree char *lower = g_ascii_strdown(host, -1);
    gsize n = strlen(lower);
    while (n && lower[n - 1] == '.') n--;
    guint8 sum[32];
    if (!n || !SHA256((const guint8 *)lower, n, sum)) return FALSE;
    return bsearch(sum, g_mapped_file_get_contents(reports) + 32,
                   (g_mapped_file_get_length(reports) - 32) / 16, 16, compare_host) != NULL;
}
