// Search's built-in rules are tiny and ship in the program. First loads wait
// for an actual WebKit filter, including on the first run or after an upgrade.
static const uint8_t rules_json[] = {
#embed "search/shield.json"
};

static WebKitUserContentFilter *base_filter;
static WebKitNetworkSession *regular;
static char *data_dir, *cache_dir;

static void saved_filter(GObject *store, GAsyncResult *res, gpointer data) {
    g_autoptr(GError) error = NULL;
    base_filter = webkit_user_content_filter_store_save_finish(WEBKIT_USER_CONTENT_FILTER_STORE(store), res, &error);
    if (error) g_printerr("ichor: cannot compile protection rules: %s\n", error->message);
    g_main_loop_quit(data);
}

static void found_filter(GObject *source, GAsyncResult *res, gpointer data) {
    base_filter = webkit_user_content_filter_store_load_finish(WEBKIT_USER_CONTENT_FILTER_STORE(source), res, NULL);
    g_main_loop_quit(data);
}

static gboolean prepare_filter(void) {
    g_autofree char *path = g_build_filename(cache_dir, "shield", NULL);
    g_autoptr(WebKitUserContentFilterStore) store = webkit_user_content_filter_store_new(path);
    g_autoptr(GMainLoop) loop = g_main_loop_new(NULL, FALSE);
    g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, rules_json, sizeof rules_json);
    g_autofree char *name = g_strdup_printf("ichor-%u-%u-%s", webkit_get_major_version(), webkit_get_minor_version(), hash);
    webkit_user_content_filter_store_load(store, name, NULL, found_filter, loop);
    g_main_loop_run(loop);
    if (!base_filter) {
        g_autoptr(GBytes) bytes = g_bytes_new_static(rules_json, sizeof rules_json);
        webkit_user_content_filter_store_save(store, name, bytes, NULL, saved_filter, loop);
        g_main_loop_run(loop);
    }
    return base_filter != NULL;
}

static WebKitNetworkSession *new_session(gboolean ephemeral) {
    g_autofree char *sites = g_build_filename(data_dir, "websites", NULL);
    g_autofree char *cache = g_build_filename(cache_dir, "websites", NULL);
    WebKitNetworkSession *session = ephemeral ? webkit_network_session_new_ephemeral()
                                             : webkit_network_session_new(sites, cache);
    webkit_website_data_manager_set_favicons_enabled(webkit_network_session_get_website_data_manager(session), TRUE);
    webkit_network_session_set_tls_errors_policy(session, WEBKIT_TLS_ERRORS_POLICY_FAIL);
    webkit_network_session_set_itp_enabled(session, TRUE);
    webkit_network_session_set_persistent_credential_storage_enabled(session, FALSE);
    WebKitCookieManager *cookies = webkit_network_session_get_cookie_manager(session);
    webkit_cookie_manager_set_accept_policy(cookies, WEBKIT_COOKIE_POLICY_ACCEPT_NO_THIRD_PARTY);
    if (!ephemeral) {
        g_autofree char *db = g_build_filename(data_dir, "cookies.sqlite", NULL);
        webkit_cookie_manager_set_persistent_storage(cookies, db, WEBKIT_COOKIE_PERSISTENT_STORAGE_SQLITE);
    }
    return session;
}

static gboolean deny_request(WebKitWebView *v, WebKitPermissionRequest *req, gpointer data) {
    (void)v; (void)data;
    webkit_permission_request_deny(req);
    return TRUE;
}

static void configure_view(WebKitWebView *v) {
    WebKitSettings *s = webkit_web_view_get_settings(v);
    webkit_settings_set_javascript_can_open_windows_automatically(s, FALSE);
    webkit_settings_set_javascript_can_access_clipboard(s, FALSE);
    webkit_settings_set_allow_top_navigation_to_data_urls(s, FALSE);
    webkit_settings_set_allow_file_access_from_file_urls(s, FALSE);
    webkit_settings_set_allow_universal_access_from_file_urls(s, FALSE);
    webkit_settings_set_enable_developer_extras(s, FALSE);
    webkit_settings_set_enable_webrtc(s, FALSE);
    webkit_settings_set_enable_media_stream(s, FALSE);
    webkit_settings_set_media_playback_requires_user_gesture(s, TRUE);
    webkit_settings_set_enable_page_cache(s, TRUE);
    webkit_settings_set_enable_back_forward_navigation_gestures(s, TRUE);
    g_signal_connect(v, "permission-request", G_CALLBACK(deny_request), NULL);
}

static GtkWidget *protected_view(gboolean ephemeral) {
    if (!ephemeral && !regular) regular = new_session(FALSE);
    g_autoptr(WebKitNetworkSession) session = ephemeral ? new_session(TRUE) : g_object_ref(regular);
    g_autoptr(WebKitUserContentManager) content = webkit_user_content_manager_new();
    webkit_user_content_manager_add_filter(content, base_filter);
    static const char cosmetic[] = {
#embed "ui/cosmetic.js" suffix(,)
        0
    };
    WebKitUserScript *script = webkit_user_script_new_for_world(cosmetic, WEBKIT_USER_CONTENT_INJECT_TOP_FRAME,
        WEBKIT_USER_SCRIPT_INJECT_AT_DOCUMENT_START, "io.ichor.cosmetic", NULL, NULL);
    webkit_user_content_manager_add_script(content, script);
    webkit_user_script_unref(script);
    GtkWidget *widget = search_web_view_new(session, content);
    configure_view(WEBKIT_WEB_VIEW(widget));
    return widget;
}
