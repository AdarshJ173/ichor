// A page nobody looks at still holds all of its memory. When swap is compressed memory (zram, or zswap in front of a disk)
// the page can move there: nothing of it is lost, it takes a fraction of the room, and what is needed again comes back by
// itself, a few kilobytes at a time. Only the process itself may ask for that, so it happens in here. The browser decides
// when: see ic_view_squeeze.
#include <stdio.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>

#ifndef MADV_PAGEOUT
#define MADV_PAGEOUT 21
#endif

typedef struct { unsigned long from, to; } Range;

// What belongs to this process alone: its heaps, and the data of every library. Code is shared and stays.
static GArray *own_memory(void) {
    GArray *all = g_array_new(FALSE, FALSE, sizeof(Range));
    FILE *maps = fopen("/proc/self/maps", "re");
    char line[4200];
    Range before = { 0, 0 };
    unsigned long file_before = 0;
    while (maps && fgets(line, sizeof line, maps)) {
        Range r;
        unsigned long file = 0;
        char may[5] = "";
        int name = 0;
        if (sscanf(line, "%lx-%lx %4s %*s %*s %lu %n", &r.from, &r.to, may, &file, &name) < 4 || may[3] != 'p') continue;
        gboolean writes = may[1] == 'w';
        if (writes && name && (g_str_has_prefix(line + name, "[stack") || g_str_has_prefix(line + name, "[v"))) continue;
        // Tables the loader has filled in and then closed stand right before a library's data.
        if (writes && file && file == file_before && before.to == r.from) g_array_append_val(all, before);
        before = r;
        file_before = !strncmp(may, "r--", 3) ? file : 0;
        if (writes) g_array_append_val(all, r);
    }
    if (maps) fclose(maps);
    return all;
}

static int squeezing;

static gpointer squeeze(gpointer unused) {
    // It has time.
    setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), 19);
    g_autoptr(GArray) all = own_memory();
    // In pieces: while the kernel works on one, the page can't get more memory.
    const unsigned long piece = 4ul << 20;
    for (guint i = 0; i < all->len; i++) {
        Range r = g_array_index(all, Range, i);
        for (unsigned long at = r.from; at < r.to; at += piece) madvise((void *)at, MIN(piece, r.to - at), MADV_PAGEOUT);
    }
    g_atomic_int_set(&squeezing, 0);
    return unused;
}

static void start_squeeze(void) {
    if (!g_atomic_int_compare_and_exchange(&squeezing, 0, 1)) return;
    GThread *t = g_thread_try_new("squeeze", squeeze, NULL, NULL);
    if (t) g_thread_unref(t);
    else g_atomic_int_set(&squeezing, 0);
}
