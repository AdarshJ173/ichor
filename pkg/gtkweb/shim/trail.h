// The way back of a tab on disk, so that it is still there after a restart: one small file for each tab, read when that tab
// is opened. The engine's own state also has what was sent in forms, a password among it, and what was typed on a page.
// Neither goes to disk, so it is written anew without them. A format nobody here knows is not written at all.
// What the person typed and never sent has a file of its own beside it, without secrets. See ui/held.js.
#define TRAIL_BODY "(sa(uaysxmxmds))"
#define TRAIL_FRAME "(ssssasmayxx(ii)dm" TRAIL_BODY "av)"
#define TRAIL_STATE "(qa(s" TRAIL_FRAME "mtu)mu)"
#define TRAIL_VERSION 3
#define TRAIL_MOST (256 * 1024)

enum { TRAIL_TYPED = 4, TRAIL_SENT = 10, TRAIL_BELOW = 11, TRAIL_PARTS = 12 };

static GVariant *unsent(GVariant *frame, guint depth) {
    GVariant *parts[TRAIL_PARTS];
    for (gsize i = 0; i < TRAIL_PARTS; i++) parts[i] = i == TRAIL_TYPED || i == TRAIL_SENT || i == TRAIL_BELOW ? NULL : g_variant_get_child_value(frame, i);
    parts[TRAIL_TYPED] = g_variant_ref_sink(g_variant_new_strv(NULL, 0));
    parts[TRAIL_SENT] = g_variant_ref_sink(g_variant_new_maybe(G_VARIANT_TYPE(TRAIL_BODY), NULL));
    g_autoptr(GVariant) below = g_variant_get_child_value(frame, TRAIL_BELOW);
    GVariantBuilder kids;
    g_variant_builder_init(&kids, G_VARIANT_TYPE("av"));
    for (gsize i = 0; depth < 8 && i < g_variant_n_children(below); i++) {
        g_autoptr(GVariant) box = g_variant_get_child_value(below, i);
        g_autoptr(GVariant) kid = g_variant_get_variant(box);
        if (g_variant_is_of_type(kid, G_VARIANT_TYPE(TRAIL_FRAME))) g_variant_builder_add_value(&kids, g_variant_new_variant(unsent(kid, depth + 1)));
    }
    parts[TRAIL_BELOW] = g_variant_ref_sink(g_variant_builder_end(&kids));
    GVariant *clean = g_variant_new_tuple(parts, TRAIL_PARTS);
    for (gsize i = 0; i < TRAIL_PARTS; i++) g_variant_unref(parts[i]);
    return clean;
}

static GBytes *for_disk(GBytes *state) {
    g_autoptr(GVariant) all = g_variant_ref_sink(g_variant_new_from_bytes(G_VARIANT_TYPE(TRAIL_STATE), state, FALSE));
    if (!g_variant_is_normal_form(all)) return NULL;
    g_autoptr(GVariant) version = g_variant_get_child_value(all, 0), items = g_variant_get_child_value(all, 1), at = g_variant_get_child_value(all, 2);
    if (g_variant_get_uint16(version) != TRAIL_VERSION) return NULL;
    GVariantBuilder list;
    g_variant_builder_init(&list, G_VARIANT_TYPE("a(s" TRAIL_FRAME "mtu)"));
    for (gsize i = 0; i < g_variant_n_children(items); i++) {
        g_autoptr(GVariant) item = g_variant_get_child_value(items, i);
        g_autoptr(GVariant) title = g_variant_get_child_value(item, 0), frame = g_variant_get_child_value(item, 1),
                            inside = g_variant_get_child_value(item, 2), outside = g_variant_get_child_value(item, 3);
        GVariant *parts[] = {title, unsent(frame, 0), inside, outside};
        g_variant_builder_add_value(&list, g_variant_new_tuple(parts, G_N_ELEMENTS(parts)));
    }
    GVariant *parts[] = {version, g_variant_builder_end(&list), at};
    g_autoptr(GVariant) clean = g_variant_ref_sink(g_variant_new_tuple(parts, G_N_ELEMENTS(parts)));
    return g_variant_get_data_as_bytes(clean);
}

static char *trail_path(uint64_t trail) {
    g_autofree char *name = g_strdup_printf("%" G_GUINT64_FORMAT, trail);
    return g_build_filename(data_dir, "trails", name, NULL);
}

static char *typed_path(uint64_t trail) {
    g_autofree char *path = trail_path(trail);
    return g_strconcat(path, ".typed", NULL);
}

// One after the other, in the order they were asked for, and never in the way of the window.
typedef struct { char *path; GBytes *bytes; char **keep; } Trail;

