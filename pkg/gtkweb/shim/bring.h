// Bookmarks and passwords from another browser. Nothing is looked for or read before the person asks for it, and nothing
// over there is ever changed. Passwords come from the file every browser can save them in: Ichor opens no other program's
// password store. They go from that file into the keyring and nowhere else, not even to Blood.
#include <sqlite3.h>

enum { BRING_TREE, BRING_PLACES, BRING_PAGE, BRING_KEYS };
#define BRING_MOST (64 * 1024 * 1024)

typedef struct { const char *name, *under; gboolean config; } Kin;

// Where browsers keep their profiles: below ~/.config, or else below the home.
static const Kin chromes[] = {
    {"Google Chrome", "google-chrome", TRUE}, {"Google Chrome", ".var/app/com.google.Chrome/config/google-chrome", FALSE},
    {"Chromium", "chromium", TRUE}, {"Chromium", ".var/app/org.chromium.Chromium/config/chromium", FALSE}, {"Chromium", "snap/chromium/common/chromium", FALSE},
    {"Brave", "BraveSoftware/Brave-Browser", TRUE}, {"Brave", ".var/app/com.brave.Browser/config/BraveSoftware/Brave-Browser", FALSE},
    {"Microsoft Edge", "microsoft-edge", TRUE}, {"Microsoft Edge", ".var/app/com.microsoft.Edge/config/microsoft-edge", FALSE},
    {"Vivaldi", "vivaldi", TRUE}, {"Opera", "opera", TRUE},
};
static const Kin foxes[] = {
    {"Firefox", ".mozilla/firefox", FALSE}, {"Firefox", "mozilla/firefox", TRUE}, {"Firefox", ".var/app/org.mozilla.firefox/.mozilla/firefox", FALSE}, {"Firefox", "snap/firefox/common/.mozilla/firefox", FALSE},
    {"Zen", ".zen", FALSE}, {"Zen", "zen", TRUE}, {"Zen", ".var/app/app.zen_browser.zen/.zen", FALSE},
    {"LibreWolf", ".librewolf", FALSE}, {"LibreWolf", "librewolf/librewolf", TRUE}, {"LibreWolf", ".var/app/io.gitlab.librewolf-community/.librewolf", FALSE},
    {"Floorp", ".floorp", FALSE}, {"Waterfox", ".waterfox", FALSE},
};

typedef struct { char *name, *profile, *path; int kind; int64_t when; } Source;

static void source_free(gpointer data) {
    Source *s = data;
    g_free(s->name); g_free(s->profile); g_free(s->path); g_free(s);
}

// When a file was last written, in nanoseconds. A running Firefox writes into the one beside it first.
static int64_t written_at(const char *path) {
    g_autofree char *wal = g_strconcat(path, "-wal", NULL);
    struct stat a, b;
    int64_t one = stat(path, &a) ? 0 : a.st_mtim.tv_sec * 1000000000LL + a.st_mtim.tv_nsec;
    int64_t two = stat(wal, &b) ? 0 : b.st_mtim.tv_sec * 1000000000LL + b.st_mtim.tv_nsec;
    return MAX(one, two);
}

static void look_there(GPtrArray *all, const Kin *kin, const char *file, int kind) {
    g_autofree char *base = g_build_filename(kin->config ? g_get_user_config_dir() : g_get_home_dir(), kin->under, NULL);
    g_autoptr(GDir) dir = g_dir_open(base, 0, NULL);
    const char *one = dir ? "." : NULL;  // Opera has no profiles: the file is right there.
    for (; one; one = g_dir_read_name(dir)) {
        g_autofree char *path = g_build_filename(base, one, file, NULL);
        struct stat st;
        if (stat(path, &st) || !S_ISREG(st.st_mode) || !st.st_size || strpbrk(path, "\t\n") || !g_utf8_validate(path, -1, NULL)) continue;
        int64_t when = written_at(path);
        // Firefox puts eight random letters before the name.
        const char *dot = kind == BRING_PLACES ? strchr(one, '.') : NULL;
        const char *profile = !strcmp(one, ".") ? "" : dot && dot[1] ? dot + 1 : one;
        for (guint i = 0; i < all->len; i++) {
            Source *s = g_ptr_array_index(all, i);
            if (strcmp(s->name, kin->name) || strcmp(s->profile, profile)) continue;
            // The same profile after a move. Only the one still in use counts.
            if (s->when < when) { g_free(s->path); s->path = g_strdup(path); s->when = when; }
            profile = NULL;
            break;
        }
        if (!profile) continue;
        Source *s = g_new(Source, 1);
        *s = (Source){ g_strdup(kin->name), g_strdup(profile), g_strdup(path), kind, when };
        g_ptr_array_add(all, s);
    }
}

