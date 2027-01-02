// Keeps the devices of one person in step. What leaves here is sealed, and the key for that lives in the system's keyring
// and in this file: never in the profile, a log or an event. Blood only hands on a code that the person types. How and why: research/sync.md. sync/vectors.json has
// examples that this has to match.
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/rand.h>

enum { SYNC_SECRET = 19, SYNC_CODE = 32, SYNC_MOST = 8 * 1024 * 1024, SYNC_TEXT = 128 * 1024 };
// EV_SYNC with `id` 0 speaks of the key: `a` is one of these. With another `id` it answers `ic_sync_ask`: `a` is the HTTP
// status, or 0 when nobody was there, and `ic_sync_reply` has the
// rest, once.
enum { SYNC_NO_KEY, SYNC_KEY, SYNC_BAD_CODE, SYNC_NO_KEYRING };

static const SecretSchema sync_schema = {
    .name = ROUTER_APP ".Sync", .flags = SECRET_SCHEMA_DONT_MATCH_NAME,
    .attributes = {{"application", SECRET_SCHEMA_ATTRIBUTE_STRING}, {"use", SECRET_SCHEMA_ATTRIBUTE_STRING}, {NULL, 0}}
};
static guint8 sync_secret[SYNC_SECRET];
static gboolean sync_ready;
static char *sync_server;
static GHashTable *sync_runs, *sync_replies; // number -> GCancellable of those under way, and what came back

// ---------------------------------------------------------------- the code

static const char sync_letters[] = "0123456789abcdefghjkmnpqrstvwxyz";

static guint8 sync_mark(const guint8 secret[SYNC_SECRET]) {
    guint8 sum[32];
    g_autoptr(GChecksum) c = g_checksum_new(G_CHECKSUM_SHA256);
    g_checksum_update(c, (const guchar *)"ichor code 1", 12);
    g_checksum_update(c, secret, SYNC_SECRET);
    gsize n = sizeof sum;
    g_checksum_get_digest(c, sum, &n);
    return sum[0];
}

static char *sync_code_of(const guint8 secret[SYNC_SECRET]) {
    guint8 all[SYNC_SECRET + 1];
    memcpy(all, secret, SYNC_SECRET);
    all[SYNC_SECRET] = sync_mark(secret);
    GString *out = g_string_new(NULL);
    for (guint bit = 0; bit < 160; bit += 5) {
        guint pair = all[bit / 8] << 8 | (bit / 8 + 1 < sizeof all ? all[bit / 8 + 1] : 0);
        if (bit && bit % 20 == 0) g_string_append_c(out, '-');
        g_string_append_c(out, sync_letters[pair >> (11 - bit % 8) & 31]);
    }
    explicit_bzero(all, sizeof all);
    return g_string_free(out, FALSE);
}

static gboolean sync_read_code(const char *text, guint8 secret[SYNC_SECRET]) {
    guint8 all[SYNC_SECRET + 1] = {0};
    guint n = 0;
    for (; *text; text++) {
        char c = g_ascii_tolower(*text);
        if (c == 'o') c = '0';
        if (c == 'i' || c == 'l') c = '1';
        const char *at = strchr(sync_letters, c);
        if (!at) continue;
        if (n == SYNC_CODE) return FALSE;
        guint value = (guint)(at - sync_letters) << (11 - n * 5 % 8);
        all[n * 5 / 8] |= value >> 8;
        if (n * 5 / 8 + 1 < sizeof all) all[n * 5 / 8 + 1] |= value & 255;
        n++;
    }
    gboolean fine = n == SYNC_CODE && sync_mark(all) == all[SYNC_SECRET];
    if (fine) memcpy(secret, all, SYNC_SECRET);
    explicit_bzero(all, sizeof all);
    return fine;
}

static void sync_say(int64_t what) { push(EV_SYNC, 0, what, 0, NULL); }

