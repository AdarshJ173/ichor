// Names and passwords for sites. They live in the system's keyring, encrypted with the person's own password, and pass
// through here only while they are needed: never into an event, a log, the profile or Blood. ui/logins.js is in the page.
#include <libsoup/soup.h>

static const SecretSchema login_schema = {
    .name = ROUTER_APP ".Login", .flags = SECRET_SCHEMA_NONE,
    .attributes = {{"site", SECRET_SCHEMA_ATTRIBUTE_STRING}, {"origin", SECRET_SCHEMA_ATTRIBUTE_STRING}, {"name", SECRET_SCHEMA_ATTRIBUTE_STRING}, {NULL, 0}}
};
enum { LOGIN_AWAY, LOGIN_HERE, LOGIN_ALL, LOGIN_NEW };  // what an EV_LOGIN says
enum { LOGIN_MOST = 6, LOGIN_LONGEST = 2048 };

struct Login { char *origin, *name, *word; };

static void wipe(char *s) {
    if (s) explicit_bzero(s, strlen(s));
    g_free(s);
}

static void login_free(gpointer data) {
    Login *l = data;
    wipe(l->word);
    g_free(l->origin);
    g_free(l->name);
    g_free(l);
}

static void on_login_kept(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o; (void)data;
    if (!secret_password_store_finish(r, NULL)) toast("Your keyring didn’t take the password");
}

// What a login is looked up by: example.com for all of https://…example.com, and the exact place for anything else.
static char *login_site(const char *origin) {
    g_autoptr(GUri) uri = g_str_has_prefix(origin, "https://") ? g_uri_parse(origin, G_URI_FLAGS_ENCODED, NULL) : NULL;
    const char *base = uri ? soup_tld_get_base_domain(g_uri_get_host(uri), NULL) : NULL;
    return g_strdup(base ? base : origin);
}

static void login_keep(const Login *l) {
    g_autofree char *site = login_site(l->origin), *label = g_strdup_printf("%s in Ichor", l->origin);
    secret_password_store(&login_schema, SECRET_COLLECTION_DEFAULT, label, l->word, NULL, on_login_kept, NULL,
                          "site", site, "origin", l->origin, "name", l->name, NULL);
}

// Where the page in front of the person really is, or NULL when that is nowhere to sign in.
static char *login_origin(WebKitWebView *v) {
    const char *here = g_object_get_data(G_OBJECT(v), "ic-here");
    if (!here || g_object_get_data(G_OBJECT(v), "ic-trouble") || !(g_str_has_prefix(here, "https://") || g_str_has_prefix(here, "http://"))) return NULL;
    g_autoptr(WebKitSecurityOrigin) origin = webkit_security_origin_new_for_uri(here);
    return origin ? webkit_security_origin_to_string(origin) : NULL;
}

// ---------------------------------------------------------------- the list under a field

typedef struct { uint32_t id, serial; char *origin; graphene_rect_t at; } Spot;
static struct { uint32_t id, serial; char *origin; GList *all; int most; } offered;  // what is on screen now
static GList *listed;                                                      // what the settings show

static void spot_free(Spot *s) {
    g_free(s->origin);
    g_free(s);
}
G_DEFINE_AUTOPTR_CLEANUP_FUNC(Spot, spot_free)

static void withdraw(void) {
    g_list_free_full(g_steal_pointer(&offered.all), g_object_unref);
    g_clear_pointer(&offered.origin, g_free);
    offered.id = 0;
    offered.serial++;
}

// Something a login says about itself, on one line.
static char *login_says(gpointer login, const char *what) {
    g_autoptr(GHashTable) all = secret_retrievable_get_attributes(login);
    const char *said = all ? g_hash_table_lookup(all, what) : NULL;
    return g_strdelimit(g_strdup(said ? said : ""), "\n\t", ' ');
}

// Where a field is over the window, how big it is, and how much room there is around it.
static char *spot_says(WebKitWebView *v, const graphene_rect_t *field) {
    float zoom = (float)webkit_web_view_get_zoom_level(v);
    graphene_point_t in = GRAPHENE_POINT_INIT(field->origin.x * zoom, field->origin.y * zoom), at = in;
    if (!gtk_widget_compute_point(GTK_WIDGET(v), UI("stage"), &in, &at)) at = in;
    return g_strdup_printf("%d %d %d %d %d %d", (int)at.x, (int)at.y, (int)(field->size.width * zoom), (int)(field->size.height * zoom),
                           gtk_widget_get_width(UI("stage")), gtk_widget_get_height(UI("stage")));
}

