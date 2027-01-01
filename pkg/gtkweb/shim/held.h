// What would be lost, or done twice, if a page ended now and were loaded again later.

// The page says when the person typed something they haven't sent, and when that is over. See ui/held.js.
static void on_held(WebKitUserContentManager *content, JSCValue *said, gpointer id) {
    (void)content;
    WebKitWebView *v = VIEW(ID(id));
    if (v) g_object_set_data(G_OBJECT(v), "ic-held", jsc_value_to_boolean(said) ? v : NULL);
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
    g_object_set_data(G_OBJECT(v), "ic-resumed", NULL);
    g_object_set_data(G_OBJECT(v), "ic-sent", g_object_steal_data(G_OBJECT(v), "ic-sends"));
}
