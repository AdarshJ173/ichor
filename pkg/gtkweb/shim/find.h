// Words in a page. EV_FOUND says in how many places they are, 0 for none.
static void on_found(WebKitFindController *f, guint n, gpointer id) {
    (void)f;
    push(EV_FOUND, ID(id), n, 0, NULL);
}

static void on_missed(WebKitFindController *f, gpointer id) {
    (void)f;
    push(EV_FOUND, ID(id), 0, 0, NULL);
}

// A new search with `step` 0, the next place with 1, the one before with -1. No words end it.
void ic_find(uint32_t id, const uint8_t *text, size_t n, int32_t step) {
    WebKitWebView *web = VIEW(id);
    if (!web) return;
    g_autofree char *words = DUP(text, n);
    if (find_in_pdf(web, words, step)) return;
    WebKitFindController *f = webkit_web_view_get_find_controller(web);
    if (!g_object_get_data(G_OBJECT(f), "ic-wired")) {
        g_object_set_data(G_OBJECT(f), "ic-wired", f);
        g_signal_connect(f, "found-text", G_CALLBACK(on_found), DATA(id));
        g_signal_connect(f, "failed-to-find-text", G_CALLBACK(on_missed), DATA(id));
    }
    if (!n) webkit_find_controller_search_finish(f);
    else if (step > 0) webkit_find_controller_search_next(f);
    else if (step < 0) webkit_find_controller_search_previous(f);
    else webkit_find_controller_search(f, words, WEBKIT_FIND_OPTIONS_CASE_INSENSITIVE | WEBKIT_FIND_OPTIONS_WRAP_AROUND, 1000);
}