static int by_place(gconstpointer a, gconstpointer b, gpointer origin) {
    g_autofree char *x = login_says((gpointer)a, "origin"), *y = login_says((gpointer)b, "origin");
    int near = !strcmp(y, origin) - !strcmp(x, origin);
    if (near) return near;
    guint64 p = secret_retrievable_get_modified((gpointer)a), q = secret_retrievable_get_modified((gpointer)b);
    return p < q ? 1 : p > q ? -1 : 0;
}

static void on_logins_found(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o;
    g_autoptr(Spot) s = data;
    GList *all = secret_password_search_finish(r, NULL);
    WebKitWebView *v = VIEW(s->id);
    if (!v || !all || s->serial != offered.serial) { g_list_free_full(all, g_object_unref); return; }
    all = g_list_sort_with_data(all, by_place, s->origin);
    g_autofree char *spot = spot_says(v, &s->at);
    g_autoptr(GString) text = g_string_new(spot);
    int n = 0;
    for (GList *l = all; l && n < LOGIN_MOST; l = l->next, n++) {
        g_autofree char *name = login_says(l->data, "name"), *origin = login_says(l->data, "origin");
        g_string_append_printf(text, "\n%s\t%s", name, strcmp(origin, s->origin) ? origin : "");
    }
    offered.id = s->id;
    offered.origin = g_steal_pointer(&s->origin);
    offered.all = all;
    push(EV_LOGIN, s->id, LOGIN_HERE, n, text->str);
}

typedef struct { uint32_t id; char *origin, *name; } Fill;

static void on_fill_word(GObject *o, GAsyncResult *r, gpointer data) {
    g_autofree Fill *f = data;
    g_autofree char *origin = f->origin, *name = f->name;
    g_autoptr(SecretValue) word = secret_retrievable_retrieve_secret_finish(SECRET_RETRIEVABLE(o), r, NULL);
    WebKitWebView *v = VIEW(f->id);
    g_autofree char *now = v ? login_origin(v) : NULL;
    const char *text = word ? secret_value_get_text(word) : NULL;
    if (!text) { toast("Your keyring is locked"); return; }
    if (!now || strcmp(now, origin)) return;
    GVariantDict with;
    g_variant_dict_init(&with, NULL);
    g_variant_dict_insert(&with, "origin", "s", origin);
    g_variant_dict_insert(&with, "name", "s", name);
    g_variant_dict_insert(&with, "word", "s", text);
    webkit_web_view_call_async_javascript_function(v, "globalThis.ichorLogins?.fill(origin, name, word)", -1,
                                                   g_variant_dict_end(&with), PAGE_WORLD, NULL, NULL, NULL, NULL);
}

// The person picked one from the list under the field.
void ic_login_fill(uint32_t which) {
    gpointer login = g_list_nth_data(offered.all, which);
    if (login) {
        Fill *f = g_new(Fill, 1);
        *f = (Fill){ offered.id, g_strdup(offered.origin), login_says(login, "name") };
        secret_retrievable_retrieve_secret(login, NULL, on_fill_word, f);
    }
    withdraw();
}

// ---------------------------------------------------------------- one that Ichor makes up

static uint32_t chance(uint32_t below) {
    uint32_t n, most = UINT32_MAX - UINT32_MAX % below;
    do if (getentropy(&n, sizeof n)) g_error("no randomness"); while (n >= most);
    return n % below;
}

// Three groups of six, like "kT4mpa-wXe9rh-b7NcQz": about 100 bits, and still something one can type on a television.
// Nothing in it looks like anything else. Shorter where the field takes less, but never below eight.
static char *make_word(int most) {
    static const char signs[] = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    int n = most >= 8 && most < 20 ? most : 20;
    char *word = g_malloc0((gsize)n + 1);
    for (gboolean low = FALSE, high = FALSE, digit = FALSE; !low || !high || !digit;) {
        low = high = digit = FALSE;
        int dash = n == 20 ? 0 : 1 + (int)chance((uint32_t)n - 2);
        for (int i = 0; i < n; i++) {
            word[i] = dash ? (i == dash ? '-' : signs[chance(sizeof signs - 1)]) : i == 6 || i == 13 ? '-' : signs[chance(sizeof signs - 1)];
            low = low || g_ascii_islower(word[i]);
            high = high || g_ascii_isupper(word[i]);
            digit = digit || g_ascii_isdigit(word[i]);
        }
    }
    return word;
}

