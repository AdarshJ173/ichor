// An ordinary WebKitGTK web process extension, inside WebKit's sandbox.
// No connections, filesystem access, or calls into the UI on the request path.
#include <webkit/webkit-web-process-extension.h>
#include <sys/resource.h>
#include "engine.h"
#include "../pkg/gtkweb/shim/lists.h"

extern const uint8_t ichor_rules[], ichor_rules_end[];
static Engine *engine;
static WebKitScriptWorld *world;

static void leave_mapped(void *data) { (void)data; }

static char *published;
static void unmap_rules(void *map) { g_mapped_file_unref(map); }

static void reload_rules(void) {
    read_reports(published);
    // Earlier caches included an identity-picker rule and cookie-wall list.
    // Use the embedded filters until an update with the new policy arrives.
    GMappedFile *map = checked_list(published, "rules-v2.bin", 1);
    if (!map) return;
    // The engine takes ownership of the mapping even when deserialization fails.
    Engine *next = rust_content_blocker_create((const guint8 *)g_mapped_file_get_contents(map) + 32,
                                               g_mapped_file_get_length(map) - 32, map, unmap_rules);
    if (!next) return;
    ichor_load_scripts(next);
    rust_content_blocker_free(engine);
    engine = next;
}

static void update_lists(WebKitWebProcessExtension *ext, WebKitUserMessage *msg, gpointer data) {
    (void)ext; (void)data;
    if (!strcmp(webkit_user_message_get_name(msg), "ichor-refresh")) reload_rules();
}

static const char *header(SoupMessageHeaders *h, const char *name) {
    const char *value = h ? soup_message_headers_get_one(h, name) : NULL;
    return value ? value : "";
}

static const char *resource_kind(WebKitURIRequest *req, const char *url, const char *top) {
    SoupMessageHeaders *h = webkit_uri_request_get_http_headers(req);
    const char *dest = header(h, "Sec-Fetch-Dest");
    if (!strcmp(dest, "document") || !strcmp(url, top)) return "document";
    if (!strcmp(dest, "iframe") || !strcmp(dest, "frame")) return "subdocument";
    if (!strcmp(dest, "script") || !strcmp(dest, "worker") || !strcmp(dest, "sharedworker")) return "script";
    if (!strcmp(dest, "image")) return "image";
    if (!strcmp(dest, "style")) return "stylesheet";
    if (!strcmp(dest, "font")) return "font";
    if (!strcmp(dest, "video") || !strcmp(dest, "audio") || !strcmp(dest, "track")) return "media";
    if (!strcmp(dest, "empty")) return "xmlhttprequest";
    // WebKitGTK can emit the signal before Fetch Metadata is available.
    const char *accept = header(h, "Accept");
    if (g_str_has_prefix(accept, "image/")) return "image";
    if (g_str_has_prefix(accept, "text/css")) return "stylesheet";
    if (strstr(accept, "text/html")) return "subdocument";
    const char *end = url + strcspn(url, "?#");
#define EXT(s) ((size_t)(end - url) >= sizeof(s) - 1 && !g_ascii_strncasecmp(end - (sizeof(s) - 1), s, sizeof(s) - 1))
    if (EXT(".js") || EXT(".mjs")) return "script";
    if (EXT(".css")) return "stylesheet";
    if (EXT(".woff") || EXT(".woff2") || EXT(".ttf")) return "font";
    if (EXT(".png") || EXT(".gif") || EXT(".jpg") || EXT(".webp") || EXT(".svg")) return "image";
    if (EXT(".mp3") || EXT(".mp4") || EXT(".webm")) return "media";
#undef EXT
    return "xmlhttprequest";
}

static gboolean is_http(const char *url) {
    return url && (g_str_has_prefix(url, "https://") || g_str_has_prefix(url, "http://"));
}

// Hosts the person lets through; "*" means all of them.
static char **open_hosts;

