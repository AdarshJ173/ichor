// What pages want from the person: camera, microphone, screen, place, notifications, and what was copied.
// Nothing is granted here. A request waits in a table until Blood answers it.
enum { WANT_CAMERA = 1, WANT_MIC = 2, WANT_PLACE = 4, WANT_NOTES = 8, WANT_CLIPS = 16, WANT_SCREEN = 32,
       WANT_LOGIN = 64, WANT_LOGIN_NEW = 128,  // Ichor itself wants to keep a password, or a new one for a name it knows
       WANT_QUERY = 256 };  // the page only wants to know how things are

typedef struct Login Login;  // see logins.h
static void login_keep(const Login *l);
static void login_free(gpointer login);

typedef struct {
    WebKitPermissionRequest *request;
    WebKitPermissionStateQuery *query;
    Login *login;
    uint32_t id, what;
} Want;

static GHashTable *wants;  // token -> Want

static void want_free(gpointer data) {
    Want *w = data;
    if (w->request) g_object_unref(w->request);
    if (w->query) webkit_permission_state_query_unref(w->query);
    if (w->login) login_free(w->login);
    g_free(w);
}

static uint32_t want_new(Want w) {
    static uint32_t last;
    if (!wants) wants = g_hash_table_new_full(NULL, NULL, NULL, want_free);
    g_hash_table_insert(wants, DATA(++last), g_memdup2(&w, sizeof w));
    return last;
}

static uint32_t wanted(WebKitPermissionRequest *req) {
    if (WEBKIT_IS_USER_MEDIA_PERMISSION_REQUEST(req)) {
        WebKitUserMediaPermissionRequest *m = WEBKIT_USER_MEDIA_PERMISSION_REQUEST(req);
        if (webkit_user_media_permission_is_for_display_device(m)) return WANT_SCREEN;
        return (webkit_user_media_permission_is_for_video_device(m) ? WANT_CAMERA : 0) | (webkit_user_media_permission_is_for_audio_device(m) ? WANT_MIC : 0);
    }
    if (WEBKIT_IS_GEOLOCATION_PERMISSION_REQUEST(req)) return WANT_PLACE;
    if (WEBKIT_IS_NOTIFICATION_PERMISSION_REQUEST(req)) return WANT_NOTES;
    if (WEBKIT_IS_CLIPBOARD_PERMISSION_REQUEST(req)) return WANT_CLIPS;
    // Locking the pointer can end the whole window: WebKit breaks the connection to the display when there is no mouse.
    // Copy protection, other sites' data and headsets are nothing Ichor offers.
    return 0;
}

static gboolean on_request(WebKitWebView *v, WebKitPermissionRequest *req, gpointer unused) {
    (void)unused;
    uint32_t id = ID(g_object_get_data(G_OBJECT(v), "ic-id")), what = wanted(req);
    if (!id || !what) { webkit_permission_request_deny(req); return TRUE; }
    uint32_t token = want_new((Want){ .request = g_object_ref(req), .id = id, .what = what });
    // While another page is on its way, the view already names that one. A page that is about to leave could ask in its name.
    push(EV_WANT, id, token, what, g_object_get_data(G_OBJECT(v), "ic-here"));
    return TRUE;
}

static gboolean on_query(WebKitWebView *v, WebKitPermissionStateQuery *q, gpointer id) {
    (void)v;
    static const struct { const char *name; uint32_t what; } names[] = {
        { "camera", WANT_CAMERA }, { "microphone", WANT_MIC }, { "geolocation", WANT_PLACE }, { "notifications", WANT_NOTES } };
    WebKitSecurityOrigin *origin = webkit_permission_state_query_get_security_origin(q);
    g_autofree char *site = origin ? webkit_security_origin_to_string(origin) : NULL;
    for (guint i = 0; i < G_N_ELEMENTS(names); i++) {
        if (strcmp(webkit_permission_state_query_get_name(q), names[i].name)) continue;
        uint32_t token = want_new((Want){ .query = webkit_permission_state_query_ref(q), .id = ID(id), .what = names[i].what });
        push(EV_WANT, ID(id), token, names[i].what | WANT_QUERY, site);
        return TRUE;
    }
    return FALSE;
}

