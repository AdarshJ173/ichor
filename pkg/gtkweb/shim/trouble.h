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

static void show_trouble(WebKitWebView *v, const char *uri, const char *title, const char *says, const char *detail, gboolean anyway) {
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
    g_string_replace(page, "{{anyway}}", anyway ? "<button id=\"anyway\" class=\"quiet\">Open anyway</button>" : "", 1);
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
    show_trouble(v, uri, title, says, err->message, FALSE);
    return TRUE;
}

// This computer or the network it sits in, like core.address.is_local.
static gboolean nearby(const char *host) {
    if (!strcmp(host, "localhost") || g_str_has_suffix(host, ".localhost") || g_str_has_suffix(host, ".local")) return TRUE;
    g_autoptr(GInetAddress) a = g_inet_address_new_from_string(host);
    return a && (g_inet_address_get_is_loopback(a) || g_inet_address_get_is_site_local(a) || g_inet_address_get_is_link_local(a) ||
                 (g_inet_address_get_family(a) == G_SOCKET_FAMILY_IPV6 && (g_inet_address_to_bytes(a)[0] & 0xfe) == 0xfc));
}

// What the person accepted: lines of a host with its port, a space and the certificate's SHA-256.
static char *devices;

void ic_devices(const uint8_t *lines, size_t n) {
    g_free(devices);
    devices = DUP(lines, n);
}

static void let_in(WebKitWebView *v, GTlsCertificate *cert, const char *uri) {
    g_autoptr(GUri) at = g_uri_parse(uri, G_URI_FLAGS_PARSE_RELAXED | G_URI_FLAGS_ENCODED, NULL);
    if (!at || !g_uri_get_host(at) || !nearby(g_uri_get_host(at))) return;
    webkit_network_session_allow_tls_certificate_for_host(webkit_web_view_get_network_session(v), cert, g_uri_get_host(at));
}

// A router or a printer makes its own certificate, which nobody vouches for. The page about it has to be there when this
// returns, or the engine puts a second step into the way back. "ic-cert" is what this load failed on.
static gboolean on_certificate(WebKitWebView *v, const char *uri, GTlsCertificate *cert, GTlsCertificateFlags wrong, gpointer id) {
    (void)wrong; (void)id;
    g_autoptr(GByteArray) bytes = NULL;
    g_object_get(cert, "certificate", &bytes, NULL);
    g_autoptr(GUri) at = uri ? g_uri_parse(uri, G_URI_FLAGS_PARSE_RELAXED | G_URI_FLAGS_ENCODED, NULL) : NULL;
    const char *host = at ? g_uri_get_host(at) : NULL;
    if (!bytes || !host || !nearby(host)) return FALSE;
    const char *start = strstr(uri, "://") + 3;
    g_autofree char *site = g_strndup(start, strcspn(start, "/?#")), *print = g_compute_checksum_for_data(G_CHECKSUM_SHA256, bytes->data, bytes->len);
    g_autofree char *before = g_strconcat(site, " ", NULL), *same = g_strconcat(site, " ", print, NULL);
    gboolean changed = FALSE;
    g_auto(GStrv) known = g_strsplit(devices ? devices : "", "\n", -1);
    for (char **line = known; *line; line++) {
        if (!strcmp(*line, same)) {
            let_in(v, cert, uri);
            webkit_web_view_load_uri(v, uri);
            return TRUE;
        }
        if (g_str_has_prefix(*line, before)) changed = TRUE;
    }
    g_object_set_data_full(G_OBJECT(v), "ic-cert", g_object_ref(cert), g_object_unref);
    g_object_set_data_full(G_OBJECT(v), "ic-cert-print", g_strconcat(print, " ", uri, NULL), g_free);
    g_autofree char *title = g_strdup_printf(changed ? "%s is not the same as before" : "%s vouches for itself", host);
    show_trouble(v, uri, title, changed ?
        "This device shows another certificate than the one you accepted. That happens after an update or a reset, or when something else answers in its place." :
        "Devices at home often do that: a router, a printer, a storage box. If this is one of yours, you can open it. Ichor remembers its certificate and asks again if it ever changes.",
        "The certificate is not from a known authority", TRUE);
    return TRUE;
}

// Opens what the view just said sorry about.
void ic_welcome(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    GTlsCertificate *cert = v ? g_object_get_data(G_OBJECT(v), "ic-cert") : NULL;
    if (!cert || g_object_get_data(G_OBJECT(v), "ic-trouble") != DATA(1)) return;
    let_in(v, cert, webkit_web_view_get_uri(v));
    webkit_web_view_reload(v);
}

// The button is only heard on Ichor's own page, and only from a real click: see on_load.
static void on_anyway(WebKitUserContentManager *content, JSCValue *said, gpointer id) {
    (void)content; (void)said;
    WebKitWebView *v = VIEW(ID(id));
    if (!v || g_object_get_data(G_OBJECT(v), "ic-trouble") != DATA(1) || !g_object_get_data(G_OBJECT(v), "ic-cert")) return;
    push(EV_CERT, ID(id), 0, 0, g_object_get_data(G_OBJECT(v), "ic-cert-print"));
}

static void hear_anyway(WebKitWebView *v) {
    if (g_object_get_data(G_OBJECT(v), "ic-trouble") != DATA(1) || !g_object_get_data(G_OBJECT(v), "ic-cert")) return;
    webkit_web_view_evaluate_javascript(v, "document.getElementById('anyway')?.addEventListener('click', e => e.isTrusted &&"
        " webkit.messageHandlers.anyway.postMessage(true))", -1, PAGE_WORLD, NULL, NULL, NULL, NULL);
}

static gboolean own_up(gpointer v) {
    if (VIEW(ID(g_object_get_data(G_OBJECT(v), "ic-id"))) != v) return G_SOURCE_REMOVE;
    const char *uri = g_object_get_data(G_OBJECT(v), "ic-retry");
    gboolean full = g_object_get_data(G_OBJECT(v), "ic-full") != NULL;
    if (uri) show_trouble(v, uri, full ? "This page used too much memory" : "This page crashed",
                          "Reload to try again. Other pages on this site may also need reloading.", uri, FALSE);
    return G_SOURCE_REMOVE;
}

// Its process ended. The view can only be used again after this signal.
static void part_from_crashed(WebKitWebView *v, gpointer id);

static void on_crashed(WebKitWebView *v, WebKitWebProcessTerminationReason why, gpointer id) {
    push(EV_CRASHED, ID(id), (int64_t)why, 0, NULL);
    typed_back(v, g_object_steal_data(G_OBJECT(v), "ic-typed"));
    part_from_crashed(v, id);
    watching(v, FALSE);
    corner_moved_on(v);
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