static gboolean let_through(const char *uri) {
    if (!open_hosts) return FALSE;
    if (g_strv_contains((const char *const *)open_hosts, "*")) return TRUE;
    g_autoptr(GUri) top = g_uri_parse(uri, G_URI_FLAGS_PARSE_RELAXED | G_URI_FLAGS_ENCODED, NULL);
    const char *host = top ? g_uri_get_host(top) : NULL;
    return host && g_strv_contains((const char *const *)open_hosts, host);
}

static void report(WebKitWebPage *page, const char *name, guint value) {
    WebKitUserMessage *msg = webkit_user_message_new(name, g_variant_new_uint32(value));
    webkit_web_page_send_message_to_view(page, msg, NULL, NULL, NULL);
}

static gboolean report_count(gpointer obj) {
    WebKitWebPage *page = WEBKIT_WEB_PAGE(obj);
    report(page, "ichor-count", GPOINTER_TO_UINT(g_object_get_data(obj, "ichor-total")));
    g_object_set_data(obj, "ichor-queued", NULL);
    return G_SOURCE_REMOVE;
}

static gboolean before_send(WebKitWebPage *page, WebKitURIRequest *req, WebKitURIResponse *redirected, gpointer unused) {
    (void)redirected; (void)unused;
    const char *url = webkit_uri_request_get_uri(req);
    const char *top = webkit_web_page_get_uri(page);
    if (!is_http(url)) return FALSE;
    if ((redirected || g_str_equal(url, top ? top : "")) && reported_site(url)) return TRUE;
    if (!engine || !is_http(top) || let_through(top)) return FALSE;
    const char *kind = resource_kind(req, url, top);
    if (!strcmp(kind, "document")) return FALSE;
    const char *method = webkit_uri_request_get_http_method(req);
    Decision d = rust_content_blocker_check(engine, span(url), span(top), span(kind), span(method));
    // Do not let subscriptions bring scripts or redirect to arbitrary URLs. What they can name are our own stand-ins for
    // something blocked, which come as data:, see src/standins.js.
    gboolean stands_in = d.blocked && d.redirect.len > 5 && !memcmp(d.redirect.ptr, "data:", 5);
    if (stands_in) {
        g_autofree char *ours = g_strndup((const char *)d.redirect.ptr, d.redirect.len);
        webkit_uri_request_set_uri(req, ours);
    }
    // Only apply query removals from the engine on GET requests to the same path.
    if (!d.blocked && d.rewrite.len && method && !strcmp(method, "GET")) {
        g_autofree char *changed = g_strndup((const char *)d.rewrite.ptr, d.rewrite.len);
        size_t prefix = strcspn(url, "?#");
        if (strcspn(changed, "?#") == prefix && !strncmp(url, changed, prefix) && strlen(changed) < strlen(url))
            webkit_uri_request_set_uri(req, changed);
    }
    release(d.rewrite);
    release(d.redirect);
    if (!d.blocked) return FALSE;
    guint total = GPOINTER_TO_UINT(g_object_get_data(G_OBJECT(page), "ichor-total"));
    g_object_set_data(G_OBJECT(page), "ichor-total", GUINT_TO_POINTER(total + 1));
    if (!g_object_get_data(G_OBJECT(page), "ichor-queued")) {
        g_object_set_data(G_OBJECT(page), "ichor-queued", GUINT_TO_POINTER(1));
        g_timeout_add_full(G_PRIORITY_DEFAULT, 125, report_count, g_object_ref(page), g_object_unref);
    }
    return !stands_in;
}

// Sites that may use the camera or microphone, as "https://host".
static char **call_sites;

// The page that is really there. While another one is on its way, webkit_web_page_get_uri() already names that.
static const char *here(WebKitWebPage *page) {
    WebKitFrame *main = g_object_get_data(G_OBJECT(page), "ichor-main");
    return main ? webkit_frame_get_uri(main) : NULL;
}

static void take(char ***list, const char *lines) {
    g_strfreev(*list);
    *list = *lines ? g_strsplit(lines, "\n", -1) : NULL;
}

