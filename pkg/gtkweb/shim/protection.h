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

// A jar holds the cookies and site data of one set of sign-ins. 0 is the one spaces share, -1 a new private one.
static char *jar_path(const char *root, int32_t jar, const char *name) {
    g_autofree char *number = g_strdup_printf("%d", jar);
    return jar > 0 ? g_build_filename(root, "spaces", number, name, NULL) : g_build_filename(root, name, NULL);
}

static void on_download(WebKitNetworkSession *session, WebKitDownload *d, gpointer data);

// Cookies from other sites follow people around, so they stay out unless somebody asks for them.
static gboolean all_cookies;

static void cookie_rules(gpointer number, gpointer session, gpointer data) {
    (void)number; (void)data;
    webkit_network_session_set_itp_enabled(session, !all_cookies);
    webkit_cookie_manager_set_accept_policy(webkit_network_session_get_cookie_manager(session),
        all_cookies ? WEBKIT_COOKIE_POLICY_ACCEPT_ALWAYS : WEBKIT_COOKIE_POLICY_ACCEPT_NO_THIRD_PARTY);
}

static WebKitNetworkSession *new_session(int32_t jar) {
    gboolean ephemeral = jar < 0;
    g_autofree char *sites = jar_path(data_dir, jar, "websites");
    g_autofree char *cache = jar_path(cache_dir, jar, "websites");
    WebKitNetworkSession *session = ephemeral ? webkit_network_session_new_ephemeral()
                                             : webkit_network_session_new(sites, cache);
    g_signal_connect(session, "download-started", G_CALLBACK(on_download), NULL);
    webkit_website_data_manager_set_favicons_enabled(webkit_network_session_get_website_data_manager(session), TRUE);
    webkit_network_session_set_tls_errors_policy(session, WEBKIT_TLS_ERRORS_POLICY_FAIL);
    webkit_network_session_set_persistent_credential_storage_enabled(session, FALSE);
    cookie_rules(NULL, session, NULL);
    if (!ephemeral) {
        g_autofree char *db = jar_path(data_dir, jar, "cookies.sqlite");
        webkit_cookie_manager_set_persistent_storage(webkit_network_session_get_cookie_manager(session), db, WEBKIT_COOKIE_PERSISTENT_STORAGE_SQLITE);
    }
    return session;
}

// Whether our own module runs in the pages' processes, see filters.h.
static gboolean page_module;
static gboolean on_request(WebKitWebView *v, WebKitPermissionRequest *req, gpointer unused);

// What the person wants from the engine. It is kept as numbers until there is a first page: a window without one
// shouldn't pay for an engine.
enum { ENGINE_TEXT, ENGINE_SMALLEST, ENGINE_NO_LOGINS, ENGINE_LAST };
static int engine_wants[ENGINE_LAST];
static gboolean engine_said[ENGINE_LAST];
static WebKitSettings *engine;

static void engine_apply(guint what) {
    int v = engine_wants[what];
    switch (what) {
        case ENGINE_TEXT:
            webkit_settings_set_default_font_size(engine, (guint32)v);
            webkit_settings_set_default_monospace_font_size(engine, (guint32)(v * 13 + 8) / 16);
            break;
        case ENGINE_SMALLEST: webkit_settings_set_minimum_font_size(engine, (guint32)v); break;
        default: break;
    }
}

void ic_engine(uint32_t what, int32_t value) {
    if (what >= ENGINE_LAST) return;
    engine_wants[what] = value;
    engine_said[what] = TRUE;
    if (engine) engine_apply(what);
}

// Few animations, in the window and as a wish to pages (prefers-reduced-motion).
void ic_calm(int32_t on) {
    GtkSettings *s = gtk_settings_get_default();
    if (on) { g_object_set(s, "gtk-enable-animations", FALSE, "gtk-interface-reduced-motion", GTK_REDUCED_MOTION_REDUCE, NULL); return; }
    gtk_settings_reset_property(s, "gtk-enable-animations");
    gtk_settings_reset_property(s, "gtk-interface-reduced-motion");
}

