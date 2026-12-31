// Whose page it is, as far as anybody can know.
//
// WebKit names the address a view is on its way to. Until something arrives from there, the page before it is still
// the one that is seen and used, so a page could send itself to a slow site and stand under that site's name.
// "ic-here" is the address of what is really there. "ic-asked" is one the person asked for, which may be named early.

static gboolean one_origin(const char *a, const char *b) {
    if (!g_strcmp0(a, b)) return TRUE;
    g_autoptr(GUri) x = a ? g_uri_parse(a, G_URI_FLAGS_ENCODED | G_URI_FLAGS_PARSE_RELAXED | G_URI_FLAGS_SCHEME_NORMALIZE, NULL) : NULL;
    g_autoptr(GUri) y = b ? g_uri_parse(b, G_URI_FLAGS_ENCODED | G_URI_FLAGS_PARSE_RELAXED | G_URI_FLAGS_SCHEME_NORMALIZE, NULL) : NULL;
    return x && y && !g_strcmp0(g_uri_get_scheme(x), g_uri_get_scheme(y)) &&
           !g_ascii_strcasecmp(g_uri_get_host(x) ? g_uri_get_host(x) : "", g_uri_get_host(y) ? g_uri_get_host(y) : "") &&
           g_uri_get_port(x) == g_uri_get_port(y);
}

// The address to name. `there` says whether that page has arrived. NULL for a window a page opened and still writes in.
static const char *known(WebKitWebView *v, gboolean *there) {
    const char *uri = webkit_web_view_get_uri(v), *here = g_object_get_data(G_OBJECT(v), "ic-here");
    const char *asked = g_object_get_data(G_OBJECT(v), "ic-asked");
    *there = FALSE;
    if (asked) return asked;
    if (!here) return g_object_get_data(G_OBJECT(v), "ic-opened") ? NULL : uri;
    *there = TRUE;
    return one_origin(here, uri) ? uri : here;
}

static void asked_for(WebKitWebView *v, const char *uri) {
    g_object_set_data_full(G_OBJECT(v), "ic-asked", g_strdup(uri), g_free);
}

// Tells the rest of Ichor when that address is another one. `moved` when the page did it by itself, without a load.
static void tell_address(WebKitWebView *v, uint32_t id, gboolean moved) {
    gboolean there;
    const char *now = known(v, &there);
    // Nobody can vouch for such a window yet, but its tab has to remember where it was going.
    if (!now) now = webkit_web_view_get_uri(v);
    if (!now || !g_strcmp0(now, g_object_get_data(G_OBJECT(v), "ic-told"))) return;
    g_object_set_data_full(G_OBJECT(v), "ic-told", g_strdup(now), g_free);
    push(EV_URI, id, !moved, 0, now);
}

// The address of the page that is really there. 0 when nothing has arrived.
uint64_t ic_here(uint32_t id, uint8_t *out, size_t cap) {
    WebKitWebView *v = VIEW(id);
    const char *here = v ? g_object_get_data(G_OBJECT(v), "ic-here") : NULL;
    size_t len = here ? MIN(strlen(here), cap) : 0;
    if (len) memcpy(out, here, len);
    return len;
}
