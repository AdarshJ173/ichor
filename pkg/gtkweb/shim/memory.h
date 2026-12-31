// The kernel says when programs have to wait for memory. That alone can be the fault of one program with a limit of its own,
// so it only counts while there is really little left on this computer.

// This affects Ichor's response to Linux pressure events, never global VM settings.
static int memory_low = 12;
void ic_early_sleep(int32_t on) { memory_low = on ? 20 : 12; }

static int pretended = -1;  // for tests

static guint64 amount(const char *text, const char *name) {
    const char *at = strstr(text, name);
    return at ? g_ascii_strtoull(at + strlen(name), NULL, 10) : 0;
}

// How much of its memory this computer can still give away, in percent.
int32_t ic_memory_left(void) {
    if (pretended >= 0) return pretended;
    g_autofree char *text = NULL;
    if (!g_file_get_contents("/proc/meminfo", &text, NULL, NULL)) return 100;
    guint64 all = amount(text, "MemTotal:"), left = amount(text, "MemAvailable:");
    return all ? (int32_t)(left * 100 / all) : 100;
}

static gboolean look_at_memory(gpointer unused) {
    (void)unused;
    if (ic_memory_left() < memory_low) push(EV_SHORT, 0, 0, 0, NULL);
    return G_SOURCE_CONTINUE;
}

static gboolean on_pressure(int fd, GIOCondition why, gpointer unused) {
    (void)fd;
    return why & G_IO_ERR ? G_SOURCE_REMOVE : look_at_memory(unused);
}

void ic_watch_memory(void) {
    static const char when[] = "some 150000 2000000";  // 0.15 s of waiting within 2 s
    int fd = open("/proc/pressure/memory", O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (fd >= 0 && write(fd, when, sizeof when) == (ssize_t)sizeof when) { g_unix_fd_add(fd, G_IO_PRI | G_IO_ERR, on_pressure, NULL); return; }
    if (fd >= 0) close(fd);
    // An older kernel can't say it by itself. A look now and then costs next to nothing.
    g_timeout_add_seconds(5, look_at_memory, NULL);
}

// Only in tests: as if this much were left, in percent.
void ic_memory_pretend(int32_t left) { pretended = left; look_at_memory(NULL); }