// Feature objects are borrowed from this immutable list. Do not enumerate the
// engine again on each change of a timer policy or a profile switch.
static WebKitFeatureList *engine_features(void) {
    static WebKitFeatureList *all;
    if (!all) all = webkit_settings_get_all_features();
    return all;
}

static WebKitFeature *engine_feature(const char *name) {
    WebKitFeatureList *all = engine_features();
#if WEBKIT_CHECK_VERSION(2, 54, 0)
    return webkit_feature_list_find(all, name);
#else
    // WebKitGTK 2.52 exposes the same borrowed entries, but not list_find.
    for (gsize i = 0, n = webkit_feature_list_get_length(all); i < n; i++) {
        WebKitFeature *f = webkit_feature_list_get(all, i);
        if (!g_strcmp0(webkit_feature_get_identifier(f), name)) return f;
    }
    return NULL;
#endif
}

static gboolean feature(WebKitSettings *s, const char *name, gboolean on) {
    WebKitFeature *f = engine_feature(name);
    if (!f) return FALSE;
    webkit_settings_set_feature_enabled(s, f, on);
    return webkit_settings_get_feature_enabled(s, f) == on;
}

// WebKit lets a page grow until the whole computer stands still, and then the system ends all of Ichor. And above 1.5 GB it
// throws away a page's compiled code twice a minute, even with plenty to spare. Both should depend on what there is.
static guint page_limit;  // in megabytes; tests ask for a small one

void ic_page_limit(uint32_t megabytes) { page_limit = megabytes; }

// What all pages have in common. It is made with the first of them.
static WebKitWebContext *pages(void) {
    static WebKitWebContext *context;
    if (context) return context;
    guint all = (guint)((guint64)sysconf(_SC_PHYS_PAGES) * (guint64)sysconf(_SC_PAGESIZE) >> 20);
    guint least = MIN(all, 3072);  // WebKit's own measure: caches go from a third of it, compiled code from half
    guint base = page_limit ? page_limit : CLAMP(all / 5 * 2, least, 12288);
    guint most = page_limit ? page_limit : CLAMP(all / 20 * 9, MIN(all / 10 * 9, 4096), 16384);
    WebKitMemoryPressureSettings *memory = webkit_memory_pressure_settings_new();
    webkit_memory_pressure_settings_set_memory_limit(memory, base);
    webkit_memory_pressure_settings_set_kill_threshold(memory, (double)most / base);
    webkit_memory_pressure_settings_set_poll_interval(memory, page_limit ? .5 : 10);
    context = g_object_new(WEBKIT_TYPE_WEB_CONTEXT, "memory-pressure-settings", memory, NULL);
    webkit_memory_pressure_settings_free(memory);
    return context;
}

// The defaults a reset should restore, including Ichor's own privacy choices.
static WebKitSettings *engine_defaults(void) {
    WebKitSettings *s = webkit_settings_new();
    webkit_settings_set_javascript_can_open_windows_automatically(s, FALSE);
    webkit_settings_set_javascript_can_access_clipboard(s, FALSE);
    webkit_settings_set_allow_top_navigation_to_data_urls(s, FALSE);
    webkit_settings_set_allow_file_access_from_file_urls(s, FALSE);
    webkit_settings_set_allow_universal_access_from_file_urls(s, FALSE);
    webkit_settings_set_enable_developer_extras(s, FALSE);
    // Without it nobody would keep a page's connections from giving away this computer's addresses.
    webkit_settings_set_enable_webrtc(s, page_module);
    webkit_settings_set_enable_media_stream(s, page_module);
    webkit_settings_set_media_playback_requires_user_gesture(s, TRUE);
    webkit_settings_set_enable_page_cache(s, TRUE);
    feature(s, "GlobalPrivacyControl", TRUE);  // tells sites not to sell or share what they learn
    webkit_settings_set_enable_back_forward_navigation_gestures(s, TRUE);
    return s;
}

