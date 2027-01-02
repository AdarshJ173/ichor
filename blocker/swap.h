// Whether what is swapped out stays in memory, only smaller. To a disk it would be slow, and wear it out. zswap can still
// move old pieces to its disk later, so that is nothing for private tabs. Used by the browser and by the engine.
#pragma once
#include <glib.h>
#include <stdio.h>

static gboolean swap_is_memory(gboolean private_tab) {
    g_autofree char *all = NULL, *front = NULL;
    if (!g_file_get_contents("/proc/swaps", &all, NULL, NULL)) return FALSE;
    g_auto(GStrv) lines = g_strsplit(all, "\n", -1);
    gboolean there = FALSE, squeezed = FALSE;
    int most = G_MININT;
    for (char **line = lines[0] ? lines + 1 : lines; *line; line++) {
        char name[256];
        guint64 size, used;
        int first;
        if (sscanf(*line, "%255s %*s %" G_GUINT64_FORMAT " %" G_GUINT64_FORMAT " %d", name, &size, &used, &first) != 4) continue;
        there = TRUE;
        // The kernel fills the first one before it touches the next.
        if (first < most) continue;
        most = first;
        squeezed = g_str_has_prefix(name, "/dev/zram") && used < size / 10 * 9;
    }
    if (!there || squeezed || private_tab) return squeezed;
    return g_file_get_contents("/sys/module/zswap/parameters/enabled", &front, NULL, NULL) && *front == 'Y';
}