static void sync_found(GObject *o, GAsyncResult *res, gpointer data) {
    (void)o; (void)data;
    g_autoptr(GError) error = NULL;
    char *code = secret_password_lookup_finish(res, &error);
    sync_ready = code && sync_read_code(code, sync_secret);
    secret_password_free(code);
    sync_say(sync_ready ? SYNC_KEY : error ? SYNC_NO_KEYRING : SYNC_NO_KEY);
}

// Only what the keyring has taken counts. Else the key would be gone with this window, and everything sealed with it.
static void sync_kept(GObject *o, GAsyncResult *res, gpointer data) {
    (void)o; (void)data;
    sync_ready = secret_password_store_finish(res, NULL);
    if (!sync_ready) explicit_bzero(sync_secret, sizeof sync_secret);
    sync_say(sync_ready ? SYNC_KEY : SYNC_NO_KEYRING);
}

static void sync_keep(void) {
    char *code = sync_code_of(sync_secret);
    secret_password_store(&sync_schema, SECRET_COLLECTION_DEFAULT, "Ichor sync code", code, NULL, sync_kept, NULL,
                          "application", ROUTER_APP, "use", "sync", NULL);
    wipe(code);
}

// The one the keyring has. The answer comes as EV_SYNC.
void ic_sync_load(void) {
    if (sync_ready) { sync_say(SYNC_KEY); return; }
    secret_password_lookup(&sync_schema, NULL, sync_found, NULL, "application", ROUTER_APP, "use", "sync", NULL);
}

// A new one, or with a code the one another device has.
void ic_sync_begin(const uint8_t *code, size_t n) {
    sync_ready = FALSE;
    if (!n) { if (RAND_bytes(sync_secret, sizeof sync_secret) != 1) { sync_say(SYNC_NO_KEYRING); return; } sync_keep(); return; }
    char *text = DUP(code, n);
    gboolean fine = sync_read_code(text, sync_secret);
    wipe(text);
    if (fine) sync_keep(); else sync_say(SYNC_BAD_CODE);
}

static void sync_cleared(GObject *o, GAsyncResult *res, gpointer data) { (void)o; (void)data; secret_password_clear_finish(res, NULL); }

// This device forgets it. The others go on.
void ic_sync_forget(void) {
    sync_ready = FALSE;
    explicit_bzero(sync_secret, sizeof sync_secret);
    secret_password_clear(&sync_schema, NULL, sync_cleared, NULL, "application", ROUTER_APP, "use", "sync", NULL);
}

// Writes the code where the person can read it, and nowhere else. `into` 0 puts it on the clipboard.
int32_t ic_sync_show(uint32_t into) {
    GtkWidget *w = into ? WIDGET(into) : NULL;
    if (!sync_ready || (into && !GTK_IS_LABEL(w))) return 0;
    char *code = sync_code_of(sync_secret);
    if (w) {
        char *says = g_strconcat(code, "\nWrite it down. It brings in your next device, and nobody can send you a new one.", NULL);
        gtk_label_set_text(GTK_LABEL(w), says);
        wipe(says);
    }
    else gdk_clipboard_set_text(gdk_display_get_clipboard(gdk_display_get_default()), code);
    wipe(code);
    return 1;
}

// ---------------------------------------------------------------- sealing

static void sync_derive(const char *what, size_t n, guint8 out[32]) {
    static const guint8 none[32];
    guint8 first[32];
    unsigned len = 32;
    HMAC(EVP_sha256(), none, sizeof none, sync_secret, sizeof sync_secret, first, &len);
    g_autofree guint8 *info = g_malloc(n + 1);
    memcpy(info, what, n);
    info[n] = 1;
    HMAC(EVP_sha256(), first, sizeof first, info, n + 1, out, &len);
    explicit_bzero(first, sizeof first);
}

static char *sync_base64(const guint8 *raw, gsize n) {
    char *text = g_base64_encode(raw, n);
    char *end = strchr(text, '=');
    if (end) *end = 0;
    for (char *c = text; *c; c++) if (*c == '+') *c = '-'; else if (*c == '/') *c = '_';
    return text;
}

