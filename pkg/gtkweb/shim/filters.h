// Restrict native modules to the dedicated directory beside this executable.
// Never search the working directory or a website/profile directory for code.
static gboolean trusted_path(const char *path, uid_t owner, gboolean dir) {
    struct stat st;
    return lstat(path, &st) == 0 && st.st_uid == owner && !(st.st_mode & 0022) &&
           (dir ? S_ISDIR(st.st_mode) : S_ISREG(st.st_mode));
}

static gboolean configure_extension(void) {
    g_autofree char *binary = g_file_read_link("/proc/self/exe", NULL);
    struct stat exe;
    if (!binary || stat(binary, &exe) != 0) return FALSE;
    g_autofree char *parent = g_path_get_dirname(binary);
    g_autofree char *dir = g_build_filename(parent, "extensions", NULL);
    g_autofree char *module = g_build_filename(dir, "ichor-filter.so", NULL);
    if (!trusted_path(parent, exe.st_uid, TRUE) || !trusted_path(dir, exe.st_uid, TRUE) ||
        !trusted_path(module, exe.st_uid, FALSE)) return FALSE;
    g_autoptr(GDir) folder = g_dir_open(dir, 0, NULL);
    if (!folder) return FALSE;
    const char *name;
    while ((name = g_dir_read_name(folder))) {
        if (strcmp(name, "ichor-filter.so")) return FALSE;
    }
    WebKitWebContext *context = webkit_web_context_get_default();
    webkit_web_context_add_path_to_sandbox(context, dir, TRUE);
    webkit_web_context_set_web_process_extensions_directory(context, dir);
    return TRUE;
}

static gboolean on_filter_message(WebKitWebView *view, WebKitUserMessage *msg, gpointer data) {
    GVariant *v = webkit_user_message_get_parameters(msg);
    if (!v || !g_variant_is_of_type(v, G_VARIANT_TYPE_UINT32)) return FALSE;
    const char *name = webkit_user_message_get_name(msg);
    guint value = g_variant_get_uint32(v);
    if (!strcmp(name, "ichor-engine")) {
        g_object_set_data(G_OBJECT(view), "ic-engine", GUINT_TO_POINTER(value != 0));
    } else if (!strcmp(name, "ichor-count")) {
        g_object_set_data(G_OBJECT(view), "ic-blocked", GUINT_TO_POINTER(value));
    } else return FALSE;
    push(EV_FILTER, ID(data), value, 0, NULL);
    return TRUE;
}

int64_t ic_blocked(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    if (!v || !g_object_get_data(G_OBJECT(v), "ic-engine")) return -1;
    return GPOINTER_TO_UINT(g_object_get_data(G_OBJECT(v), "ic-blocked"));
}

static char *top_host(WebKitWebView *web) {
    const char *url = webkit_web_view_get_uri(web);
    if (!url || (!g_str_has_prefix(url, "https://") && !g_str_has_prefix(url, "http://"))) return NULL;
    g_autoptr(GUri) parsed = g_uri_parse(url, G_URI_FLAGS_ENCODED | G_URI_FLAGS_PARSE_RELAXED, NULL);
    return parsed ? g_strdup(g_uri_get_host(parsed)) : NULL;
}

static void apply_pause(WebKitWebView *web, const char *host) {
    WebKitUserContentManager *manager = webkit_web_view_get_user_content_manager(web);
    webkit_user_content_manager_remove_filter(manager, base_filter);
    if (!host || !*host) webkit_user_content_manager_add_filter(manager, base_filter);
    g_object_set_data_full(G_OBJECT(web), "ic-paused", host && *host ? g_strdup(host) : NULL, g_free);
}

static void pause_done(GObject *source, GAsyncResult *result, gpointer data) {
    g_autofree char *request = data;
    WebKitWebView *web = WEBKIT_WEB_VIEW(source);
    g_autoptr(WebKitUserMessage) reply = webkit_web_view_send_message_to_page_finish(web, result, NULL);
    g_object_set_data(source, "ic-pausing", NULL);
    if (!reply || strcmp(webkit_user_message_get_name(reply), "applied") || !gtk_widget_get_parent(GTK_WIDGET(web))) return;
    g_autofree char *now = top_host(web);
    if (*request && g_strcmp0(now, request)) return;
    apply_pause(web, request);
    webkit_web_view_reload_bypass_cache(web);
}

static void protect_new_host(WebKitWebView *web, const char *url) {
    const char *paused = g_object_get_data(G_OBJECT(web), "ic-paused");
    if (!paused) return;
    g_autoptr(GUri) uri = url ? g_uri_parse(url, G_URI_FLAGS_ENCODED | G_URI_FLAGS_PARSE_RELAXED, NULL) : NULL;
    if (uri && g_strcmp0(g_uri_get_host(uri), paused) == 0) return;
    apply_pause(web, NULL);
    WebKitUserMessage *msg = webkit_user_message_new("ichor-pause", g_variant_new_string(""));
    webkit_web_view_send_message_to_page(web, msg, NULL, NULL, NULL);
}

void ic_pause(uint32_t id) {
    WebKitWebView *web = VIEW(id);
    if (!web || g_object_get_data(G_OBJECT(web), "ic-pausing")) return;
    g_autofree char *host = top_host(web);
    if (!host) return;
    const char *request = g_object_get_data(G_OBJECT(web), "ic-paused") ? "" : host;
    if (!g_object_get_data(G_OBJECT(web), "ic-engine")) {
        apply_pause(web, request);
        webkit_web_view_reload_bypass_cache(web);
        return;
    }
    g_object_set_data(G_OBJECT(web), "ic-pausing", GUINT_TO_POINTER(1));
    WebKitUserMessage *msg = webkit_user_message_new("ichor-pause", g_variant_new_string(request));
    webkit_web_view_send_message_to_page(web, msg, NULL, pause_done, g_strdup(request));
}