static int by_use(gconstpointer a, gconstpointer b) {
    const Source *x = *(Source *const *)a, *y = *(Source *const *)b;
    return x->when < y->when ? 1 : x->when > y->when ? -1 : 0;
}

// Every profile with bookmarks on this computer, the one used last first: kind, file and name in each line.
uint64_t ic_bring_sources(uint8_t *out, size_t cap) {
    g_autoptr(GPtrArray) all = g_ptr_array_new_with_free_func(source_free);
    for (guint i = 0; i < G_N_ELEMENTS(chromes); i++) look_there(all, chromes + i, "Bookmarks", BRING_TREE);
    for (guint i = 0; i < G_N_ELEMENTS(foxes); i++) look_there(all, foxes + i, "places.sqlite", BRING_PLACES);
    g_ptr_array_sort(all, by_use);
    g_autoptr(GString) text = g_string_new(NULL);
    for (guint i = 0; i < all->len; i++) {
        Source *s = g_ptr_array_index(all, i);
        int same = 0;
        for (guint k = 0; k < all->len; k++) same += !strcmp(((Source *)g_ptr_array_index(all, k))->name, s->name);
        g_autofree char *line = g_strdup_printf("%d\t%s\t%s%s%s\n", s->kind, s->path, s->name, same > 1 && *s->profile ? "  ·  " : "", same > 1 ? s->profile : "");
        if (text->len + strlen(line) > cap) break;
        g_string_append(text, line);
    }
    memcpy(out, text->str, text->len);
    return text->len;
}

// ---------------------------------------------------------------- bookmarks

static void copy_to(const char *from, const char *to) {
    g_autoptr(GFile) a = g_file_new_for_path(from), b = g_file_new_for_path(to);
    g_file_copy(a, b, G_FILE_COPY_OVERWRITE, NULL, NULL, NULL, NULL);
}

// A running Firefox keeps its file locked and its newest bookmarks in a second one. So both are copied, and only the copies
// are opened.
static GString *read_places(const char *path) {
    g_autofree char *room = g_build_filename(cache_dir, "bring-XXXXXX", NULL);
    if (!g_mkdtemp_full(room, 0700)) return NULL;
    static const char *const ends[] = {"", "-wal", "-shm", "-journal"};
    g_autofree char *copy = g_build_filename(room, "places.sqlite", NULL);
    for (int i = 0; i < 2; i++) {
        g_autofree char *from = g_strconcat(path, ends[i], NULL), *to = g_strconcat(copy, ends[i], NULL);
        copy_to(from, to);
    }
    sqlite3 *db = NULL;
    sqlite3_stmt *all = NULL;
    GString *text = NULL;
    if (sqlite3_open_v2(copy, &db, SQLITE_OPEN_READWRITE, NULL) == SQLITE_OK) {
        sqlite3_db_config(db, SQLITE_DBCONFIG_DEFENSIVE, 1, NULL);
        sqlite3_db_config(db, SQLITE_DBCONFIG_TRUSTED_SCHEMA, 0, NULL);
        // The four places bookmarks can be in. Tags are bookmarks over there as well, but not for us.
        static const char ask[] =
            "WITH RECURSIVE f(id, path, deep) AS (SELECT id, '', 0 FROM moz_bookmarks WHERE guid IN ('toolbar_____','menu________','unfiled_____','mobile______') "
            "UNION ALL SELECT b.id, f.path || CASE f.path WHEN '' THEN '' ELSE '/' END || replace(coalesce(b.title, ''), '/', '-'), f.deep + 1 FROM moz_bookmarks b JOIN f ON b.parent = f.id WHERE b.type = 2 AND f.deep < 32) "
            "SELECT p.url, coalesce(b.title, ''), f.path FROM moz_bookmarks b JOIN f ON b.parent = f.id JOIN moz_places p ON p.id = b.fk WHERE b.type = 1 ORDER BY b.dateAdded LIMIT 20000";
        if (sqlite3_prepare_v2(db, ask, -1, &all, NULL) == SQLITE_OK) {
            text = g_string_new(NULL);
            while (sqlite3_step(all) == SQLITE_ROW && text->len < BRING_MOST) {
                for (int i = 0; i < 3; i++) {
                    const char *said = (const char *)sqlite3_column_text(all, i);
                    g_autofree char *one = g_utf8_make_valid(said ? said : "", -1);
                    g_string_append(text, g_strdelimit(one, "\t\r\n", ' '));
                    g_string_append_c(text, i < 2 ? '\t' : '\n');
                }
            }
        }
        sqlite3_finalize(all);
    }
    sqlite3_close(db);
    for (guint i = 0; i < G_N_ELEMENTS(ends); i++) {
        g_autofree char *gone = g_strconcat(copy, ends[i], NULL);
        g_unlink(gone);
    }
    g_rmdir(room);
    return text;
}