// The engine's PDF viewer, when a PDF is the whole page. Ichor's own find bar searches in it, and its printer button asks
// Ichor, which prints the file itself. It gets the keys at once, so the arrows move the pages without a click.
static const char viewer[] =
    "(say => { if (window.parent !== window.top) return; const ours = () => say(-1);"
    " Object.defineProperty(window, 'print', { get: () => ours, set() {} });"
    " addEventListener('load', () => window.focus());"
    " let bus; return (words, step) => { if (!bus) { if (!(bus = window.PDFViewerApplication?.eventBus)) return;"
    " bus.on('updatefindmatchescount', e => say(e.matchesCount.total));"
    " bus.on('updatefindcontrolstate', e => { if (e.state !== 3) say(e.matchesCount.total); }); }"
    " if (!words) bus.dispatch('findbarclose', { source: window });"
    " else bus.dispatch('find', { source: window, type: step ? 'again' : '', query: words, caseSensitive: false, entireWord: false,"
    " highlightAll: true, findPrevious: step < 0, matchDiacritics: false }); }; })";

static void viewer_says(int n, gpointer page) { report(page, n < 0 ? "ichor-print" : "ichor-found", (guint)MAX(n, 0)); }

static void meet_viewer(WebKitWebPage *page, JSCContext *ctx) {
    g_autoptr(JSCValue) make = jsc_context_evaluate(ctx, viewer, sizeof viewer - 1);
    g_autoptr(JSCValue) say = jsc_value_new_function(ctx, "say", G_CALLBACK(viewer_says), g_object_ref(page), g_object_unref, G_TYPE_NONE, 1, G_TYPE_INT);
    JSCValue *find = jsc_value_function_call(make, JSC_TYPE_VALUE, say, G_TYPE_NONE);
    if (jsc_value_is_function(find)) g_object_set_data_full(G_OBJECT(page), "ichor-viewer", find, g_object_unref);
    else g_object_unref(find);
}

static gboolean on_message(WebKitWebPage *page, WebKitUserMessage *msg, gpointer data) {
    (void)data;
    const char *name = webkit_user_message_get_name(msg);
    JSCValue *find = g_object_get_data(G_OBJECT(page), "ichor-viewer");
    if (!strcmp(name, "ichor-find")) {
        const char *words;
        int step;
        GVariant *asked = webkit_user_message_get_parameters(msg);
        if (!find || !asked || !g_variant_is_of_type(asked, G_VARIANT_TYPE("(si)"))) return FALSE;
        g_variant_get(asked, "(&si)", &words, &step);
        g_autoptr(JSCValue) done = jsc_value_function_call(find, G_TYPE_STRING, words, G_TYPE_INT, step, G_TYPE_NONE);
        return TRUE;
    }
    char ***list = !strcmp(name, "ichor-open") ? &open_hosts : !strcmp(name, "ichor-calls") ? &call_sites : NULL;
    GVariant *param = webkit_user_message_get_parameters(msg);
    if (!list || !param || !g_variant_is_of_type(param, G_VARIANT_TYPE_STRING)) return FALSE;
    take(list, g_variant_get_string(param, NULL));
    return TRUE;
}

static gboolean may_call(WebKitWebPage *page) {
    const char *uri = here(page);
    if (!call_sites || !is_http(uri)) return FALSE;
    const char *host = strstr(uri, "://") + 3;
    g_autofree char *site = g_strndup(uri, (gsize)(host - uri) + strcspn(host, "/?#"));
    return g_strv_contains((const char *const *)call_sites, site);
}