// 1 yes, 0 no, 2 the person would have to be asked.
void ic_answer(uint32_t token, int32_t answer) {
    Want *w = wants ? g_hash_table_lookup(wants, DATA(token)) : NULL;
    if (!w) return;
    if (w->login) { if (answer == 1) login_keep(w->login); }
    else if (w->query) webkit_permission_state_query_finish(w->query, answer == 1 ? WEBKIT_PERMISSION_STATE_GRANTED :
                                                       answer == 0 ? WEBKIT_PERMISSION_STATE_DENIED : WEBKIT_PERMISSION_STATE_PROMPT);
    else if (answer == 1) webkit_permission_request_allow(w->request);
    else webkit_permission_request_deny(w->request);  // from then on WebKit itself wants a click before this page can ask again
    g_hash_table_remove(wants, DATA(token));
}

// ---------------------------------------------------------------- while it uses them

// Sets a number that belongs to a view and gives back the one before.
static uint32_t swap_number(WebKitWebView *v, const char *name, uint32_t to) {
    uint32_t was = ID(g_object_get_data(G_OBJECT(v), name));
    g_object_set_data(G_OBJECT(v), name, DATA(to));
    return was;
}

static uint32_t capture_now(WebKitWebView *v, uint32_t id) {
    const WebKitMediaCaptureState now[] = { webkit_web_view_get_camera_capture_state(v), webkit_web_view_get_microphone_capture_state(v), webkit_web_view_get_display_capture_state(v) };
    static const uint32_t what[] = { WANT_CAMERA, WANT_MIC, WANT_SCREEN };
    uint32_t uses = 0, paused = 0;
    for (guint i = 0; i < G_N_ELEMENTS(now); i++) {
        if (now[i] != WEBKIT_MEDIA_CAPTURE_STATE_NONE) uses |= what[i];
        if (now[i] == WEBKIT_MEDIA_CAPTURE_STATE_MUTED) paused |= what[i];
    }
    if (swap_number(v, "ic-uses", uses | paused << 8) != (uses | paused << 8)) push(EV_USES, id, uses, paused, NULL);
    return uses;
}

static gboolean look_again(gpointer id) {
    WebKitWebView *v = VIEW(ID(id));
    if (v && capture_now(v, ID(id))) return G_SOURCE_CONTINUE;
    if (v) swap_number(v, "ic-looks", 0);
    return G_SOURCE_REMOVE;
}

// At the end of a call WebKit sometimes doesn't say that the last one is off. So while something is on, look every second.
static void on_capture(WebKitWebView *v, GParamSpec *p, gpointer id) {
    (void)p;
    if (capture_now(v, ID(id)) && !swap_number(v, "ic-looks", 1)) g_timeout_add_seconds(1, look_again, id);
}

// Everything a page records: 0 ends it, 1 lets it go on, 2 pauses it.
void ic_capture(uint32_t id, int32_t state) {
    WebKitWebView *v = VIEW(id);
    if (!v) return;
    WebKitMediaCaptureState to = (WebKitMediaCaptureState)CLAMP(state, 0, 2);
    if (webkit_web_view_get_camera_capture_state(v)) webkit_web_view_set_camera_capture_state(v, to);
    if (webkit_web_view_get_microphone_capture_state(v)) webkit_web_view_set_microphone_capture_state(v, to);
    if (webkit_web_view_get_display_capture_state(v)) webkit_web_view_set_display_capture_state(v, to);
}

static void on_note_clicked(WebKitNotification *n, gpointer id) {
    (void)n;
    push(EV_CALLED, ID(id), 0, 0, NULL);
}

// WebKit puts it on the desktop. A click on it should lead back to the tab.
static gboolean on_note(WebKitWebView *v, WebKitNotification *n, gpointer id) {
    (void)v;
    g_signal_connect(n, "clicked", G_CALLBACK(on_note_clicked), id);
    return FALSE;
}

// ---------------------------------------------------------------- what pages have to know in advance

static GList *may_notify, *may_not_notify;

static void note_rules(WebKitWebContext *context, gpointer unused) {
    (void)unused;
    webkit_web_context_initialize_notification_permissions(context, may_notify, may_not_notify);
}

static GList *origins(const uint8_t *lines, size_t n) {
    g_autofree char *text = DUP(lines, n);
    g_auto(GStrv) all = g_strsplit(text, "\n", -1);
    GList *out = NULL;
    for (char **s = all; *s; s++) if (**s) out = g_list_prepend(out, webkit_security_origin_new_for_uri(*s));
    return out;
}