static void free_word(gpointer word) { wipe(word); }

// The person wants the strong one.
void ic_login_new(void) {
    WebKitWebView *v = VIEW(offered.id);
    g_autofree char *now = v ? login_origin(v) : NULL;
    if (now && !g_strcmp0(now, offered.origin) && !webkit_network_session_is_ephemeral(webkit_web_view_get_network_session(v))) {
        char *word = make_word(offered.most);
        GVariantDict with;
        g_variant_dict_init(&with, NULL);
        g_variant_dict_insert(&with, "origin", "s", now);
        g_variant_dict_insert(&with, "word", "s", word);
        webkit_web_view_call_async_javascript_function(v, "globalThis.ichorLogins?.make(origin, word)", -1, g_variant_dict_end(&with), PAGE_WORLD, NULL, NULL, NULL, NULL);
        g_object_set_data_full(G_OBJECT(v), "ic-login-made", word, free_word);
    }
    withdraw();
}

// Nobody has seen a password that Ichor made, so it is kept as soon as it is sent. Only where there is an older one for the
// same name does it wait, as always, for the site to take it and for the person to agree.
static void on_made_known(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o;
    Login *l = data;
    GList *all = secret_password_search_finish(r, NULL);
    gboolean there = FALSE;
    for (GList *k = all; k; k = k->next) {
        g_autofree char *origin = login_says(k->data, "origin"), *name = login_says(k->data, "name");
        there = there || (!strcmp(origin, l->origin) && !strcmp(name, l->name));
    }
    g_list_free_full(all, g_object_unref);
    if (!there) { login_keep(l); toast("The new password is in your keyring"); }
    login_free(l);
}

static void login_made(const Login *sent) {
    Login *l = g_new0(Login, 1);
    *l = (Login){ g_strdup(sent->origin), g_strdup(sent->name), g_strdup(sent->word) };
    g_autofree char *site = login_site(l->origin);
    secret_password_search(&login_schema, SECRET_SEARCH_ALL | SECRET_SEARCH_UNLOCK, NULL, on_made_known, l, "site", site, NULL);
}

// ---------------------------------------------------------------- a new one

static void on_login_known(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o;
    uint32_t id = ID(data);
    GList *all = secret_password_search_finish(r, NULL);
    WebKitWebView *v = VIEW(id);
    Login *l = v ? g_object_steal_data(G_OBJECT(v), "ic-login") : NULL;
    GList *same = NULL;
    for (GList *k = all; l && k; k = k->next) {
        g_autofree char *origin = login_says(k->data, "origin"), *name = login_says(k->data, "name");
        // A form that only asks for the password means the one name there is.
        if (!strcmp(origin, l->origin) && (!*l->name || !strcmp(name, l->name))) same = g_list_prepend(same, k->data);
    }
    gboolean known = FALSE;
    for (GList *k = same; k; k = k->next) {
        g_autoptr(SecretValue) word = secret_retrievable_retrieve_secret_sync(k->data, NULL, NULL);
        known = known || (word && !g_strcmp0(secret_value_get_text(word), l->word));
    }
    if (l && !known) {
        if (!*l->name && same && !same->next) { g_free(l->name); l->name = login_says(same->data, "name"); }
        g_autofree char *text = g_strdup_printf("%s\n%s", l->origin, l->name);
        uint32_t what = same ? WANT_LOGIN_NEW : WANT_LOGIN;
        push(EV_WANT, id, want_new((Want){ .login = g_steal_pointer(&l), .id = id, .what = what }), what, text);
    }
    if (l) login_free(l);
    g_list_free(same);
    g_list_free_full(all, g_object_unref);
}

