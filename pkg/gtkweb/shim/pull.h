// Ichor's own loader: it fetches parts of one file over several connections at once, each straight to its place in the
// file. Which part goes where is decided in Blood, see core/parallel. The bytes move in a thread of their own, so a
// fast line never holds up the window and a busy window never holds up the line.
#include <curl/curl.h>
#include <stdatomic.h>

enum { PULL_READY, PULL_COPIED, PULL_DONE, PULL_BROKE, PULL_REFUSED, PULL_DISK, PULL_SETTLED };

// One file on its way.
typedef struct {
    guint number;
    int fd;
    uint64_t size;
    char *url, *path, *tag, *proxy;
    struct curl_slist *headers;
    GPtrArray *places;        // the addresses of the server, for the lanes to share
    WebKitDownload *engine;   // the engine's own attempt at it, until ours works
    gboolean secret;
} Pull;

// One part of it, on one connection. The loader's thread moves `at`, Blood may lower `to`.
typedef struct {
    Pull *pull;
    uint32_t id, lane;
    uint64_t from;
    _Atomic uint64_t at, to;
    atomic_bool unwanted;
    CURL *easy;
    gboolean checked;
    int disk;
} Part;

static GHashTable *pulls;                    // number -> Pull, for the window's thread
static GMutex pull_lock;                     // guards these two
static GPtrArray *pull_parts;                // every part that is asked for or running
static GQueue pull_asked = G_QUEUE_INIT;     // those the loader has not begun yet
static CURLM *loader;

static void pull_free(gpointer data) {
    Pull *p = data;
    if (p->fd >= 0) close(p->fd);
    curl_slist_free_all(p->headers);
    g_clear_pointer(&p->places, g_ptr_array_unref);
    g_free(p->url); g_free(p->path); g_free(p->tag); g_free(p->proxy);
}
static void pull_unref(gpointer p) { g_atomic_rc_box_release_full(p, pull_free); }

// ---------------------------------------------------------------- the loader's thread

typedef struct { guint number; int64_t what, more; } Word;

static gboolean say_word(gpointer data) {
    Word *w = data;
    push(EV_PULL, w->number, w->what, w->more, NULL);
    return G_SOURCE_REMOVE;
}

// Any thread may say something; the window's thread hears it.
static void say(guint number, int what, uint32_t part, long code) {
    Word *w = g_new(Word, 1);
    *w = (Word){ number, what, (int64_t)code << 32 | part };
    g_idle_add_full(G_PRIORITY_DEFAULT, say_word, w, g_free);
}

// Only the very bytes that were asked for, out of the very same file, may be written.
static gboolean fits(Part *p) {
    long status = 0;
    struct curl_header *h;
    unsigned long long from, to, size;
    curl_easy_getinfo(p->easy, CURLINFO_RESPONSE_CODE, &status);
    if (status != 206 || curl_easy_header(p->easy, "Content-Range", 0, CURLH_HEADER, -1, &h) != CURLHE_OK) return FALSE;
    if (sscanf(h->value, "bytes %llu-%llu/%llu", &from, &to, &size) != 3 || from != p->from || size != p->pull->size) return FALSE;
    if (curl_easy_header(p->easy, "Content-Encoding", 0, CURLH_HEADER, -1, &h) == CURLHE_OK && g_ascii_strcasecmp(h->value, "identity")) return FALSE;
    const char *tag = p->pull->tag;
    if (!tag) return TRUE;
    gboolean named = *tag == '"' || g_str_has_prefix(tag, "W/");
    return curl_easy_header(p->easy, named ? "ETag" : "Last-Modified", 0, CURLH_HEADER, -1, &h) != CURLHE_OK || !strcmp(h->value, tag);
}