static GString *brought;  // what was read last, until Blood takes it

typedef struct { int kind; char *path; GString *text; } Bring;

static void bring_free(gpointer data) {
    Bring *b = data;
    if (b->text) g_string_free(b->text, TRUE);
    g_free(b->path);
    g_free(b);
}

static void bring_start(GTask *task, gpointer source, gpointer data, GCancellable *c) {
    (void)source; (void)c;
    Bring *b = data;
    struct stat st;
    if (stat(b->path, &st) || !S_ISREG(st.st_mode) || st.st_size > 4LL * BRING_MOST) b->text = NULL;
    else if (b->kind == BRING_PLACES) b->text = read_places(b->path);
    else if (st.st_size <= BRING_MOST) {
        g_autofree char *all = NULL;
        gsize n = 0;
        if (g_file_get_contents(b->path, &all, &n, NULL)) {
            g_autofree char *valid = g_utf8_make_valid(all, (gssize)n);
            b->text = g_string_new(valid);
        }
    }
    g_task_return_boolean(task, TRUE);
}

static void on_brought(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o; (void)data;
    Bring *b = g_task_get_task_data(G_TASK(r));
    if (brought) g_string_free(brought, TRUE);
    brought = g_steal_pointer(&b->text);
    push(EV_BROUGHT, 0, b->kind, brought ? (int64_t)brought->len : -1, NULL);
}

// Reads the bookmarks in a file, away from the window's thread. EV_BROUGHT says how long they are.
void ic_bring(int32_t kind, const uint8_t *path, size_t n) {
    Bring *b = g_new0(Bring, 1);
    *b = (Bring){ .kind = kind, .path = DUP(path, n) };
    g_autoptr(GTask) task = g_task_new(NULL, NULL, on_brought, NULL);
    g_task_set_task_data(task, b, bring_free);
    g_task_run_in_thread(task, bring_start);
}

uint64_t ic_brought(uint8_t *out, size_t cap) {
    uint64_t n = brought && brought->len <= cap ? brought->len : 0;
    if (n) memcpy(out, brought->str, n);
    if (brought) g_string_free(g_steal_pointer(&brought), TRUE);
    return n;
}

int32_t ic_save_text(const uint8_t *path, size_t n, const uint8_t *text, size_t len) {
    g_autofree char *to = DUP(path, n);
    return g_file_set_contents_full(to, (const char *)text, (gssize)len, G_FILE_SET_CONTENTS_CONSISTENT, 0600, NULL);
}

// ---------------------------------------------------------------- passwords

// The next field of a table, taken out of its quotes where it stands. Returns what ended it.
static char field_of(char **at, char sign, char **field) {
    char *in = *at, *out = *at;
    *field = out;
    if (*in == '"') {
        for (in++; *in && !(in[0] == '"' && in[1] != '"'); in++) {
            if (*in == '"') in++;
            *out++ = *in;
        }
        if (*in) in++;
    }
    while (*in && *in != sign && *in != '\n') *out++ = *in++;
    char end = *in;
    if (end) in++;
    if (out > *field && end != sign && out[-1] == '\r') out--;
    *out = 0;
    *at = in;
    return end;
}