// The page took it, as far as one can tell. Now is the time to ask, unless it is known already.
static void login_worked(WebKitWebView *v, uint32_t id) {
    Login *l = g_object_get_data(G_OBJECT(v), "ic-login");
    if (!l) return;
    g_autofree char *site = login_site(l->origin);
    secret_password_search(&login_schema, SECRET_SEARCH_ALL | SECRET_SEARCH_UNLOCK | SECRET_SEARCH_LOAD_SECRETS, NULL, on_login_known, DATA(id), "site", site, NULL);
}

static gboolean look_for_field(gpointer id);

static void on_still_wanted(GObject *o, GAsyncResult *r, gpointer id) {
    g_autoptr(JSCValue) says = webkit_web_view_evaluate_javascript_finish(WEBKIT_WEB_VIEW(o), r, NULL);
    int wants = says && jsc_value_is_number(says) ? jsc_value_to_int32(says) : 1;
    if (wants == 0) login_worked(WEBKIT_WEB_VIEW(o), ID(id));
    else if (wants == 2) g_timeout_add(1000, look_for_field, id);
    else g_object_set_data(G_OBJECT(o), "ic-login", NULL);  // it asks again, so it was wrong
}

static gboolean look_for_field(gpointer id) {
    WebKitWebView *v = VIEW(ID(id));
    if (v && g_object_get_data(G_OBJECT(v), "ic-login"))
        webkit_web_view_evaluate_javascript(v, "globalThis.ichorLogins?.wants() ?? 0", -1, PAGE_WORLD, NULL, NULL, on_still_wanted, id);
    return G_SOURCE_REMOVE;
}

// Another page after a sign-in. Often it only leads on to the next, so it gets a moment.
static void login_moved_on(WebKitWebView *v, uint32_t id) {
    if (offered.id == id) withdraw();
    if (g_object_get_data(G_OBJECT(v), "ic-login")) g_timeout_add(1200, look_for_field, DATA(id));
}

// ---------------------------------------------------------------- what a page says

static char *said_text(JSCValue *said, const char *what) {
    g_autoptr(JSCValue) v = jsc_value_object_get_property(said, what);
    char *text = v && jsc_value_is_string(v) ? jsc_value_to_string(v) : NULL;
    if (text && strlen(text) > LOGIN_LONGEST) g_clear_pointer(&text, wipe);
    return text ? text : g_strdup("");
}

static float said_number(JSCValue *said, const char *what) {
    g_autoptr(JSCValue) v = jsc_value_object_get_property(said, what);
    double n = v && jsc_value_is_number(v) ? jsc_value_to_double(v) : 0;
    return isfinite(n) ? (float)CLAMP(n, -10000, 10000) : 0;
}

static void on_login_said(WebKitUserContentManager *content, JSCValue *said, gpointer id) {
    (void)content;
    WebKitWebView *v = VIEW(ID(id));
    g_autofree char *origin = v ? login_origin(v) : NULL, *kind = said_text(said, "kind");
    if (!origin) return;
    if (!strcmp(kind, "field")) {
        withdraw();
        Spot *s = g_new0(Spot, 1);
        *s = (Spot){ ID(id), offered.serial, g_strdup(origin), GRAPHENE_RECT_INIT(said_number(said, "x"), said_number(said, "y"), said_number(said, "width"), said_number(said, "height")) };
        g_autofree char *site = login_site(origin);
        secret_password_search(&login_schema, SECRET_SEARCH_ALL, NULL, on_logins_found, s, "site", site, NULL);
    } else if (!strcmp(kind, "new")) {
        withdraw();
        // In a private tab, or when nothing is to be kept, a password nobody has seen would be lost.
        if (engine_wants[ENGINE_NO_LOGINS] || webkit_network_session_is_ephemeral(webkit_web_view_get_network_session(v))) return;
        graphene_rect_t at = GRAPHENE_RECT_INIT(said_number(said, "x"), said_number(said, "y"), said_number(said, "width"), said_number(said, "height"));
        g_autofree char *spot = spot_says(v, &at);
        offered.id = ID(id);
        offered.origin = g_steal_pointer(&origin);
        offered.most = (int)said_number(said, "most");
        push(EV_LOGIN, ID(id), LOGIN_NEW, 0, spot);
    } else if (!strcmp(kind, "leave")) {
        withdraw();
        push(EV_LOGIN, ID(id), LOGIN_AWAY, 0, NULL);
    } else if (!strcmp(kind, "forget")) {
        g_object_set_data(G_OBJECT(v), "ic-login", NULL);
    } else if (!strcmp(kind, "gone")) {
        login_worked(v, ID(id));
    } else if (!strcmp(kind, "name")) {
        // Some sites ask for the name on one page and for the password on the next.
        g_object_set_data_full(G_OBJECT(v), "ic-login-name", g_strconcat(origin, "\n", g_strdelimit(said_text(said, "name"), "\n\t", ' '), NULL), g_free);
    } else if (!strcmp(kind, "sent") && !engine_wants[ENGINE_NO_LOGINS] && !webkit_network_session_is_ephemeral(webkit_web_view_get_network_session(v))) {
        Login *l = g_new0(Login, 1);
        *l = (Login){ g_strdup(origin), g_strdelimit(said_text(said, "name"), "\n\t", ' '), said_text(said, "word") };
        const char *before = g_object_get_data(G_OBJECT(v), "ic-login-name");
        gsize n = strlen(origin);
        if (!*l->name && before && !strncmp(before, origin, n) && before[n] == '\n') { g_free(l->name); l->name = g_strdup(before + n + 1); }
        const char *made = g_object_get_data(G_OBJECT(v), "ic-login-made");
        if (made && !strcmp(made, l->word)) {
            login_made(l);
            g_object_set_data(G_OBJECT(v), "ic-login-made", NULL);
        }
        g_object_set_data_full(G_OBJECT(v), "ic-login", l, login_free);
    }
}

