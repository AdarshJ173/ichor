// The reading view, see ui/reader.js. Mozilla's Readability finds the article. Nothing of it is in a page before somebody
// asks, but for a short look, once a page is there, whether it has an article at all.
static const char read_look[] = {
#embed "ui/readability/Readability-readerable.js" suffix(,)
    '\n', 'r', 'e', 't', 'u', 'r', 'n', ' ', 'i', 's', 'P', 'r', 'o', 'b', 'a', 'b', 'l', 'y', 'R', 'e', 'a', 'd', 'e', 'r', 'a', 'b', 'l', 'e', '(', 'd', 'o', 'c', 'u', 'm', 'e', 'n', 't', ')', 0
};
static const char read_turn[] = {
#embed "ui/readability/Readability.js" suffix(,)
    '\n',
#embed "ui/reader.js" suffix(,)
    0
};
static const char read_style[] = {
#embed "ui/reader.css" suffix(,)
    0
};

// 0 looks for an article, 1 goes to the reading view and back, 2 the same on black.
void ic_view_read(uint32_t id, int32_t what, int64_t token) {
    WebKitWebView *v = VIEW(id);
    if (!v) return;
    GVariantDict with;
    g_variant_dict_init(&with, NULL);
    if (what) {
        g_variant_dict_insert(&with, "black", "s", what == 2 ? "black" : "");
        g_variant_dict_insert(&with, "style", "s", read_style);
        // As long as the view is there WebKit must keep the world it lives in.
        webkit_user_content_manager_register_script_message_handler(webkit_web_view_get_user_content_manager(v), "ichor", "io.ichor.reader");
    }
    Ask *ask = g_new(Ask, 1);
    *ask = (Ask){ id, token };
    webkit_web_view_call_async_javascript_function(v, what ? read_turn : read_look, -1, g_variant_dict_end(&with), what ? "io.ichor.reader" : PAGE_WORLD, NULL, NULL, on_turn, ask);
}