static guint8 *sync_unbase64(const char *text, gsize *n) {
    g_autoptr(GString) all = g_string_new(text);
    for (char *c = all->str; *c; c++) if (*c == '-') *c = '+'; else if (*c == '_') *c = '/';
    while (all->len % 4) g_string_append_c(all, '=');
    return g_base64_decode(all->str, n);
}

static void sync_item_key(const char *id, guint8 key[32]) {
    g_autofree char *what = g_strconcat("ichor sync 1 item ", id, NULL);
    sync_derive(what, strlen(what), key);
}

static char *sync_name(const char *kind, const char *key) {
    guint8 names[32], sum[32];
    unsigned len = 32;
    sync_derive("ichor sync 1 names", 18, names);
    g_autofree char *what = g_strconcat(kind, "\n", key, NULL);
    HMAC(EVP_sha256(), names, sizeof names, (const guint8 *)what, strlen(what), sum, &len);
    explicit_bzero(names, sizeof names);
    return sync_base64(sum, 18);
}

static gboolean sync_cipher(gboolean seal, const char *id, const guint8 *nonce, const guint8 *in, int n, guint8 *out, guint8 tag[16]) {
    guint8 key[32], rest[16];
    int got = 0;
    sync_item_key(id, key);
    EVP_CIPHER_CTX *c = EVP_CIPHER_CTX_new();
    gboolean fine = c && EVP_CipherInit_ex(c, EVP_aes_256_gcm(), NULL, key, nonce, seal) == 1 &&
        EVP_CipherUpdate(c, NULL, &got, (const guint8 *)id, (int)strlen(id)) == 1 && EVP_CipherUpdate(c, out, &got, in, n) == 1 &&
        (seal || EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_GCM_SET_TAG, 16, tag) == 1) && EVP_CipherFinal_ex(c, rest, &got) == 1 &&
        (!seal || EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_GCM_GET_TAG, 16, tag) == 1);
    EVP_CIPHER_CTX_free(c);
    explicit_bzero(key, sizeof key);
    return fine;
}

static char *sync_seal(const char *id, const char *text, gsize n, const guint8 nonce[12]) {
    gsize padded = (n + 4 + 255) / 256 * 256;
    g_autofree guint8 *plain = g_malloc0(padded), *all = g_malloc(padded + 29);
    for (int i = 0; i < 4; i++) plain[i] = n >> (24 - 8 * i) & 255;
    memcpy(plain + 4, text, n);
    all[0] = 1;
    memcpy(all + 1, nonce, 12);
    gboolean fine = sync_cipher(TRUE, id, nonce, plain, (int)padded, all + 13, all + 13 + padded);
    explicit_bzero(plain, padded);
    return fine ? sync_base64(all, padded + 29) : NULL;
}

static uint64_t sync_give(const char *text, gsize size, uint8_t *out, size_t cap) {
    if (!text || size > cap) return 0;
    memcpy(out, text, size);
    return size;
}

// The name of an item, a line break, and the item sealed. 0 when it is too large or there is no key.
uint64_t ic_sync_seal(const uint8_t *kind, size_t kind_n, const uint8_t *key, size_t key_n, const uint8_t *text, size_t n, uint8_t *out, size_t cap) {
    guint8 nonce[12];
    if (!sync_ready || n > SYNC_TEXT || RAND_bytes(nonce, sizeof nonce) != 1) return 0;
    g_autofree char *k = DUP(kind, kind_n), *of = DUP(key, key_n), *id = sync_name(k, of), *data = sync_seal(id, (const char *)text, n, nonce);
    g_autofree char *both = data ? g_strconcat(id, "\n", data, NULL) : NULL;
    return sync_give(both, both ? strlen(both) : 0, out, cap);
}

