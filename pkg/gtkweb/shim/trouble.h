// A page that couldn't come leaves a sorry in its place. It stands at the same address, so reloading tries again.
// "ic-trouble" is 2 while it is on its way, and 1 while it is what the view shows.
static void back_online(GNetworkMonitor *monitor, gboolean there, WebKitWebView *v) {
    if (!there) return;
    g_signal_handlers_disconnect_by_func(monitor, back_online, v);
    if (g_object_get_data(G_OBJECT(v), "ic-trouble")) webkit_web_view_reload(v);
}

static void fill_in(GString *page, const char *place, const char *text) {
    g_autofree char *safe = g_markup_escape_text(text, -1);
    g_string_replace(page, place, safe, 0);
}

static void show_trouble(WebKitWebView *v, const char *uri, const char *title, const char *says, const char *detail) {
    static const char html[] = {
#embed "ui/trouble.html"
        , 0
    };
    g_autoptr(GString) page = g_string_new(html);
    // A renderer that was restarted has no back/forward item. Its alternate
    // document would reload about:blank. Give it a normal checked navigation.
    if (g_object_get_data(G_OBJECT(v), "ic-retry") && (g_str_has_prefix(uri, "https://") || g_str_has_prefix(uri, "http://"))) {
        g_autofree char *target = g_markup_printf_escaped("<a href=\"%s\" referrerpolicy=\"no-referrer\" autofocus>Try again</a>", uri);
        g_string_replace(page, "{{retry}}", target, 1);
    } else g_string_replace(page, "{{retry}}", "<button onclick=\"location.reload()\" autofocus>Try again</button>", 1);
    fill_in(page, "{{title}}", title);
    fill_in(page, "{{says}}", says);
    fill_in(page, "{{detail}}", detail);
    g_object_set_data(G_OBJECT(v), "ic-trouble", DATA(2));
    push(EV_FAILED, ID(g_object_get_data(G_OBJECT(v), "ic-id")), 0, 0, NULL);
    webkit_web_view_load_alternate_html(v, page->str, uri, NULL);
}

static gboolean explain(WebKitWebView *v, const char *uri, GError *err) {
    if (!uri || !err || g_error_matches(err, WEBKIT_NETWORK_ERROR, WEBKIT_NETWORK_ERROR_CANCELLED) ||
        g_error_matches(err, WEBKIT_POLICY_ERROR, WEBKIT_POLICY_ERROR_FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE)) return FALSE;
    g_autoptr(GUri) parsed = g_uri_parse(uri, G_URI_FLAGS_PARSE_RELAXED | G_URI_FLAGS_ENCODED, NULL);
    const char *host = parsed && g_uri_get_host(parsed) && *g_uri_get_host(parsed) ? g_uri_get_host(parsed) : "This page";
    GNetworkMonitor *monitor = g_network_monitor_get_default();
    g_autofree char *title = NULL;
    const char *says;
    if (err->domain == G_TLS_ERROR) {
        title = g_strdup_printf("%s isn’t safe", host);
        says = "Its certificate is not valid, so nobody can tell who is really answering. Ichor didn’t open it.";
    } else if (!g_network_monitor_get_network_available(monitor) && strcmp(host, "localhost") && !g_str_has_prefix(host, "127.")) {
        title = g_strdup("You’re offline");
        says = "There is no connection right now. This page opens by itself when there is one.";
        g_signal_handlers_disconnect_by_func(monitor, back_online, v);
        g_signal_connect_object(monitor, "network-changed", G_CALLBACK(back_online), v, 0);
    } else if (err->domain == G_RESOLVER_ERROR) {
        title = g_strdup_printf("Can’t find %s", host);
        says = "There is no site with that name. Maybe it is spelled a little differently.";
    } else if (g_error_matches(err, G_IO_ERROR, G_IO_ERROR_TIMED_OUT) || g_error_matches(err, G_IO_ERROR, G_IO_ERROR_CONNECTION_REFUSED) ||
               g_error_matches(err, G_IO_ERROR, G_IO_ERROR_HOST_UNREACHABLE) || g_error_matches(err, G_IO_ERROR, G_IO_ERROR_NETWORK_UNREACHABLE)) {
        title = g_strdup_printf("%s doesn’t answer", host);
        says = "The site may be busy or down. It often helps to wait a moment.";
    } else {
        title = g_strdup_printf("%s didn’t open", host);
        says = "Something went wrong on the way. It often helps to try once more.";
    }
    show_trouble(v, uri, title, says, err->message);
    return TRUE;
}

static gboolean own_up(gpointer v) {
    if (VIEW(ID(g_object_get_data(G_OBJECT(v), "ic-id"))) != v) return G_SOURCE_REMOVE;
    const char *uri = g_object_get_data(G_OBJECT(v), "ic-retry");
    gboolean full = g_object_get_data(G_OBJECT(v), "ic-full") != NULL;
    if (uri) show_trouble(v, uri, full ? "This page used too much memory" : "This page crashed",
                          "Reload to try again. Other pages on this site may also need reloading.", uri);
    return G_SOURCE_REMOVE;
}

// Its process ended. The view can only be used again after this signal.
static void part_from_crashed(WebKitWebView *v, gpointer id);

static void on_crashed(WebKitWebView *v, WebKitWebProcessTerminationReason why, gpointer id) {
    push(EV_CRASHED, ID(id), (int64_t)why, 0, NULL);
    part_from_crashed(v, id);
    watching(v, FALSE);
    leave_cinema(v);
    if (why == WEBKIT_WEB_PROCESS_TERMINATED_BY_API) return;
    // A terminated process may reset its view to about:blank before the next idle.
    const char *here = g_object_get_data(G_OBJECT(v), "ic-here");
    const char *uri = webkit_web_view_get_uri(v);
    if ((!uri || !strcmp(uri, "about:blank")) && here) uri = here;
    g_object_set_data_full(G_OBJECT(v), "ic-retry", g_strdup(uri), g_free);
    g_object_set_data(G_OBJECT(v), "ic-full", why == WEBKIT_WEB_PROCESS_EXCEEDED_MEMORY_LIMIT ? v : NULL);
    g_idle_add_full(G_PRIORITY_DEFAULT_IDLE, own_up, g_object_ref(v), g_object_unref);
}