static size_t on_bytes(char *data, size_t size, size_t n, void *user) {
    Part *p = user;
    size_t len = size * n, done = 0;
    if (!p->checked && !fits(p)) return CURL_WRITEFUNC_ERROR;
    p->checked = TRUE;
    uint64_t at = atomic_load(&p->at), to = atomic_load(&p->to);
    size_t want = at < to ? (size_t)MIN((uint64_t)len, to - at) : 0;
    while (done < want) {
        ssize_t k = pwrite(p->pull->fd, data + done, want - done, (off_t)(at + done));
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) { p->disk = k < 0 ? errno : EIO; return CURL_WRITEFUNC_ERROR; }
        done += (size_t)k;
    }
    atomic_store(&p->at, at + done);
    // More than wanted means the part was cut while it ran. Another connection has the rest.
    return want == len ? len : CURL_WRITEFUNC_ERROR;
}

static void begin_part(Part *p) {
    Pull *pull = p->pull;
    CURL *e = p->easy = curl_easy_init();
    g_autofree char *range = g_strdup_printf("%" G_GUINT64_FORMAT "-%" G_GUINT64_FORMAT, p->from, atomic_load(&p->to) - 1);
    curl_easy_setopt(e, CURLOPT_URL, pull->url);
    curl_easy_setopt(e, CURLOPT_RANGE, range);
    curl_easy_setopt(e, CURLOPT_HTTPHEADER, pull->headers);
    curl_easy_setopt(e, CURLOPT_WRITEFUNCTION, on_bytes);
    curl_easy_setopt(e, CURLOPT_WRITEDATA, p);
    curl_easy_setopt(e, CURLOPT_PRIVATE, p);
    // One request per connection: sharing one would share its speed as well.
    curl_easy_setopt(e, CURLOPT_HTTP_VERSION, (long)CURL_HTTP_VERSION_1_1);
    curl_easy_setopt(e, CURLOPT_PROTOCOLS_STR, "http,https");
    curl_easy_setopt(e, CURLOPT_BUFFERSIZE, 262144L);
    curl_easy_setopt(e, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(e, CURLOPT_TCP_KEEPALIVE, 1L);
    curl_easy_setopt(e, CURLOPT_CONNECTTIMEOUT_MS, 8000L);
    curl_easy_setopt(e, CURLOPT_LOW_SPEED_LIMIT, 1L);
    curl_easy_setopt(e, CURLOPT_LOW_SPEED_TIME, 20L);
    curl_easy_setopt(e, CURLOPT_PROXY, pull->proxy ? pull->proxy : "");
    if (!pull->proxy && pull->places->len) curl_easy_setopt(e, CURLOPT_CONNECT_TO, g_ptr_array_index(pull->places, p->lane % pull->places->len));
    curl_multi_add_handle(loader, e);
}

static void end_part(Part *p) {
    if (p->easy) {
        curl_multi_remove_handle(loader, p->easy);
        curl_easy_cleanup(p->easy);
    }
    pull_unref(p->pull);
    g_free(p);
}

static void part_over(Part *p, CURLcode result) {
    long status = 0;
    curl_easy_getinfo(p->easy, CURLINFO_RESPONSE_CODE, &status);
    int what = atomic_load(&p->at) >= atomic_load(&p->to) ? PULL_DONE : p->disk ? PULL_DISK :
               status && !p->checked ? PULL_REFUSED : PULL_BROKE;
    long code = p->disk ? p->disk : status && !p->checked ? status : 1000 + (long)result;
    guint number = p->pull->number;
    uint32_t id = p->id;
    gboolean unwanted = atomic_load(&p->unwanted);
    g_mutex_lock(&pull_lock);
    g_ptr_array_remove_fast(pull_parts, p);
    g_mutex_unlock(&pull_lock);
    end_part(p);
    if (!unwanted) say(number, what, id, code);
}

static gpointer load(gpointer unused) {
    (void)unused;
    for (int running = 0;;) {
        g_mutex_lock(&pull_lock);
        g_autoptr(GPtrArray) out = g_ptr_array_new();
        for (guint i = 0; i < pull_parts->len;) {
            Part *p = g_ptr_array_index(pull_parts, i);
            if (!atomic_load(&p->unwanted)) { i++; continue; }
            g_queue_remove(&pull_asked, p);
            g_ptr_array_add(out, g_ptr_array_remove_index_fast(pull_parts, i));
        }
        for (Part *p; (p = g_queue_pop_head(&pull_asked));) begin_part(p);
        g_mutex_unlock(&pull_lock);
        for (guint i = 0; i < out->len; i++) end_part(g_ptr_array_index(out, i));

        curl_multi_perform(loader, &running);
        CURLMsg *m;
        for (int left; (m = curl_multi_info_read(loader, &left));) {
            Part *p = NULL;
            CURLcode result = m->data.result;
            curl_easy_getinfo(m->easy_handle, CURLINFO_PRIVATE, &p);
            if (m->msg == CURLMSG_DONE && p) part_over(p, result);
        }
        // With nothing to do it sleeps until somebody wakes it.
        curl_multi_poll(loader, NULL, 0, running ? 1000 : 3600 * 1000, NULL);
    }
    return NULL;
}

static void start_loader(void) {
    if (loader) return;
    curl_global_init(CURL_GLOBAL_DEFAULT);
    loader = curl_multi_init();
    curl_multi_setopt(loader, CURLMOPT_PIPELINING, (long)CURLPIPE_NOTHING);
    curl_multi_setopt(loader, CURLMOPT_MAXCONNECTS, 128L);
    pull_parts = g_ptr_array_new();
    pulls = g_hash_table_new_full(NULL, NULL, NULL, pull_unref);
    g_thread_unref(g_thread_new("ichor-loader", load, NULL));
}

// ---------------------------------------------------------------- the window's thread

static Pull *pull_of(uint32_t number) { return pulls ? g_hash_table_lookup(pulls, DATA(number)) : NULL; }

static void add_header(Pull *p, const char *name, const char *value) {
    if (!value || !*value || strpbrk(value, "\r\n")) return;
    g_autofree char *line = g_strdup_printf("%s: %s", name, value);
    p->headers = curl_slist_append(p->headers, line);
}

static void got_cookies(GObject *manager, GAsyncResult *r, gpointer data) {
    Pull *p = data;
    GList *cookies = webkit_cookie_manager_get_cookies_finish(WEBKIT_COOKIE_MANAGER(manager), r, NULL);
    GSList *all = NULL;
    for (GList *l = cookies; l; l = l->next) all = g_slist_append(all, l->data);
    g_autofree char *line = all ? soup_cookies_to_cookie_header(all) : NULL;
    add_header(p, "Cookie", line);
    g_slist_free(all);
    g_list_free_full(cookies, (GDestroyNotify)soup_cookie_free);
    if (pull_of(p->number) == p) say(p->number, PULL_READY, 0, 0);
    pull_unref(p);
}

static void free_place(gpointer list) { curl_slist_free_all(list); }

// A server with several addresses is asked at all of them: what holds one up may not hold up the next.
static void got_places(GObject *resolver, GAsyncResult *r, gpointer data) {
    Pull *p = data;
    GList *found = g_resolver_lookup_by_name_finish(G_RESOLVER(resolver), r, NULL);
    if (!p->engine) { g_resolver_free_addresses(found); pull_unref(p); return; }  // Stopped meanwhile.
    g_autoptr(GUri) uri = g_uri_parse(p->url, G_URI_FLAGS_NONE, NULL);
    int port = g_uri_get_port(uri) > 0 ? g_uri_get_port(uri) : !strcmp(g_uri_get_scheme(uri), "https") ? 443 : 80;
    for (GList *l = found; l && p->places->len < 8; l = l->next) {
        // Those of the kind this computer prefers. The other kind may lead nowhere.
        if (g_inet_address_get_family(l->data) != g_inet_address_get_family(found->data)) continue;
        g_autofree char *to = g_inet_address_to_string(l->data);
        gboolean six = strchr(to, ':') != NULL;
        g_autofree char *line = g_strdup_printf("::%s%s%s:%d", six ? "[" : "", to, six ? "]" : "", port);
        g_ptr_array_add(p->places, curl_slist_append(NULL, line));
    }
    g_resolver_free_addresses(found);
    WebKitNetworkSession *session = g_object_get_data(G_OBJECT(p->engine), "ic-session");
    webkit_cookie_manager_get_cookies(webkit_network_session_get_cookie_manager(session), p->url, NULL, got_cookies, p);
}

static void got_proxy(GObject *resolver, GAsyncResult *r, gpointer data) {
    Pull *p = data;
    g_auto(GStrv) ways = g_proxy_resolver_lookup_finish(G_PROXY_RESOLVER(resolver), r, NULL);
    if (ways && ways[0] && !g_str_has_prefix(ways[0], "direct:")) p->proxy = g_strdup(ways[0]);
    g_autoptr(GUri) uri = g_uri_parse(p->url, G_URI_FLAGS_NONE, NULL);
    g_resolver_lookup_by_name_async(g_resolver_get_default(), g_uri_get_host(uri), NULL, got_places, p);
}

// What the engine learned about a file, for connections of our own. The engine goes on undisturbed. NULL when that can't work.
static Pull *pull_like(WebKitDownload *d) {
    static guint last;
    WebKitURIResponse *r = d ? webkit_download_get_response(d) : NULL;
    WebKitURIRequest *request = d ? webkit_download_get_request(d) : NULL;
    if (!r || !request || webkit_uri_response_get_status_code(r) != 200) return NULL;
    const char *url = webkit_uri_response_get_uri(r), *method = webkit_uri_request_get_http_method(request);
    if ((method && strcmp(method, "GET")) || !(g_str_has_prefix(url, "https://") || g_str_has_prefix(url, "http://"))) return NULL;
    g_autoptr(GUri) uri = g_uri_parse(url, G_URI_FLAGS_NONE, NULL);
    SoupMessageHeaders *in = webkit_uri_response_get_http_headers(r), *out = webkit_uri_request_get_http_headers(request);
    if (!uri || !g_uri_get_host(uri) || !in || soup_message_headers_get_one(in, "Content-Encoding")) return NULL;
    if (!g_strcmp0(soup_message_headers_get_one(in, "Accept-Ranges"), "none")) return NULL;
    start_loader();
    Pull *p = g_atomic_rc_box_new0(Pull);
    p->number = ++last;
    p->fd = -1;
    p->size = webkit_uri_response_get_content_length(r);
    p->url = g_strdup(url);
    p->places = g_ptr_array_new_with_free_func(free_place);
    p->engine = g_object_ref(d);
    p->secret = g_object_get_data(G_OBJECT(d), "ic-private") != NULL;
    const char *etag = soup_message_headers_get_one(in, "ETag"), *date = soup_message_headers_get_one(in, "Last-Modified");
    p->tag = g_strdup(etag ? etag : date);
    // Should the file change meanwhile, the server sends all of the new one, and `fits` turns that away.
    add_header(p, "If-Range", etag && !g_str_has_prefix(etag, "W/") ? etag : date);
    add_header(p, "Referer", out ? soup_message_headers_get_one(out, "Referer") : NULL);
    WebKitWebView *v = webkit_download_get_web_view(d);
    g_autoptr(WebKitSettings) plain = v ? NULL : webkit_settings_new();
    add_header(p, "User-Agent", webkit_settings_get_user_agent(v ? webkit_web_view_get_settings(v) : plain));
    add_header(p, "Accept", "*/*");
    add_header(p, "Accept-Encoding", "identity");
    return p;
}

// Says PULL_READY once it knows the way and the sign-ins. Returns its number.
static uint32_t pull_begin(Pull *p, int fd, char *part) {
    p->fd = fd;
    p->path = part;
    g_hash_table_insert(pulls, DATA(p->number), p);
    g_proxy_resolver_lookup_async(g_proxy_resolver_get_default(), p->url, NULL, got_proxy, g_atomic_rc_box_acquire(p));
    return p->number;
}

// Gets ready to take over a download of the engine that goes to `path`. 0 when that can't work.
uint32_t ic_pull_open(uint32_t job, const uint8_t *path, size_t n) {
    g_autofree char *to = DUP(path, n), *part = g_strconcat(to, ".ichorpart", NULL);
    Pull *p = pull_like(job_of(job));
    if (!p) return 0;
    int fd = open(part, O_CREAT | O_EXCL | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) { g_clear_object(&p->engine); pull_unref(p); return 0; }
    return pull_begin(p, fd, g_steal_pointer(&part));
}

// Gets ready to go on with what is there of `path` from an earlier time. The engine has asked for the file again, and the
// caller has seen that it is the same one. 0 when that can't work.
uint32_t ic_pull_again(uint32_t job, const uint8_t *path, size_t n) {
    g_autofree char *to = DUP(path, n), *part = g_strconcat(to, ".ichorpart", NULL);
    int fd = open(part, O_RDWR | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    struct stat st;
    Pull *p = fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_uid == geteuid() ? pull_like(job_of(job)) : NULL;
    if (p && (uint64_t)st.st_size <= p->size) return pull_begin(p, fd, g_steal_pointer(&part));
    if (p) { g_clear_object(&p->engine); pull_unref(p); }
    if (fd >= 0) close(fd);
    return 0;
}

typedef struct { Pull *pull; int from; uint64_t much; } Copy;

static void copy_start(GTask *task, gpointer source, gpointer data, GCancellable *c) {
    (void)task; (void)source; (void)c;
    Copy *copy = data;
    off_t in = 0, out = 0;
    // Claims the room for all of it first, so a full disk shows now and not at the end.
    int bad = fallocate(copy->pull->fd, 0, 0, (off_t)copy->pull->size) && errno != EOPNOTSUPP ? errno : 0;
    while (!bad && (uint64_t)in < copy->much) {
        ssize_t k = copy_file_range(copy->from, &in, copy->pull->fd, &out, copy->much - (uint64_t)in, 0);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) { bad = k < 0 ? errno : EIO; break; }
    }
    say(copy->pull->number, bad ? PULL_DISK : PULL_COPIED, 0, bad);
}

static void free_copy(gpointer data) {
    Copy *copy = data;
    if (copy->from >= 0) close(copy->from);
    pull_unref(copy->pull);
    g_free(copy);
}

// Takes what the engine has fetched so far. Returns how much that is; PULL_COPIED says when it is in the file.
uint64_t ic_pull_adopt(uint32_t number) {
    Pull *p = pull_of(number);
    if (!p) return 0;
    g_autofree char *base = g_strndup(p->path, strlen(p->path) - strlen(".ichorpart")), *theirs = g_strconcat(base, ".wkdownload", NULL);
    int fd = open(theirs, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    struct stat st;
    gboolean good = fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode) && (uint64_t)st.st_size <= p->size;
    Copy *copy = g_new(Copy, 1);
    *copy = (Copy){ g_atomic_rc_box_acquire(p), fd, good ? (uint64_t)st.st_size : 0 };
    g_autoptr(GTask) task = g_task_new(NULL, NULL, NULL, NULL);
    g_task_set_task_data(task, copy, free_copy);
    g_task_run_in_thread(task, copy_start);
    return copy->much;
}

void ic_pull_part(uint32_t number, uint32_t id, uint32_t lane, uint64_t from, uint64_t to) {
    Pull *p = pull_of(number);
    if (!p || from >= to || to > p->size) return;
    Part *part = g_new0(Part, 1);
    *part = (Part){ .pull = g_atomic_rc_box_acquire(p), .id = id, .lane = lane, .from = from, .at = from, .to = to };
    g_mutex_lock(&pull_lock);
    g_ptr_array_add(pull_parts, part);
    g_queue_push_tail(&pull_asked, part);
    g_mutex_unlock(&pull_lock);
    curl_multi_wakeup(loader);
}

// Part `id` ends at `to`, or right here when `to` is 0. 0 for `id` means all of them.
void ic_pull_cut(uint32_t number, uint32_t id, uint64_t to) {
    if (!pull_of(number)) return;
    g_mutex_lock(&pull_lock);
    for (guint i = 0; i < pull_parts->len; i++) {
        Part *part = g_ptr_array_index(pull_parts, i);
        if (part->pull->number != number || (id && part->id != id)) continue;
        if (!to) atomic_store(&part->unwanted, true);
        else if (to < atomic_load(&part->to)) atomic_store(&part->to, to);
    }
    g_mutex_unlock(&pull_lock);
    curl_multi_wakeup(loader);
}

// Writes the number of each running part and the next byte it waits for. Returns how many there are.
uint64_t ic_pull_look(uint32_t number, int64_t *out, size_t n) {
    uint64_t count = 0;
    if (!pull_of(number)) return 0;
    g_mutex_lock(&pull_lock);
    for (guint i = 0; i < pull_parts->len; i++) {
        Part *part = g_ptr_array_index(pull_parts, i);
        if (part->pull->number != number || 2 * count + 2 > n) continue;
        out[2 * count] = part->id;
        out[2 * count++ + 1] = (int64_t)atomic_load(&part->at);
    }
    g_mutex_unlock(&pull_lock);
    return count;
}

// All of it is here: gives it its name. Returns 0 when something else has that name by now.
int32_t ic_pull_finish(uint32_t number, const uint8_t *path, size_t n) {
    Pull *p = pull_of(number);
    g_autofree char *to = DUP(path, n);
    struct stat st;
    if (!p) return 0;
    // The engine leaves an empty file behind to keep the name. Anything else there is not ours.
    if (!lstat(to, &st) && !(S_ISREG(st.st_mode) && st.st_size == 0)) return 0;
    if (rename(p->path, to)) return 0;
    if (!p->secret) fsetxattr(p->fd, "user.xdg.origin.url", p->url, strlen(p->url), 0);
    g_clear_object(&p->engine);
    g_hash_table_remove(pulls, DATA(number));
    return 1;
}

// ---------------------------------------------------------------- what is here stays here

static GThreadPool *settler;
static atomic_int settling;

static void settle(gpointer data, gpointer unused) {
    (void)unused;
    Pull *p = data;
    fdatasync(p->fd);
    atomic_fetch_sub(&settling, 1);
    say(p->number, PULL_SETTLED, 0, 0);
    pull_unref(p);
}

// Makes sure that everything that came until now outlasts a power cut, and then says PULL_SETTLED. Without that the disk
// may know of a part whose bytes never got there.
void ic_pull_settle(uint32_t number) {
    Pull *p = pull_of(number);
    if (!p) return;
    if (!settler) settler = g_thread_pool_new(settle, NULL, 1, FALSE, NULL);
    atomic_fetch_add(&settling, 1);
    g_thread_pool_push(settler, g_atomic_rc_box_acquire(p), NULL);
}

// Ends it, but keeps what has come.
void ic_pull_rest(uint32_t number) {
    Pull *p = pull_of(number);
    if (!p) return;
    ic_pull_cut(number, 0, 0);
    ic_pull_settle(number);
    g_clear_object(&p->engine);
    g_hash_table_remove(pulls, DATA(number));
}

// Ichor ends. A slow disk gets three seconds; after that the system writes the rest by itself.
void ic_pull_finish_all(void) {
    for (int i = 0; i < 300 && atomic_load(&settling); i++) g_usleep(10000);
}

// Ends it and leaves nothing behind.
void ic_pull_stop(uint32_t number) {
    Pull *p = pull_of(number);
    if (!p) return;
    ic_pull_cut(number, 0, 0);
    g_unlink(p->path);
    g_clear_object(&p->engine);
    g_hash_table_remove(pulls, DATA(number));
}