// Sites, one per line: those that may use the camera or microphone, those that may notify, and those that may not.
void ic_trust(const uint8_t *calls, size_t calls_n, const uint8_t *yes, size_t yes_n, const uint8_t *no, size_t no_n) {
    g_free(call_sites);
    call_sites = DUP(calls, calls_n);
    g_list_free_full(may_notify, (GDestroyNotify)webkit_security_origin_unref);
    g_list_free_full(may_not_notify, (GDestroyNotify)webkit_security_origin_unref);
    may_notify = origins(yes, yes_n);
    may_not_notify = origins(no, no_n);
    if (engine) note_rules(pages(), NULL);
}

// ---------------------------------------------------------------- what sites do without asking

enum { HOUSE_STARTS = 512, HOUSE_SCRIPTS = 1024 };  // as in core.permits; sound is not decided here
typedef struct { uint32_t yes, no; } House;
static GHashTable *houses[2];  // "https://a.example" -> House, for normal tabs and for private ones
static gboolean usually_starts = TRUE;

static GHashTable *read_house(const uint8_t *rules, size_t n) {
    GHashTable *all = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_free);
    g_autofree char *text = DUP(rules, n);
    g_auto(GStrv) lines = g_strsplit(text, "\n", -1);
    for (char **line = lines; *line; line++) {
        House h;
        int name = 0;
        if (sscanf(*line, "%u %u %n", &h.yes, &h.no, &name) == 2 && name) g_hash_table_insert(all, g_strdup(*line + name), g_memdup2(&h, sizeof h));
    }
    return all;
}

void ic_house(const uint8_t *rules, size_t rules_n, const uint8_t *lent, size_t lent_n, int32_t starts) {
    for (int i = 0; i < 2; i++) if (houses[i]) g_hash_table_unref(houses[i]);
    houses[0] = read_house(rules, rules_n);
    houses[1] = read_house(lent, lent_n);
    usually_starts = starts != 0;
}

// Only Ichor's own engine has a word for it.
int32_t ic_can_mute_scripts(void) {
    g_autoptr(GTypeClass) all = g_type_class_ref(WEBKIT_TYPE_WEBSITE_POLICIES);
    return g_object_class_find_property(G_OBJECT_CLASS(all), "ichor-scripts") != NULL;
}

// Lets a page load the way its site may. `loud`: the person went to a video, so that may start with sound.
static gboolean use_house(WebKitWebView *v, WebKitPolicyDecision *d, const char *uri, gboolean loud) {
    const char *at = uri && g_str_has_prefix(uri, "http") ? strstr(uri, "://") : NULL;
    GHashTable *all = houses[webkit_network_session_is_ephemeral(webkit_web_view_get_network_session(v))];
    if (!at || !all) return FALSE;
    g_autofree char *scheme = g_strndup(uri, at + 3 - uri), *front = g_strndup(at + 3, strcspn(at + 3, "/?#"));
    const char *host = strrchr(front, '@');
    g_autofree char *low = g_ascii_strdown(host ? host + 1 : front, -1), *site = g_strconcat(scheme, low, NULL);
    const House *h = g_hash_table_lookup(all, site);
    gboolean starts = h && (h->yes | h->no) & HOUSE_STARTS ? h->yes & HOUSE_STARTS : usually_starts;
    WebKitAutoplayPolicy videos = !starts ? WEBKIT_AUTOPLAY_DENY : loud ? WEBKIT_AUTOPLAY_ALLOW : WEBKIT_AUTOPLAY_ALLOW_WITHOUT_SOUND;
    g_autoptr(WebKitWebsitePolicies) how = ic_can_mute_scripts() ?
        g_object_new(WEBKIT_TYPE_WEBSITE_POLICIES, "autoplay", videos, "ichor-scripts", !(h && h->no & HOUSE_SCRIPTS), NULL) :
        webkit_website_policies_new_with_policies("autoplay", videos, NULL);
    webkit_policy_decision_use_with_policies(d, how);
    return TRUE;
}

// Whether the desktop tells programs where this computer is.
int32_t ic_place_known(void) {
    GSettingsSchemaSource *all = g_settings_schema_source_get_default();
    g_autoptr(GSettingsSchema) schema = all ? g_settings_schema_source_lookup(all, "org.gnome.system.location", TRUE) : NULL;
    if (!schema) return 1;
    g_autoptr(GSettings) s = g_settings_new("org.gnome.system.location");
    return g_settings_get_boolean(s, "enabled");
}

// For tests: WebKit's own pretend cameras, microphones and screens instead of real ones.
void ic_pretend(void) { webkit_settings_set_enable_mock_capture_devices(engine_settings(), TRUE); }