// WebKitGTK shows every page the addresses this computer has at home and in a VPN: it leaves them in the candidates
// of a connection. So until a site may use the camera or microphone, its connections go through relays only, which
// have none of them. A proxy and not a subclass, because a class would lead back to the one it replaces.
static const char shy[] =
    "(may => { const N = window.RTCPeerConnection; if (!N) return;"
    " const { construct, apply, defineProperty } = Reflect, own = N.prototype, set = own.setConfiguration;"
    " const safe = c => may() ? c : { ...c, iceTransportPolicy: 'relay' };"
    " const P = new Proxy(N, { construct: (t, a, n) => construct(t, [safe(a[0])], n) });"
    " const put = (o, k, value) => defineProperty(o, k, { value, writable: true, configurable: true, enumerable: false });"
    " put(own, 'constructor', P); put(own, 'setConfiguration', function setConfiguration(c) { return apply(set, this, [safe(c)]); });"
    " put(window, 'RTCPeerConnection', P); if ('webkitRTCPeerConnection' in window) put(window, 'webkitRTCPeerConnection', P); })";

// YouTube's own servers send its ads, so no list of addresses can stop them. But its player is told which ads to show
// in the same answer as the video. This takes them out of the first page and of every later answer, so none is shown.
// YouTube's video server may still hold a video back for about as long as its ad would have run; nothing here can change that.
static const char tube[] =
    "(() => { const ads = ['adPlacements', 'adSlots', 'playerAds', 'adBreakHeartbeatParams', 'shortsAdsRenderer'], { apply } = Reflect;"
    " const one = o => { if (o && typeof o === 'object') for (const k of ads) if (k in o) delete o[k]; };"
    " const tidy = o => { if (o && typeof o === 'object') for (const p of Array.isArray(o) ? o : [o])"
    " if (p && typeof p === 'object') { one(p); one(p.playerResponse); one(p.overlay); } return o; };"
    " const wrap = (o, k, f) => { o[k] = new Proxy(o[k], { apply: f }); };"
    " wrap(JSON, 'parse', (f, self, a) => tidy(apply(f, self, a)));"
    " wrap(Response.prototype, 'json', (f, self, a) => apply(f, self, a).then(tidy));"
    " let first; Object.defineProperty(window, 'ytInitialPlayerResponse',"
    " { get: () => first, set: v => { first = tidy(v); }, configurable: true, enumerable: true }); })()";

static gboolean is_tube(const char *url) {
    if (!is_http(url)) return FALSE;
    const char *host = strstr(url, "://") + 3;
    g_autofree char *name = g_strndup(host, strcspn(host, ":/?#"));
    return g_str_has_suffix(name, ".youtube.com") || !strcmp(name, "youtube.com") || g_str_has_suffix(name, ".youtube-nocookie.com");
}

static void new_window(WebKitScriptWorld *scope, WebKitWebPage *page, WebKitFrame *frame, gpointer unused) {
    (void)unused;
    if (webkit_frame_is_main_frame(frame)) {
        g_object_set_data_full(G_OBJECT(page), "ichor-main", g_object_ref(frame), g_object_unref);
        g_object_set_data(G_OBJECT(page), "ichor-viewer", NULL);
    }
    g_autoptr(JSCContext) ctx = webkit_frame_get_js_context_for_script_world(frame, scope);
    if (g_str_has_prefix(webkit_frame_get_uri(frame) ? webkit_frame_get_uri(frame) : "", "webkit-pdfjs-viewer://")) { meet_viewer(page, ctx); return; }
    g_autoptr(JSCValue) guard = jsc_context_evaluate(ctx, shy, sizeof shy - 1);
    g_autoptr(JSCValue) may = jsc_value_new_function(ctx, "may", G_CALLBACK(may_call), g_object_ref(page), g_object_unref, G_TYPE_BOOLEAN, 0);
    g_autoptr(JSCValue) done = jsc_value_function_call(guard, JSC_TYPE_VALUE, may, G_TYPE_NONE);
    const char *top = here(page), *url = webkit_frame_get_uri(frame);
    if (!engine || !is_http(url) || (is_http(top) && let_through(top))) return;
    if (is_tube(url)) { g_autoptr(JSCValue) ran = jsc_context_evaluate(ctx, tube, sizeof tube - 1); return; }
    // What the lists ask for on this site. They can only name our own functions, see src/scripts.js.
    Owned asked = ichor_scripts(engine, span(url));
    if (asked.len) { g_autoptr(JSCValue) ran = jsc_context_evaluate(ctx, (const char *)asked.ptr, (gssize)asked.len); }
    release(asked);
}