// What an item says, or 0 when it isn't ours or somebody changed it on the way.
uint64_t ic_sync_open(const uint8_t *name, size_t name_n, const uint8_t *data, size_t n, uint8_t *out, size_t cap) {
    if (!sync_ready) return 0;
    g_autofree char *id = DUP(name, name_n), *text = DUP(data, n);
    gsize size = 0;
    g_autofree guint8 *raw = sync_unbase64(text, &size);
    if (size < 29 + 256 || raw[0] != 1 || (size - 29) % 256) return 0;
    gsize padded = size - 29;
    g_autofree guint8 *plain = g_malloc(padded);
    if (!sync_cipher(FALSE, id, raw + 1, raw + 13, (int)padded, plain, raw + 13 + padded)) return 0;
    gsize len = (gsize)plain[0] << 24 | plain[1] << 16 | plain[2] << 8 | plain[3];
    return len <= padded - 4 && g_utf8_validate((char *)plain + 4, len, NULL) ? sync_give((char *)plain + 4, len, out, cap) : 0;
}

// ---------------------------------------------------------------- the server

typedef struct { uint32_t run; char *method, *url, *body, *auth; GString *reply; long status; } SyncCall;

static void sync_call_free(gpointer data) {
    SyncCall *c = data;
    g_free(c->method);
    g_free(c->url);
    g_free(c->body);
    wipe(c->auth);
    if (c->reply) g_string_free(c->reply, TRUE);
    g_free(c);
}

// Without TLS only on this very computer.
int32_t ic_sync_server(const uint8_t *url, size_t n) {
    g_clear_pointer(&sync_server, g_free);
    g_autofree char *text = DUP(url, n);
    g_autoptr(GUri) uri = g_uri_parse(text, G_URI_FLAGS_NONE, NULL);
    const char *host = uri ? g_uri_get_host(uri) : NULL;
    if (!host || !*host || g_uri_get_userinfo(uri) || g_uri_get_query(uri)) return 0;
    gboolean here = !strcmp(host, "127.0.0.1") || !strcmp(host, "::1") || !strcmp(host, "localhost");
    if (strcmp(g_uri_get_scheme(uri), "https") && !(here && !strcmp(g_uri_get_scheme(uri), "http"))) return 0;
    while (g_str_has_suffix(text, "/")) text[strlen(text) - 1] = 0;
    sync_server = g_steal_pointer(&text);
    return 1;
}

static size_t sync_collect(char *chunk, size_t size, size_t count, void *data) {
    GString *reply = data;
    if (size != 1 || count > SYNC_MOST - reply->len) return 0;
    g_string_append_len(reply, chunk, count);
    return count;
}

// Made before the worker starts, so that only the main thread ever reads the key.
static char *sync_auth(void) {
    guint8 account[32], token[32];
    sync_derive("ichor sync 1 account", 20, account);
    sync_derive("ichor sync 1 token", 18, token);
    g_autofree char *name = sync_base64(account, 18);
    char *word = sync_base64(token, 32), *auth = g_strdup_printf("Authorization: Bearer %s.%s", name, word);
    wipe(word);
    explicit_bzero(token, sizeof token);
    return auth;
}

static void sync_worker(GTask *task, gpointer sender, gpointer data, GCancellable *cancel) {
    (void)sender;
    SyncCall *c = data;
    struct curl_slist *headers = curl_slist_append(curl_slist_append(curl_slist_append(NULL, c->auth), "Content-Type: application/json"), "Expect:");
    if (!strcmp(c->method, "DELETE")) headers = curl_slist_append(headers, "x-delete-everything: yes");
    c->reply = g_string_new(NULL);
    CURL *line = line_take();
    if (line) {
        curl_easy_setopt(line, CURLOPT_URL, c->url);
        curl_easy_setopt(line, CURLOPT_PROTOCOLS_STR, g_str_has_prefix(c->url, "https") ? "https" : "http");
        curl_easy_setopt(line, CURLOPT_CUSTOMREQUEST, c->method);
        curl_easy_setopt(line, CURLOPT_FOLLOWLOCATION, 0L);
        curl_easy_setopt(line, CURLOPT_NOSIGNAL, 1L);
        curl_easy_setopt(line, CURLOPT_CONNECTTIMEOUT, 10L);
        curl_easy_setopt(line, CURLOPT_TIMEOUT, 70L);
        curl_easy_setopt(line, CURLOPT_HTTPHEADER, headers);
        if (c->body) curl_easy_setopt(line, CURLOPT_POSTFIELDS, c->body);
        curl_easy_setopt(line, CURLOPT_WRITEFUNCTION, sync_collect);
        curl_easy_setopt(line, CURLOPT_WRITEDATA, c->reply);
        curl_easy_setopt(line, CURLOPT_NOPROGRESS, 0L);
        curl_easy_setopt(line, CURLOPT_XFERINFOFUNCTION, router_cancel);
        curl_easy_setopt(line, CURLOPT_XFERINFODATA, cancel);
        if (curl_easy_perform(line) == CURLE_OK) curl_easy_getinfo(line, CURLINFO_RESPONSE_CODE, &c->status);
        line_give(line);
    }
    router_forget(headers);
    g_task_return_boolean(task, TRUE);
}

