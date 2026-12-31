// Names come only from core.flags after its allowlist check, never from a page.
// Use the feature API, not a writable GObject property or an environment variable.
int32_t ic_flag_set(const uint8_t *key, size_t n, int32_t on) {
    if (!n || n > 128 || memchr(key, 0, n)) return 0;
    g_autofree char *name = DUP(key, n);
    if (!webkit_feature_list_find(engine_features(), name)) return 0;
    prepare_views();
    return feature(engine_settings(), name, on != 0);
}

static void flag_word(GString *row, const char *word) {
    g_string_append_c(row, '\t');
    if (!word) return;
    for (; *word; word++) g_string_append_c(row, (guchar)*word < 32 ? ' ' : *word);
}

// Only when the native Flags page opens. Report actual settings (not just factory
// defaults) alongside a separate clean baseline. No website or JavaScript bridge.
uint64_t ic_flag_catalog(uint8_t *out, size_t cap) {
    static const char *const stages[] = {
        [WEBKIT_FEATURE_STATUS_EMBEDDER] = "Browser",
        [WEBKIT_FEATURE_STATUS_UNSTABLE] = "Unstable",
        [WEBKIT_FEATURE_STATUS_INTERNAL] = "Internal",
        [WEBKIT_FEATURE_STATUS_DEVELOPER] = "Developer",
        [WEBKIT_FEATURE_STATUS_TESTABLE] = "Experimental",
        [WEBKIT_FEATURE_STATUS_PREVIEW] = "Preview",
        [WEBKIT_FEATURE_STATUS_STABLE] = "Stable",
        [WEBKIT_FEATURE_STATUS_MATURE] = "Mature"
    };
    prepare_views();
    WebKitFeatureList *all = engine_features();
    WebKitSettings *live = engine_settings();
    g_autoptr(WebKitSettings) baseline = engine_defaults();
    g_autoptr(GString) rows = g_string_sized_new(65536);
    for (gsize i = 0; i < webkit_feature_list_get_length(all); i++) {
        WebKitFeature *f = webkit_feature_list_get(all, i);
        const char *name = webkit_feature_get_identifier(f);
        if (!name || !*name || strpbrk(name, "\t\r\n")) continue;
        guint stage = webkit_feature_get_status(f);
        g_string_append(rows, name);
        flag_word(rows, webkit_feature_get_name(f));
        flag_word(rows, webkit_feature_get_details(f));
        flag_word(rows, webkit_feature_get_category(f));
        flag_word(rows, stage < G_N_ELEMENTS(stages) ? stages[stage] : "Unknown");
        flag_word(rows, webkit_settings_get_feature_enabled(baseline, f) ? "1" : "0");
        flag_word(rows, webkit_settings_get_feature_enabled(live, f) ? "1" : "0");
        g_string_append_c(rows, '\n');
    }
    if (rows->len <= cap) memcpy(out, rows->str, rows->len);
    return rows->len;
}
