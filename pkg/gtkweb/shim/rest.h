// What a page was up to: where its tab had been before, and how far down it was. Kept while the tab sleeps or is closed.
static GHashTable *kept;  // the number of the view -> its serialized state
static GHashTable *kept_typed;  // and what was typed in it

#include "trail.h"

void ic_view_keep(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    if (!v || !webkit_back_forward_list_get_current_item(webkit_web_view_get_back_forward_list(v))) return;
    WebKitWebViewSessionState *state = webkit_web_view_get_session_state(v);
    GBytes *bytes = webkit_web_view_session_state_serialize(state);
    webkit_web_view_session_state_unref(state);
    if (!kept) kept = g_hash_table_new_full(NULL, NULL, NULL, (GDestroyNotify)g_bytes_unref);
    if (bytes && g_bytes_get_size(bytes) <= 1024 * 1024) g_hash_table_replace(kept, DATA(id), bytes);
    else if (bytes) g_bytes_unref(bytes);
    if (!kept_typed) kept_typed = g_hash_table_new_full(NULL, NULL, NULL, g_free);
    if (typed_in(v)) g_hash_table_replace(kept_typed, DATA(id), g_strdup(typed_in(v)));
}

void ic_view_forget(uint32_t id) {
    if (kept) g_hash_table_remove(kept, DATA(id));
    if (kept_typed) g_hash_table_remove(kept_typed, DATA(id));
}

// Takes a new view to where the old one was: one from this run, or the way back on disk, which must lead to this address. 0
// when nothing is known about that.
int32_t ic_view_resume(uint32_t id, uint64_t trail, const uint8_t *url, size_t n) {
    WebKitWebView *v = VIEW(id);
    g_autofree char *wanted = DUP(url, n);
    GBytes *fresh = kept && v ? g_hash_table_lookup(kept, DATA(id)) : NULL;
    g_autoptr(GBytes) bytes = fresh ? g_bytes_ref(fresh) : v ? read_trail(trail) : NULL;
    WebKitWebViewSessionState *state = bytes ? webkit_web_view_session_state_new(bytes) : NULL;
    const char *typed = kept_typed ? g_hash_table_lookup(kept_typed, DATA(id)) : NULL;
    typed_back(v, typed ? g_strdup(typed) : fresh ? NULL : read_typed(trail));
    if (v) g_object_set_data(G_OBJECT(v), "ic-woken", v);
    ic_view_forget(id);
    if (!state) return 0;
    webkit_web_view_restore_session_state(v, state);
    webkit_web_view_session_state_unref(state);
    WebKitBackForwardListItem *here = webkit_back_forward_list_get_current_item(webkit_web_view_get_back_forward_list(v));
    if (!fresh && here && g_strcmp0(webkit_back_forward_list_item_get_uri(here), wanted)) return 0;
    g_object_set_data(G_OBJECT(v), "ic-resumed", here);
    if (here) webkit_web_view_go_to_back_forward_list_item(v, here);
    return here != NULL;
}

// Whether something goes on in a page that must not just end: typed words, an answer to a form, sound, or a camera, microphone
// or screen it uses.
int32_t ic_busy(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    return v && (g_object_get_data(G_OBJECT(v), "ic-held") || g_object_get_data(G_OBJECT(v), "ic-sent") ||
                 webkit_web_view_is_playing_audio(v) ||
                 webkit_web_view_get_camera_capture_state(v) != WEBKIT_MEDIA_CAPTURE_STATE_NONE ||
                 webkit_web_view_get_microphone_capture_state(v) != WEBKIT_MEDIA_CAPTURE_STATE_NONE ||
                 webkit_web_view_get_display_capture_state(v) != WEBKIT_MEDIA_CAPTURE_STATE_NONE);
}

// Drop the view without navigating it. WebKit can still be completing a
// window.open request or using the same renderer for a related page.
void ic_view_end(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    if (!v) return;
    g_signal_handlers_disconnect_matched(v, G_SIGNAL_MATCH_DATA, 0, 0, NULL, NULL, DATA(id));
    ic_drop(id);
}

static gboolean shares(WebKitWebView *v, gpointer one) {
    GtkWidget *w = one;
    if (!WEBKIT_IS_WEB_VIEW(w) || w == GTK_WIDGET(v)) return FALSE;
    gpointer theirs = g_object_get_data(G_OBJECT(w), "ic-engine");
    // One that was just opened by a page has not said yet which process it is in.
    return theirs == g_object_get_data(G_OBJECT(v), "ic-engine") || (!theirs && g_object_get_data(G_OBJECT(w), "ic-related"));
}

// Whether what is swapped out stays in memory, only smaller. To a disk it would be slow, and wear it out. zswap can still
// move old pieces to its disk later, so that is nothing for private tabs.
static gboolean swap_is_memory(gboolean private) {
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
    if (!there || squeezed || private) return squeezed;
    return g_file_get_contents("/sys/module/zswap/parameters/enabled", &front, NULL, NULL) && *front == 'Y';
}

static gboolean in_sight_with(WebKitWebView *v) {
    GHashTableIter all;
    gpointer one;
    g_hash_table_iter_init(&all, g_objects);
    while (g_hash_table_iter_next(&all, NULL, &one)) if (shares(v, one) && gtk_widget_get_mapped(one)) return TRUE;
    return gtk_widget_get_mapped(GTK_WIDGET(v));
}

// The memory of a page nobody sees goes into compressed swap, see blocker/squeeze.h. The page stays as it is and goes on.
// Not while it plays or records, because then it needs what it has.
int32_t ic_view_squeeze(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    if (!v || !page_module || !g_object_get_data(G_OBJECT(v), "ic-engine") || webkit_web_view_is_playing_audio(v) ||
        webkit_web_view_get_camera_capture_state(v) != WEBKIT_MEDIA_CAPTURE_STATE_NONE ||
        webkit_web_view_get_microphone_capture_state(v) != WEBKIT_MEDIA_CAPTURE_STATE_NONE ||
        webkit_web_view_get_display_capture_state(v) != WEBKIT_MEDIA_CAPTURE_STATE_NONE || in_sight_with(v) ||
        !swap_is_memory(webkit_network_session_is_ephemeral(webkit_web_view_get_network_session(v)))) return 0;
    webkit_web_view_send_message_to_page(v, webkit_user_message_new("ichor-squeeze", NULL), NULL, NULL, NULL);
    return 1;
}

// A tab goes to sleep behind the others. The engine would keep its process for the next visit to this site,
// with all its memory, so that ends as well, unless another page lives in it. A page on the screen gets its time to say goodbye.
void ic_view_rest(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    if (!v) return;
    gboolean alone = g_object_get_data(G_OBJECT(v), "ic-engine") && !gtk_widget_get_mapped(GTK_WIDGET(v));
    GHashTableIter all;
    gpointer one;
    g_hash_table_iter_init(&all, g_objects);
    while (alone && g_hash_table_iter_next(&all, NULL, &one)) alone = !shares(v, one);
    if (waiting) g_hash_table_iter_init(&all, waiting);
    while (alone && waiting && g_hash_table_iter_next(&all, NULL, &one)) alone = !shares(v, one);
    g_signal_handlers_disconnect_matched(v, G_SIGNAL_MATCH_DATA, 0, 0, NULL, NULL, DATA(id));
    if (alone) webkit_web_view_terminate_web_process(v);
    ic_drop(id);
}