enum { KEY_URL, KEY_NAME, KEY_WORD, KEY_FIELDS };

// What the columns are called by Chrome, Firefox, Safari, Bitwarden, 1Password, KeePassXC and the like. The first match counts.
static int column_of(const char *title) {
    static const char *const known[KEY_FIELDS][8] = {
        {"url", "login_uri", "website", "web site", "origin", "websites", "login url"},
        {"username", "login_username", "user name", "login", "user", "email", "login name"},
        {"password", "login_password", "pass"},
    };
    g_autofree char *low = g_ascii_strdown(title, -1);
    g_strstrip(low);
    for (int k = 0; k < KEY_FIELDS; k++) for (int i = 0; i < 8 && known[k][i]; i++) if (!strcmp(low, known[k][i])) return k;
    return -1;
}

// "https://example.com" out of any address there, written the way the engine writes an origin. NULL for apps and nonsense.
static char *origin_in(const char *url) {
    g_autofree char *whole = strstr(url, "://") ? g_strdup(url) : g_strconcat("https://", url, NULL);
    g_strstrip(whole);
    g_autoptr(GUri) uri = g_uri_parse(whole, G_URI_FLAGS_NONE, NULL);
    const char *scheme = uri ? g_uri_get_scheme(uri) : "", *host = uri ? g_uri_get_host(uri) : NULL;
    gboolean safe = !g_ascii_strcasecmp(scheme, "https");
    if (!host || !*host || (!safe && g_ascii_strcasecmp(scheme, "http"))) return NULL;
    g_autofree char *ascii = g_hostname_to_ascii(host), *low = ascii ? g_ascii_strdown(ascii, -1) : NULL;
    // A bare word may be a name somebody gave it, not a place.
    if (!low || (!strstr(url, "://") && !strchr(low, '.'))) return NULL;
    int port = g_uri_get_port(uri);
    gboolean six = strchr(low, ':') != NULL;
    g_autofree char *end = port > 0 && port != (safe ? 443 : 80) ? g_strdup_printf(":%d", port) : g_strdup("");
    return g_strdup_printf("%s://%s%s%s%s", safe ? "https" : "http", six ? "[" : "", low, six ? "]" : "", end);
}

typedef struct { char *path; int fresh, known, odd; gboolean read, failed; dev_t dev; ino_t ino; } Keys;
static Keys keys_from;  // the file they came from, in case it should go

static void keys_free(gpointer data) { g_free(((Keys *)data)->path); g_free(data); }

