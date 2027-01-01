#include "lists.h"

static char *published;

// Restrict native modules to the dedicated directory beside this executable.
// Never search the working directory or a website/profile directory for code.
static gboolean trusted_path(const char *path, uid_t owner, gboolean dir) {
    struct stat st;
    return lstat(path, &st) == 0 && st.st_uid == owner && !(st.st_mode & 0022) &&
           (dir ? S_ISDIR(st.st_mode) : S_ISREG(st.st_mode));
}

// Hosts where ads may load, one per line, or "*" for everywhere; and sites that may call, see permits.h.
static char *let_through, *call_sites;

// A new page process knows both from its first request on. Changes reach it as messages.
static void tell_process(WebKitWebContext *context, gpointer data) {
    (void)data;
    webkit_web_context_set_web_process_extensions_initialization_user_data(context,
        g_variant_new("(sss)", let_through ? let_through : "", call_sites ? call_sites : "", published ? published : ""));
}

static gboolean configure_extension(void) {
    g_autofree char *binary = g_file_read_link("/proc/self/exe", NULL);
    struct stat exe;
    if (!binary || stat(binary, &exe) != 0) return FALSE;
    g_autofree char *parent = g_path_get_dirname(binary);
    g_autofree char *dir = g_build_filename(parent, "extensions", NULL);
    g_autofree char *module = g_build_filename(dir, "ichor-page.so", NULL);
    if (!trusted_path(parent, exe.st_uid, TRUE) || !trusted_path(dir, exe.st_uid, TRUE) ||
        !trusted_path(module, exe.st_uid, FALSE)) return FALSE;
    g_autoptr(GDir) folder = g_dir_open(dir, 0, NULL);
    if (!folder) return FALSE;
    const char *name;
    while ((name = g_dir_read_name(folder))) {
        if (strcmp(name, "ichor-page.so")) return FALSE;
    }
    WebKitWebContext *context = pages();
    if (published) webkit_web_context_add_path_to_sandbox(context, published, TRUE);
    webkit_web_context_add_path_to_sandbox(context, dir, TRUE);
    webkit_web_context_set_web_process_extensions_directory(context, dir);
    g_signal_connect(context, "initialize-web-process-extensions", G_CALLBACK(tell_process), NULL);
    return TRUE;
}

static gboolean is_open(const char *url) {
    if (!let_through || !*let_through) return FALSE;
    if (!strcmp(let_through, "*")) return TRUE;
    g_autoptr(GUri) uri = url ? g_uri_parse(url, G_URI_FLAGS_ENCODED | G_URI_FLAGS_PARSE_RELAXED, NULL) : NULL;
    const char *host = uri ? g_uri_get_host(uri) : NULL;
    g_auto(GStrv) hosts = g_strsplit(let_through, "\n", -1);
    return host && g_strv_contains((const char *const *)hosts, host);
}

// WebKit's own rules belong to a view, so they come and go with the site in it.
static void guard(WebKitWebView *web, const char *url) {
    gboolean open = is_open(url);
    if (open == (g_object_get_data(G_OBJECT(web), "ic-open") != NULL)) return;
    WebKitUserContentManager *content = webkit_web_view_get_user_content_manager(web);
    if (open) webkit_user_content_manager_remove_filter(content, base_filter);
    else webkit_user_content_manager_add_filter(content, base_filter);
    g_object_set_data(G_OBJECT(web), "ic-open", open ? web : NULL);
}

// The lists live in the page's own process.
static void tell_page(WebKitWebView *web) {
    webkit_web_view_send_message_to_page(web, webkit_user_message_new("ichor-open", g_variant_new_string(let_through ? let_through : "")), NULL, NULL, NULL);
    webkit_web_view_send_message_to_page(web, webkit_user_message_new("ichor-calls", g_variant_new_string(call_sites ? call_sites : "")), NULL, NULL, NULL);
}

void ic_let_through(const uint8_t *hosts, size_t n) {
    g_free(let_through);
    let_through = DUP(hosts, n);
}

// Brings one view up to date with that.
void ic_protect(uint32_t id) {
    WebKitWebView *web = VIEW(id);
    if (!web) return;
    guard(web, webkit_web_view_get_uri(web));
    tell_page(web);
}

static guint pages_printed;  // since the person last did something, see bars.h

static gboolean on_filter_message(WebKitWebView *view, WebKitUserMessage *msg, gpointer data) {
    GVariant *v = webkit_user_message_get_parameters(msg);
    if (!v || !g_variant_is_of_type(v, G_VARIANT_TYPE_UINT32)) return FALSE;
    const char *name = webkit_user_message_get_name(msg);
    guint value = g_variant_get_uint32(v);
    if (!strcmp(name, "ichor-engine")) {
        if (value && value == GPOINTER_TO_UINT(g_object_get_data(G_OBJECT(view), "ic-engine"))) return TRUE;
        g_object_set_data(G_OBJECT(view), "ic-engine", GUINT_TO_POINTER(value));
        // A new process, which knows nothing yet.
        if ((let_through && *let_through) || (call_sites && *call_sites)) tell_page(view);
    } else if (!strcmp(name, "ichor-count")) {
        g_object_set_data(G_OBJECT(view), "ic-blocked", GUINT_TO_POINTER(value));
    } else if (!strcmp(name, "ichor-found")) {
        push(EV_FOUND, ID(data), value, 0, NULL);
        return TRUE;
    } else if (!strcmp(name, "ichor-print")) {
        // The printer in the bar of the PDF viewer.
        if (gtk_widget_get_mapped(GTK_WIDGET(view)) && !pages_printed++) push(EV_KEY, 0, 'p', GDK_CONTROL_MASK, NULL);
        return TRUE;
    } else return FALSE;
    push(EV_FILTER, ID(data), value, 0, NULL);
    return TRUE;
}

uint32_t ic_renderer(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    return v ? GPOINTER_TO_UINT(g_object_get_data(G_OBJECT(v), "ic-engine")) : 0;
}

int64_t ic_blocked(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    if (!v || !g_object_get_data(G_OBJECT(v), "ic-engine")) return -1;
    return GPOINTER_TO_UINT(g_object_get_data(G_OBJECT(v), "ic-blocked"));
}

static char *top_host(WebKitWebView *web) {
    gboolean there;
    const char *url = known(web, &there);
    if (!url || (!g_str_has_prefix(url, "https://") && !g_str_has_prefix(url, "http://"))) return NULL;
    g_autoptr(GUri) parsed = g_uri_parse(url, G_URI_FLAGS_ENCODED | G_URI_FLAGS_PARSE_RELAXED, NULL);
    return parsed ? g_strdup(g_uri_get_host(parsed)) : NULL;
}