// One set of settings for every view, so a change reaches all open pages at once.
static WebKitSettings *engine_settings(void) {
    if (engine) return engine;
    engine = engine_defaults();
    for (guint i = 0; i < ENGINE_LAST; i++) if (engine_said[i]) engine_apply(i);
    return engine;
}

// The clock of a page behind another one ticks once a second. While an AI works there, it runs as in front.
void ic_hurry(int32_t on) { if (engine) feature(engine, "HiddenPageDOMTimerThrottling", !on); }

static GtkWidget *configure_view(GtkWidget *v) {
    g_signal_connect(v, "permission-request", G_CALLBACK(on_request), NULL);
    return v;
}

static GHashTable *jars;  // number -> its session, for spaces that keep their own

static WebKitNetworkSession *open_jar(int32_t jar) {
    if (jar < 0) return new_session(jar);
    if (jar == 0) {
        if (!regular) regular = new_session(0);
        return g_object_ref(regular);
    }
    if (!jars) jars = g_hash_table_new_full(NULL, NULL, NULL, g_object_unref);
    WebKitNetworkSession *session = g_hash_table_lookup(jars, GINT_TO_POINTER(jar));
    if (!session) {
        session = new_session(jar);
        g_hash_table_insert(jars, GINT_TO_POINTER(jar), session);
    }
    g_autofree char *gone = jar_path(data_dir, jar, ".gone");
    g_unlink(gone);
    return g_object_ref(session);
}

static void erase(GFile *f) {
    if (g_file_query_file_type(f, G_FILE_QUERY_INFO_NOFOLLOW_SYMLINKS, NULL) == G_FILE_TYPE_DIRECTORY) {
        g_autoptr(GFileEnumerator) all = g_file_enumerate_children(f, "standard::name", G_FILE_QUERY_INFO_NOFOLLOW_SYMLINKS, NULL, NULL);
        GFile *child = NULL;
        while (all && g_file_enumerator_iterate(all, NULL, &child, NULL, NULL) && child) erase(child);
    }
    g_file_delete(f, NULL, NULL);
}

static void erase_jar(int32_t jar) {
    const char *const roots[] = { data_dir, cache_dir };
    for (guint i = 0; i < G_N_ELEMENTS(roots); i++) {
        g_autofree char *path = jar_path(roots[i], jar, NULL);
        g_autoptr(GFile) dir = g_file_new_for_path(path);
        erase(dir);
    }
}

// Deletes the sign-ins and site data of one space. The engine may still hold the files, so the folder is marked
// and goes at the next start. Only marked folders are ever deleted: a damaged session file costs no sign-ins.
void ic_forget_jar(uint32_t jar) {
    if (!jar || jar > G_MAXINT32) return;
    WebKitNetworkSession *session = jars ? g_hash_table_lookup(jars, GUINT_TO_POINTER(jar)) : NULL;
    if (!session) { erase_jar((int32_t)jar); return; }
    g_autofree char *gone = jar_path(data_dir, (int32_t)jar, ".gone");
    g_file_set_contents(gone, "", 0, NULL);
    webkit_website_data_manager_clear(webkit_network_session_get_website_data_manager(session), WEBKIT_WEBSITE_DATA_ALL,
                                      0, NULL, NULL, NULL);
}

static void sweep_jars(void) {
    g_autofree char *path = g_build_filename(data_dir, "spaces", NULL);
    g_autoptr(GDir) dir = g_dir_open(path, 0, NULL);
    const char *name;
    while (dir && (name = g_dir_read_name(dir))) {
        guint64 jar = g_ascii_strtoull(name, NULL, 10);
        if (!jar || jar > G_MAXINT32) continue;
        g_autofree char *gone = jar_path(data_dir, (int32_t)jar, ".gone");
        if (g_file_test(gone, G_FILE_TEST_EXISTS)) erase_jar((int32_t)jar);
    }
}

