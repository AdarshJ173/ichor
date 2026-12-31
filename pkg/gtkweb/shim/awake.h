// The screen stays on while somebody watches a video. WebKit asks for that from inside its sandbox, where the desktop
// refuses to listen, so it only works in fullscreen. Ichor asks by itself. See ui/watching.js.

static guint watched;       // pages somebody watches a video in
static guint32 awake;       // what the desktop calls our wish, or 0
static gboolean asking;     // it hasn't answered yet
static guint letting_go;

static void screen_call(GDBusConnection *bus, const char *what, GVariant *with, const char *gives, GAsyncReadyCallback done) {
    g_dbus_connection_call(bus, "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", what, with,
                           gives ? G_VARIANT_TYPE(gives) : NULL, G_DBUS_CALL_FLAGS_NONE, -1, NULL, done, NULL);
}

static void on_kept_awake(GObject *bus, GAsyncResult *r, gpointer unused) {
    (void)unused;
    // Not every desktop has this. Then its own settings decide.
    g_autoptr(GVariant) answer = g_dbus_connection_call_finish(G_DBUS_CONNECTION(bus), r, NULL);
    asking = FALSE;
    if (answer) g_variant_get(answer, "(u)", &awake);
    if (awake && !watched) { screen_call(G_DBUS_CONNECTION(bus), "UnInhibit", g_variant_new("(u)", awake), NULL, NULL); awake = 0; }
}

static void on_bus(GObject *o, GAsyncResult *r, gpointer unused) {
    (void)o; (void)unused;
    g_autoptr(GDBusConnection) bus = g_bus_get_finish(r, NULL);
    if (bus && watched && !awake) screen_call(bus, "Inhibit", g_variant_new("(ss)", "Ichor", "A video is playing"), "(u)", on_kept_awake);
    else asking = FALSE;
    if (bus && !watched && awake) { screen_call(bus, "UnInhibit", g_variant_new("(u)", awake), NULL, NULL); awake = 0; }
}

static gboolean lights_out(gpointer unused) {
    (void)unused;
    letting_go = 0;
    if (!watched && awake) g_bus_get(G_BUS_TYPE_SESSION, NULL, on_bus, NULL);
    return G_SOURCE_REMOVE;
}

static void watched_less(gpointer unused) {
    (void)unused;
    // Between two videos of a feed there is only a moment.
    if (!--watched && !letting_go) letting_go = g_timeout_add_seconds(3, lights_out, NULL);
}

static void watching(WebKitWebView *v, gboolean on) {
    if (on == (g_object_get_data(G_OBJECT(v), "ic-watching") != NULL)) return;
    if (!on) { g_object_set_data(G_OBJECT(v), "ic-watching", NULL); return; }
    watched++;
    // However the page ends, its wish ends with it.
    g_object_set_data_full(G_OBJECT(v), "ic-watching", v, watched_less);
    if (awake || asking) return;
    asking = TRUE;
    g_bus_get(G_BUS_TYPE_SESSION, NULL, on_bus, NULL);
}

static void on_watching(WebKitUserContentManager *content, JSCValue *said, gpointer id) {
    (void)content;
    WebKitWebView *v = VIEW(ID(id));
    if (v) watching(v, jsc_value_to_boolean(said));
}