static void sync_answered(GObject *o, GAsyncResult *res, gpointer data) {
    (void)o; (void)data;
    SyncCall *c = g_task_get_task_data(G_TASK(res));
    // Nobody waits for one that was stopped.
    if (g_cancellable_is_cancelled(g_task_get_cancellable(G_TASK(res)))) return;
    g_hash_table_remove(sync_runs, DATA(c->run));
    gboolean fine = g_utf8_validate(c->reply->str, c->reply->len, NULL);
    if (fine && c->reply->len) g_hash_table_replace(sync_replies, DATA(c->run), g_string_free(g_steal_pointer(&c->reply), FALSE));
    push(EV_SYNC, c->run, fine ? c->status : 0, 0, NULL);
}

// One request. The answer comes as EV_SYNC with this number. Only after the person switched sync on.
void ic_sync_ask(uint32_t run, const uint8_t *method, size_t method_n, const uint8_t *path, size_t path_n, const uint8_t *body, size_t n) {
    if (!sync_ready || !sync_server || !run) return;
    if (!sync_runs) sync_runs = g_hash_table_new_full(NULL, NULL, NULL, g_object_unref);
    if (!sync_replies) sync_replies = g_hash_table_new_full(NULL, NULL, NULL, g_free);
    SyncCall *c = g_new0(SyncCall, 1);
    c->run = run;
    c->auth = sync_auth();
    c->method = DUP(method, method_n);
    g_autofree char *at = DUP(path, path_n);
    c->url = g_strconcat(sync_server, at, NULL);
    c->body = n ? DUP(body, n) : NULL;
    GCancellable *cancel = g_cancellable_new();
    g_hash_table_replace(sync_runs, DATA(run), cancel);
    g_autoptr(GTask) task = g_task_new(NULL, cancel, sync_answered, NULL);
    g_task_set_task_data(task, c, sync_call_free);
    g_task_run_in_thread(task, sync_worker);
}

void ic_sync_stop(uint32_t run) {
    GCancellable *cancel = sync_runs ? g_hash_table_lookup(sync_runs, DATA(run)) : NULL;
    if (!cancel) return;
    g_cancellable_cancel(cancel);
    g_hash_table_remove(sync_runs, DATA(run));
}

// What came back. Says how long it is; when that fits it is written down and forgotten here.
uint64_t ic_sync_reply(uint32_t run, uint8_t *out, size_t cap) {
    const char *text = sync_replies ? g_hash_table_lookup(sync_replies, DATA(run)) : NULL;
    size_t n = text ? strlen(text) : 0;
    if (!n || n > cap) return n;
    memcpy(out, text, n);
    g_hash_table_remove(sync_replies, DATA(run));
    return n;
}

// A number nothing else has, on any device. Small enough for every program that reads JSON.
int64_t ic_uid(void) {
    guint64 n = 0;
    while (!n) { if (RAND_bytes((guint8 *)&n, sizeof n) != 1) n = (guint64)g_get_real_time(); n &= (G_GUINT64_CONSTANT(1) << 52) - 1; }
    return (int64_t)n;
}