static char *css_lookup(const char *classes, const char *ids, gpointer uri) {
    if (!engine || !classes || !ids || strlen(classes) + strlen(ids) > 512 * 1024) return g_strdup("");
    Owned css = rust_content_blocker_cosmetic_css(engine, span(uri), span(classes), span(ids));
    char *copy = css.len ? g_strndup((const char *)css.ptr, css.len) : g_strdup("");
    release(css);
    return copy;
}

static guint renderer_tag(void) {
    static guint tag;
    if (!tag) tag = g_random_int() | 1u;
    return engine ? tag : 0;
}

static void new_document(WebKitScriptWorld *scope, WebKitWebPage *page, WebKitFrame *frame, gpointer unused) {
    (void)unused;
    if (!engine || !webkit_frame_is_main_frame(frame)) return;
    report(page, "ichor-engine", renderer_tag());
    const char *url = webkit_frame_get_uri(frame);
    if (!is_http(url)) url = webkit_web_page_get_uri(page);
    if (!is_http(url) || let_through(url)) return;
    g_autoptr(JSCContext) ctx = webkit_frame_get_js_context_for_script_world(frame, scope);
    g_autoptr(JSCValue) fn = jsc_value_new_function(ctx, "ichorStyles", G_CALLBACK(css_lookup),
        g_strdup(url), g_free, G_TYPE_STRING, 2, G_TYPE_STRING, G_TYPE_STRING);
    jsc_context_set_value(ctx, "ichorStyles", fn);
}

static void created(WebKitWebProcessExtension *ext, WebKitWebPage *page, gpointer unused) {
    (void)ext; (void)unused;
    g_signal_connect(page, "send-request", G_CALLBACK(before_send), NULL);
    g_signal_connect(page, "user-message-received", G_CALLBACK(on_message), NULL);
    // An opaque per-renderer tag. Only Ichor sees it, never page script.
    report(page, "ichor-engine", renderer_tag());
}

G_MODULE_EXPORT void webkit_web_process_extension_initialize_with_user_data(WebKitWebProcessExtension *extension, GVariant *lists) {
    // A handful of preloaded videos can need hundreds of DMA buffers,
    // pipes and sockets per page. Give this renderer headroom during a
    // handoff. Never change the system limit or the limits of other apps.
    struct rlimit files;
    if (!getrlimit(RLIMIT_NOFILE, &files) && files.rlim_cur < 4096 && files.rlim_cur < files.rlim_max) {
        files.rlim_cur = MIN((rlim_t)4096, files.rlim_max);
        setrlimit(RLIMIT_NOFILE, &files);
    }
    if (lists && g_variant_is_of_type(lists, G_VARIANT_TYPE("(sss)"))) {
        const char *open, *calls;
        g_variant_get(lists, "(&s&ss)", &open, &calls, &published);
        take(&open_hosts, open);
        take(&call_sites, calls);
    }
    reload_rules();
    if (!engine) {
        engine = rust_content_blocker_create(ichor_rules, (uintptr_t)ichor_rules_end - (uintptr_t)ichor_rules, NULL, leave_mapped);
        ichor_load_scripts(engine);
    }
    g_signal_connect(extension, "user-message-received", G_CALLBACK(update_lists), NULL);
    world = webkit_script_world_new_with_name("io.ichor.cosmetic");
    g_signal_connect(world, "window-object-cleared", G_CALLBACK(new_document), NULL);
    g_signal_connect(webkit_script_world_get_default(), "window-object-cleared", G_CALLBACK(new_window), NULL);
    g_signal_connect(extension, "page-created", G_CALLBACK(created), NULL);
}