static void keys_start(GTask *task, gpointer source, gpointer data, GCancellable *c) {
    (void)source; (void)c;
    Keys *k = data;
    g_autofree char *all = NULL;
    gsize n = 0;
    struct stat st;
    if (!stat(k->path, &st) && S_ISREG(st.st_mode) && st.st_size <= BRING_MOST / 4 && g_file_get_contents(k->path, &all, &n, NULL)) {
        k->dev = st.st_dev;
        k->ino = st.st_ino;
        char *at = all, *field;
        if (n > 3 && !memcmp(at, "\xEF\xBB\xBF", 3)) at += 3;
        size_t first = strcspn(at, "\n");
        char sign = memchr(at, ',', first) ? ',' : memchr(at, ';', first) ? ';' : '\t';
        int where[KEY_FIELDS] = {-1, -1, -1}, most = 0;
        for (char end = sign; end == sign; most++) {
            end = field_of(&at, sign, &field);
            int kind = column_of(field);
            if (kind >= 0 && where[kind] < 0) where[kind] = most;
        }
        k->read = where[KEY_URL] >= 0 && where[KEY_WORD] >= 0;
        g_autoptr(GHashTable) here = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL);
        g_autoptr(GError) error = NULL;
        GList *old = k->read ? secret_password_search_sync(&login_schema, SECRET_SEARCH_ALL | SECRET_SEARCH_UNLOCK, NULL, &error, NULL) : NULL;
        for (GList *l = old; l; l = l->next) {
            g_autofree char *origin = login_says(l->data, "origin"), *name = login_says(l->data, "name");
            g_hash_table_add(here, g_strconcat(origin, "\n", name, NULL));
        }
        g_list_free_full(old, g_object_unref);
        k->failed = error != NULL;
        while (k->read && !k->failed && *at) {
            char *got[KEY_FIELDS] = {NULL, NULL, NULL};
            char end = sign;
            for (int i = 0; end == sign; i++) {
                end = field_of(&at, sign, &field);
                for (int j = 0; j < KEY_FIELDS; j++) if (where[j] == i) got[j] = field;
            }
            if (!got[KEY_URL] && !got[KEY_WORD]) continue;  // An empty line.
            if (!got[KEY_WORD] || !*got[KEY_WORD] || strlen(got[KEY_WORD]) > LOGIN_LONGEST || !g_utf8_validate(got[KEY_WORD], -1, NULL)) { k->odd++; continue; }
            g_autofree char *origin = got[KEY_URL] && g_utf8_validate(got[KEY_URL], -1, NULL) ? origin_in(got[KEY_URL]) : NULL;
            g_autofree char *name = g_utf8_make_valid(got[KEY_NAME] ? got[KEY_NAME] : "", -1);
            g_strdelimit(g_strstrip(name), "\r\n\t", ' ');
            if (!origin || strlen(name) > LOGIN_LONGEST) { k->odd++; continue; }
            // What Ichor knows already is newer, so it stays.
            if (!g_hash_table_add(here, g_strconcat(origin, "\n", name, NULL))) { k->known++; continue; }
            g_autofree char *site = login_site(origin), *label = g_strdup_printf("%s in Ichor", origin);
            if (!secret_password_store_sync(&login_schema, SECRET_COLLECTION_DEFAULT, label, got[KEY_WORD], NULL, NULL, "site", site, "origin", origin, "name", name, NULL)) { k->failed = TRUE; break; }
            k->fresh++;
        }
        explicit_bzero(all, n);
    }
    g_task_return_boolean(task, TRUE);
}

static void on_keys(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o; (void)data;
    Keys *k = g_task_get_task_data(G_TASK(r));
    g_free(keys_from.path);
    keys_from = *k;
    keys_from.path = g_strdup(k->path);
    g_autofree char *name = g_path_get_basename(k->path), *text = g_strdup_printf("%d\n%d\n%s", k->known, k->odd, name);
    push(EV_BROUGHT, k->failed, BRING_KEYS, k->read ? k->fresh : -1, text);
}

// Puts the passwords in a file into the keyring. EV_BROUGHT says how many were new, and its text how many were known
// already, how many had no place to belong to, and the name of the file. `id` is 1 when the keyring refused.
void ic_bring_keys(const uint8_t *path, size_t n) {
    Keys *k = g_new0(Keys, 1);
    k->path = DUP(path, n);
    g_autoptr(GTask) task = g_task_new(NULL, NULL, on_keys, NULL);
    g_task_set_task_data(task, k, keys_free);
    g_task_run_in_thread(task, keys_start);
}

// Deletes the file they came from, if it is still that one. Not into the trash: there anybody could still read it.
int32_t ic_bring_wipe(void) {
    struct stat st;
    gboolean same = keys_from.path && !lstat(keys_from.path, &st) && S_ISREG(st.st_mode) && st.st_dev == keys_from.dev && st.st_ino == keys_from.ino;
    return same && !g_unlink(keys_from.path);
}

static void on_file(GObject *o, GAsyncResult *r, gpointer id) {
    g_autoptr(GFile) f = gtk_file_dialog_open_finish(GTK_FILE_DIALOG(o), r, NULL);
    g_autofree char *path = f ? g_file_get_path(f) : NULL;
    push(EV_CHOSEN, ID(id), path != NULL, 0, path);
}

// Asks for a file with this ending.
void ic_ask_file(uint32_t id, const uint8_t *title, size_t n, const uint8_t *ending, size_t m) {
    g_autoptr(GtkFileDialog) d = gtk_file_dialog_new();
    g_autofree char *what = DUP(title, n), *end = DUP(ending, m);
    g_autoptr(GtkFileFilter) only = gtk_file_filter_new();
    gtk_file_filter_add_suffix(only, end);
    gtk_file_dialog_set_title(d, what);
    gtk_file_dialog_set_default_filter(d, only);
    gtk_file_dialog_open(d, GTK_WINDOW(UI("window")), NULL, on_file, DATA(id));
}
