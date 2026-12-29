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