// ---------------------------------------------------------------- all of them, for the settings

static void on_login_list(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o; (void)data;
    g_list_free_full(listed, g_object_unref);
    listed = secret_password_search_finish(r, NULL);
    g_autoptr(GString) text = g_string_new(NULL);
    for (GList *l = listed; l; l = l->next) {
        g_autofree char *origin = login_says(l->data, "origin"), *name = login_says(l->data, "name");
        g_string_append_printf(text, "%s%s\t%s", text->len ? "\n" : "", name, origin);
    }
    push(EV_LOGIN, 0, LOGIN_ALL, g_list_length(listed), text->str);
}

void ic_login_list(void) {
    secret_password_search(&login_schema, SECRET_SEARCH_ALL | SECRET_SEARCH_UNLOCK, NULL, on_login_list, NULL, NULL);
}

static void on_login_gone(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o; (void)data;
    if (!secret_password_clear_finish(r, NULL)) toast("Your keyring didn’t let go of it");
    ic_login_list();
}

static gboolean empty_clipboard(gpointer ours) {
    GdkClipboard *c = gtk_widget_get_clipboard(UI("window"));
    if (gdk_clipboard_get_content(c) == ours) gdk_clipboard_set_content(c, NULL);
    g_object_unref(ours);
    return G_SOURCE_REMOVE;
}

static void on_copy_word(GObject *o, GAsyncResult *r, gpointer data) {
    (void)data;
    g_autoptr(SecretValue) word = secret_retrievable_retrieve_secret_finish(SECRET_RETRIEVABLE(o), r, NULL);
    const char *text = word ? secret_value_get_text(word) : NULL;
    if (!text) { toast("Your keyring is locked"); return; }
    // Programs that remember what was copied leave this one out.
    g_autoptr(GBytes) hint = g_bytes_new_static("secret", 6);
    GdkContentProvider *both[] = { gdk_content_provider_new_typed(G_TYPE_STRING, text), gdk_content_provider_new_for_bytes("x-kde-passwordManagerHint", hint) };
    GdkContentProvider *all = gdk_content_provider_new_union(both, 2);
    gdk_clipboard_set_content(gtk_widget_get_clipboard(UI("window")), all);
    g_timeout_add_seconds(60, empty_clipboard, all);
    toast("Copied. It leaves the clipboard in a minute.");
}

// 0 forgets one of the list, 1 copies its password.
void ic_login_do(uint32_t which, int32_t what) {
    gpointer login = g_list_nth_data(listed, which);
    if (!login) return;
    if (what) { secret_retrievable_retrieve_secret(login, NULL, on_copy_word, NULL); return; }
    g_autoptr(GHashTable) says = secret_retrievable_get_attributes(login);
    secret_password_clearv(&login_schema, says, NULL, on_login_gone, NULL);
}
