// What would be lost, or done twice, if a page ended now and were loaded again later.

// The page says when the person typed something they haven't sent, and when that is over. See ui/held.js. What it was comes
// along as text, except for secrets: "ic-typed" is what is in the page now, "ic-typed-back" what goes back into it. Which of it
// may be written to disk is decided where the tab's way back is.
static void on_filled(GObject *v, GAsyncResult *res, gpointer unused) {
    (void)unused;
    g_autoptr(JSCValue) done = webkit_web_view_call_async_javascript_function_finish(WEBKIT_WEB_VIEW(v), res, NULL);
    if (done && jsc_value_to_boolean(done)) g_object_set_data(v, "ic-typed-back", NULL);
}

static void on_held(WebKitUserContentManager *content, JSCValue *said, gpointer id) {
    (void)content;
    WebKitWebView *v = VIEW(ID(id));
    if (!v) return;
    if (jsc_value_is_null(said)) {
        const char *back = g_object_get_data(G_OBJECT(v), "ic-typed-back");
        if (!back) return;
        GVariantDict with;
        g_variant_dict_init(&with, NULL);
        g_variant_dict_insert(&with, "typed", "s", back);
        webkit_web_view_call_async_javascript_function(v, "return ichorTyped(typed)", -1, g_variant_dict_end(&with), PAGE_WORLD, NULL, NULL, on_filled, NULL);
        return;
    }
    g_autofree char *words = jsc_value_is_string(said) ? jsc_value_to_string(said) : NULL;
    gboolean news = words || g_object_get_data(G_OBJECT(v), "ic-typed");
    // All of it still waits for its field, so there is nothing in the page that could be lost.
    gboolean waits = words && *words == '-';
    g_object_set_data(G_OBJECT(v), "ic-held", !waits && (words || jsc_value_to_boolean(said)) ? v : NULL);
    g_object_set_data_full(G_OBJECT(v), "ic-typed", words ? g_strdup(words + waits) : NULL, g_free);
    if (news) push(EV_TYPED, ID(id), 0, 0, NULL);
}

static void typed_back(WebKitWebView *v, char *typed) { if (v && typed) g_object_set_data_full(G_OBJECT(v), "ic-typed-back", typed, g_free); else g_free(typed); }
static const char *typed_in(WebKitWebView *v) {
    const char *now = g_object_get_data(G_OBJECT(v), "ic-typed");
    return now ? now : g_object_get_data(G_OBJECT(v), "ic-typed-back");
}

// Ctrl and the wheel, over a page that had no use for it. See ui/wheel.js.
static void on_wheel(WebKitUserContentManager *content, JSCValue *up, gpointer id) {
    (void)content;
    push(EV_WHEEL, ID(id), jsc_value_to_boolean(up), 0, NULL);
}

// A page that answered a form would send that form once more when it is loaded again: an order, a payment. "ic-sends" is on
// its way, "ic-sent" is there. Redirects matter: most sites answer a form by sending the browser on to an ordinary page.
static void note_form(WebKitWebView *v, WebKitNavigationAction *a) {
    const char *method = webkit_uri_request_get_http_method(webkit_navigation_action_get_request(a));
    if (!g_strcmp0(method, "POST")) g_object_set_data(G_OBJECT(v), "ic-sends", v);
    else if (webkit_navigation_action_is_redirect(a)) g_object_set_data(G_OBJECT(v), "ic-sends", NULL);
}

static void arrive_with(WebKitWebView *v) {
    g_object_set_data(G_OBJECT(v), "ic-held", NULL);
    g_object_set_data(G_OBJECT(v), "ic-typed", NULL);
    g_object_set_data(G_OBJECT(v), "ic-resumed", NULL);
    g_object_set_data(G_OBJECT(v), "ic-sent", g_object_steal_data(G_OBJECT(v), "ic-sends"));
}