static void write_trail(gpointer job, gpointer unused) {
    (void)unused;
    Trail *t = job;
    if (t->keep) {
        g_autoptr(GDir) folder = g_dir_open(t->path, 0, NULL);
        for (const char *name; folder && (name = g_dir_read_name(folder));) {
            g_autofree char *file = g_build_filename(t->path, name, NULL);
            g_autofree char *number = g_strndup(name, strlen(name) - (g_str_has_suffix(name, ".typed") ? 6 : 0));
            if (!g_strv_contains((const char *const *)t->keep, number)) unlink(file);
        }
    } else if (t->bytes) {
        // A computer that loses power may leave an empty file. Then the tab comes back by its address alone.
        g_autofree char *folder = g_path_get_dirname(t->path), *fresh = g_strconcat(t->path, ".new", NULL);
        gsize n;
        const char *bytes = g_bytes_get_data(t->bytes, &n);
        g_mkdir(folder, 0700);
        unlink(fresh);
        if (!g_file_set_contents_full(fresh, bytes, (gssize)n, G_FILE_SET_CONTENTS_NONE, 0600, NULL) || rename(fresh, t->path)) unlink(fresh);
    } else unlink(t->path);
    g_free(t->path);
    g_clear_pointer(&t->bytes, g_bytes_unref);
    g_strfreev(t->keep);
    g_free(t);
}

static GThreadPool *trail_writer;

static void later(char *path, GBytes *bytes, char **keep) {
    Trail *t = g_new0(Trail, 1);
    t->path = path; t->bytes = bytes; t->keep = keep;
    if (!trail_writer) trail_writer = g_thread_pool_new(write_trail, NULL, 1, TRUE, NULL);
    g_thread_pool_push(trail_writer, t, NULL);
}

void ic_trail_drop(uint64_t trail) {
    if (!trail) return;
    later(trail_path(trail), NULL, NULL);
    later(typed_path(trail), NULL, NULL);
}

// Writes the way back of a view under a number, a new one for 0. Returns the number it is kept under now, or 0.
uint64_t ic_trail_save(uint32_t id, uint64_t trail) {
    WebKitWebView *v = VIEW(id);
    if (!v || !webkit_back_forward_list_get_current_item(webkit_web_view_get_back_forward_list(v))) return trail;
    WebKitWebViewSessionState *state = webkit_web_view_get_session_state(v);
    g_autoptr(GBytes) all = webkit_web_view_session_state_serialize(state);
    webkit_web_view_session_state_unref(state);
    GBytes *clean = all ? for_disk(all) : NULL;
    if (clean && g_bytes_get_size(clean) > TRAIL_MOST) g_clear_pointer(&clean, g_bytes_unref);
    if (!clean) { ic_trail_drop(trail); return 0; }
    // Short enough for every reader of JSON.
    while (!trail) trail = (((uint64_t)g_random_int() << 32) | g_random_int()) >> 11;
    later(trail_path(trail), clean, NULL);
    const char *typed = typed_in(v);
    later(typed_path(trail), typed && strlen(typed) <= TRAIL_MOST ? g_bytes_new(typed, strlen(typed)) : NULL, NULL);
    return trail;
}

// Only these numbers, one in a line, belong to a tab.
void ic_trail_sweep(const uint8_t *numbers, size_t n) {
    g_autofree char *lines = DUP(numbers, n);
    char *folder = g_build_filename(data_dir, "trails", NULL);
    if (g_file_test(folder, G_FILE_TEST_IS_DIR)) later(folder, NULL, g_strsplit(lines, "\n", -1)); else g_free(folder);
}

// Ichor ends: what was asked for has to be there first.
void ic_trail_finish(void) {
    if (trail_writer) g_thread_pool_free(g_steal_pointer(&trail_writer), FALSE, TRUE);
}

static GBytes *read_small(char *name) {
    g_autofree char *path = name;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    struct stat st;
    GBytes *all = NULL;
    if (fd >= 0 && fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0 && st.st_size <= TRAIL_MOST) {
        guint8 *bytes = g_malloc((gsize)st.st_size);
        if (read(fd, bytes, (size_t)st.st_size) == st.st_size) all = g_bytes_new_take(bytes, (gsize)st.st_size); else g_free(bytes);
    }
    if (fd >= 0) close(fd);
    return all;
}

static GBytes *read_trail(uint64_t trail) { return trail ? read_small(trail_path(trail)) : NULL; }

static char *read_typed(uint64_t trail) {
    gsize n;
    GBytes *all = trail ? read_small(typed_path(trail)) : NULL;
    if (!all) return NULL;
    g_autofree char *bytes = g_bytes_unref_to_data(all, &n);
    return g_utf8_validate(bytes, (gssize)n, NULL) ? g_strndup(bytes, n) : NULL;
}