// Ichor's own scripts share one world in a page, which the page itself can't see.
#define PAGE_WORLD "io.ichor.cosmetic"

static WebKitUserContentManager *protected_content(WebKitNetworkSession *session) {
    WebKitUserContentManager *content = webkit_user_content_manager_new();
    webkit_user_content_manager_add_filter(content, base_filter);
    webkit_user_content_manager_register_script_message_handler(content, "logins", PAGE_WORLD);
    webkit_user_content_manager_register_script_message_handler(content, "held", PAGE_WORLD);
    webkit_user_content_manager_register_script_message_handler(content, "watching", PAGE_WORLD);
    webkit_user_content_manager_register_script_message_handler(content, "corner", PAGE_WORLD);
    webkit_user_content_manager_register_script_message_handler(content, "wheel", PAGE_WORLD);
    webkit_user_content_manager_register_script_message_handler(content, "anyway", PAGE_WORLD);
    webkit_user_content_manager_register_script_message_handler(content, "top", PAGE_WORLD);
    static const char cosmetic[] = {
#embed "ui/cosmetic.js" suffix(,)
        0
    };
    static const char logins[] = {
#embed "ui/logins.js" suffix(,)
        0
    };
    static const char held[] = {
#embed "ui/held.js" suffix(,)
        0
    };
    static const char watching[] = {
#embed "ui/watching.js" suffix(,)
        0
    };
    static const char wheel[] = {
#embed "ui/wheel.js" suffix(,)
        0
    };
    static const char top[] = {
#embed "ui/top.js" suffix(,)
        0
    };
    static const char corner_source[] = {
#embed "ui/corner.js" suffix(,)
        0
    };
    static char *corner;
    if (!corner) {
        // Only Ichor's own scripts know the word they use between a page and its frames.
        g_autofree char *secret = g_uuid_string_random();
        g_auto(GStrv) parts = g_strsplit(corner_source, "@SECRET@", 2);
        corner = g_strjoinv(secret, parts);
    }
    static const char sooner[] = {
#embed "ui/sooner.js" suffix(,)
        0
    };
    const char *const all[] = { cosmetic, logins, held, watching, wheel, top, corner, sooner };
    // A private tab tells a site nothing before the link is really followed.
    guint count = G_N_ELEMENTS(all) - (webkit_network_session_is_ephemeral(session) ? 1 : 0);
    for (guint i = 0; i < count; i++) {
        WebKitUserScript *script = webkit_user_script_new_for_world(all[i],
            // The pointer may be over a frame, and the page around it hears nothing of its wheel. Players are in frames as well.
            all[i] == wheel || all[i] == corner ? WEBKIT_USER_CONTENT_INJECT_ALL_FRAMES : WEBKIT_USER_CONTENT_INJECT_TOP_FRAME,
            WEBKIT_USER_SCRIPT_INJECT_AT_DOCUMENT_START, PAGE_WORLD, NULL, NULL);
        webkit_user_content_manager_add_script(content, script);
        webkit_user_script_unref(script);
    }
    return content;
}

// A view needs its settings from birth: WebKit crashes when a page opens a window from one that got them later.
static GtkWidget *protected_view(WebKitNetworkSession *session) {
    g_autoptr(WebKitUserContentManager) content = protected_content(session);
    return configure_view(g_object_new(WEBKIT_TYPE_WEB_VIEW, "web-context", pages(), "network-session", session,
                                       "user-content-manager", content, "settings", engine_settings(), NULL));
}

// A view for a page that another page opens. The two may talk to each other, so WebKit wants them related.
static GtkWidget *opened_view(WebKitWebView *opener) {
    g_autoptr(WebKitUserContentManager) content = protected_content(webkit_web_view_get_network_session(opener));
    GtkWidget *v = configure_view(g_object_new(WEBKIT_TYPE_WEB_VIEW, "related-view", opener, "user-content-manager", content,
                                               "settings", engine_settings(), NULL));
    g_object_set_data(G_OBJECT(v), "ic-related", v);
    return v;
}
