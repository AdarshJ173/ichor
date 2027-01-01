// Files that pages hand out. Blood decides what each is called and whether it may come; this carries the messages.
// The engine never writes over a file that is there, and until Blood names a place it writes nothing at all.
#include <sys/xattr.h>

enum { FILE_STARTED, FILE_ANSWERED, FILE_PLACED, FILE_DONE, FILE_FAILED };

static GHashTable *jobs;  // number -> its WebKitDownload

static WebKitDownload *job_of(uint32_t number) { return jobs ? g_hash_table_lookup(jobs, DATA(number)) : NULL; }

// Addresses can hold a whole file ("data:"). Nobody reads those.
static const char *address_or_none(const char *uri) { return uri && strlen(uri) <= 8192 ? uri : ""; }

// Which version of a file this is, if the server tells them apart byte by byte. Only then may a later part be put to an
// earlier one. A weak mark ("W/") only means that the two are about the same.
static const char *version_of(WebKitDownload *d) {
    WebKitURIResponse *r = webkit_download_get_response(d);
    WebKitURIRequest *request = webkit_download_get_request(d);
    SoupMessageHeaders *in = r ? webkit_uri_response_get_http_headers(r) : NULL;
    const char *method = request ? webkit_uri_request_get_http_method(request) : NULL;
    if (!in || webkit_uri_response_get_status_code(r) != 200 || !webkit_uri_response_get_content_length(r)) return NULL;
    if ((method && strcmp(method, "GET")) || soup_message_headers_get_one(in, "Content-Encoding")) return NULL;
    const char *tag = soup_message_headers_get_one(in, "ETag");
    if (!tag || *tag != '"') tag = soup_message_headers_get_one(in, "Last-Modified");
    return tag && *tag && strlen(tag) <= 512 && !strpbrk(tag, "\r\n") && g_utf8_validate(tag, -1, NULL) ? tag : NULL;
}

static gboolean on_answered(WebKitDownload *d, const char *name, gpointer number) {
    WebKitURIResponse *r = webkit_download_get_response(d);
    const char *uri = r ? webkit_uri_response_get_uri(r) : NULL, *type = r ? webkit_uri_response_get_mime_type(r) : NULL;
    SoupMessageHeaders *headers = r ? webkit_uri_response_get_http_headers(r) : NULL;
    // The engine changes endings it finds unusual, so the name the server itself gave comes first.
    g_autofree char *how = NULL;
    g_autoptr(GHashTable) said = NULL;
    if (headers) soup_message_headers_get_content_disposition(headers, &how, &said);
    const char *own = said ? g_hash_table_lookup(said, "filename") : NULL;
    if (own && *own && g_utf8_validate(own, -1, NULL)) name = own;
    // A name has no second line, and nothing after it may be taken from it.
    g_autofree char *line = g_strdelimit(g_strdup(name ? name : ""), "\r\n", ' ');
    const char *version = version_of(d), *parts = headers ? soup_message_headers_get_one(headers, "Accept-Ranges") : NULL;
    gboolean in_parts = parts && !g_ascii_strcasecmp(parts, "bytes");
    g_autofree char *text = g_strjoin("\n", address_or_none(uri), type ? type : "", line, version ? version : "", in_parts ? "parts" : "", NULL);
    // The size of something packed for the journey says nothing about what comes out.
    gboolean packed = headers && soup_message_headers_get_one(headers, "Content-Encoding");
    push(EV_FILE, ID(number), FILE_ANSWERED, r && !packed ? (int64_t)MIN(webkit_uri_response_get_content_length(r), G_MAXINT64) : 0, text);
    return TRUE;
}

static void on_placed(WebKitDownload *d, const char *path, gpointer number) {
    (void)d;
    push(EV_FILE, ID(number), FILE_PLACED, 0, path);
}

static void on_file_failed(WebKitDownload *d, GError *error, gpointer number) {
    g_object_set_data(G_OBJECT(d), "ic-failed", d);
    push(EV_FILE, ID(number), FILE_FAILED, error ? error->code : 0, error ? error->message : NULL);
}

// The engine notes on every file where it came from. For a private tab that would be a trace.
static void forget_origin(const char *path) {
    removexattr(path, "user.xdg.origin.url");
    g_autoptr(GFile) file = g_file_new_for_path(path);
    g_file_set_attribute(file, "metadata::download-uri", G_FILE_ATTRIBUTE_TYPE_INVALID, NULL, G_FILE_QUERY_INFO_NONE, NULL, NULL);
}

static gboolean forget_origin_later(gpointer path) {
    forget_origin(path);
    return G_SOURCE_REMOVE;
}

// Comes last, after a failure too.
static void on_fetched(WebKitDownload *d, gpointer number) {
    const char *path = webkit_download_get_destination(d);
    if (path && g_object_get_data(G_OBJECT(d), "ic-private")) {
        forget_origin(path);
        // The engine's other process writes the note in its own time.
        g_timeout_add_full(G_PRIORITY_LOW, 1500, forget_origin_later, g_strdup(path), g_free);
    }
    if (!g_object_get_data(G_OBJECT(d), "ic-failed"))
        push(EV_FILE, ID(number), FILE_DONE, (int64_t)MIN(webkit_download_get_received_data_length(d), G_MAXINT64), path);
    g_hash_table_remove(jobs, number);
}

// `session` stays alive with it, so a private tab can close while its file still comes in.
static uint32_t new_job(WebKitNetworkSession *session, WebKitDownload *d) {
    static guint last;
    guint number = ++last;
    if (!jobs) jobs = g_hash_table_new_full(NULL, NULL, NULL, g_object_unref);
    g_object_set_data(G_OBJECT(d), "ic-number", DATA(number));
    g_object_set_data_full(G_OBJECT(d), "ic-session", g_object_ref(session), g_object_unref);
    if (webkit_network_session_is_ephemeral(session)) g_object_set_data(G_OBJECT(d), "ic-private", d);
    g_hash_table_insert(jobs, DATA(number), g_object_ref(d));
    g_signal_connect(d, "decide-destination", G_CALLBACK(on_answered), DATA(number));
    g_signal_connect(d, "created-destination", G_CALLBACK(on_placed), DATA(number));
    g_signal_connect(d, "failed", G_CALLBACK(on_file_failed), DATA(number));
    g_signal_connect(d, "finished", G_CALLBACK(on_fetched), DATA(number));
    return number;
}

static void on_download(WebKitNetworkSession *session, WebKitDownload *d, gpointer data) {
    (void)data;
    if (g_object_get_data(G_OBJECT(d), "ic-number")) return;  // Blood asked for this one and knows it.
    WebKitWebView *v = webkit_download_get_web_view(d);
    guint view = v ? ID(g_object_get_data(G_OBJECT(v), "ic-id")) : 0;
    WebKitURIRequest *request = webkit_download_get_request(d);
    files_started++;
    // A frame inside the page that nobody touched has no business handing out files.
    if (v && g_object_steal_data(G_OBJECT(v), "ic-unasked")) files_started = MAX(files_started, 2);
    push(EV_FILE, new_job(session, d), FILE_STARTED, (int64_t)files_started << 32 | view,
         address_or_none(request ? webkit_uri_request_get_uri(request) : NULL));
}

// Fetches an address as a file, with the sign-ins of a view if there is one, else those of a jar. Returns its number.
uint32_t ic_fetch(uint32_t view, int32_t jar, const uint8_t *url, size_t n) {
    g_autofree char *uri = DUP(url, n);
    WebKitWebView *v = VIEW(view);
    g_autoptr(WebKitNetworkSession) session = v ? g_object_ref(webkit_web_view_get_network_session(v)) : open_jar(jar);
    g_autoptr(WebKitDownload) d = v ? webkit_web_view_download_uri(v, uri) : webkit_network_session_download_uri(session, uri);
    return d ? new_job(session, d) : 0;
}

// Says where a file goes, and with that lets it come. Refuses a path that leads through anything odd.
int32_t ic_fetch_to(uint32_t number, const uint8_t *path, size_t n) {
    WebKitDownload *d = job_of(number);
    g_autofree char *to = DUP(path, n), *real = g_canonicalize_filename(to, "/"), *folder = g_path_get_dirname(to);
    if (!d || strlen(to) != n || strcmp(to, real) || g_mkdir_with_parents(folder, 0700)) return 0;
    webkit_download_set_destination(d, to);
    return 1;
}

void ic_fetch_stop(uint32_t number) {
    WebKitDownload *d = job_of(number);
    if (d) webkit_download_cancel(d);
}

// How many bytes have come, and how many microseconds that took.
int32_t ic_fetch_state(uint32_t number, int64_t *out, size_t n) {
    WebKitDownload *d = job_of(number);
    if (!d || n < 2) return 0;
    out[0] = (int64_t)MIN(webkit_download_get_received_data_length(d), G_MAXINT64);
    out[1] = (int64_t)(webkit_download_get_elapsed_time(d) * G_USEC_PER_SEC);
    return 1;
}

// What the engine has of a file so far stays here under Ichor's name for it. Returns how many bytes that is, or -1. The
// engine may still be writing: it goes on in the same file, and what it finds under its own name later is nothing.
int64_t ic_fetch_keep(const uint8_t *path, size_t n) {
    g_autofree char *to = DUP(path, n), *part = g_strconcat(to, ".wkdownload", NULL), *ours = g_strconcat(to, ".ichorpart", NULL);
    struct stat st;
    if (lstat(part, &st) || !S_ISREG(st.st_mode) || st.st_uid != geteuid() || rename(part, ours)) return -1;
    struct stat name;
    if (!lstat(to, &name) && S_ISREG(name.st_mode) && !name.st_size) g_unlink(to);
    return (int64_t)st.st_size;
}

// Removes what an unfinished download leaves behind. A file is only touched when it is exactly `size` bytes long:
// as long as what came, so nobody has put anything of their own in it.
void ic_fetch_wipe(const uint8_t *path, size_t n, uint64_t size) {
    g_autofree char *to = DUP(path, n), *part = g_strconcat(to, ".wkdownload", NULL), *ours = g_strconcat(to, ".ichorpart", NULL);
    struct stat st;
    if (!lstat(part, &st) && S_ISREG(st.st_mode)) g_unlink(part);
    if (!lstat(ours, &st) && S_ISREG(st.st_mode)) g_unlink(ours);
    if (!lstat(to, &st) && S_ISREG(st.st_mode) && (uint64_t)st.st_size == size) g_unlink(to);
}

// ---------------------------------------------------------------- files on this computer

int64_t ic_now(void) { return g_get_real_time() / G_USEC_PER_SEC; }

// Milliseconds on a clock nobody sets.
uint64_t ic_ticks(void) { return (uint64_t)g_get_monotonic_time() / 1000; }

int32_t ic_file_there(const uint8_t *path, size_t n) {
    g_autofree char *p = DUP(path, n);
    struct stat st;
    return !lstat(p, &st);
}

// The folder the desktop keeps for downloads.
uint64_t ic_downloads_folder(uint8_t *out, size_t cap) {
    const char *known = g_get_user_special_dir(G_USER_DIRECTORY_DOWNLOAD);
    g_autofree char *path = known && strcmp(known, g_get_home_dir()) ? g_strdup(known) : g_build_filename(g_get_home_dir(), "Downloads", NULL);
    size_t len = strlen(path);
    if (len > cap) return 0;
    memcpy(out, path, len);
    return len;
}

static void file_opened(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o; (void)data;
    small_pages(TRUE);
    if (!g_app_info_launch_default_for_uri_finish(r, NULL)) toast("No app here opens this kind of file");
}

static void folder_opened(GObject *o, GAsyncResult *r, gpointer data) {
    (void)data;
    if (!gtk_file_launcher_open_containing_folder_finish(GTK_FILE_LAUNCHER(o), r, NULL)) toast("Couldn’t open the folder");
}

// 0 opens the file or folder, 1 shows it in its folder, 2 puts it in the trash. Returns 0 when that can't work.
int32_t ic_file_do(const uint8_t *path, size_t n, int32_t what) {
    g_autofree char *p = DUP(path, n);
    g_autoptr(GFile) file = g_file_new_for_path(p);
    if (!g_path_is_absolute(p) || !g_file_query_exists(file, NULL)) return 0;
    if (what == 2) return g_file_trash(file, NULL, NULL);
    if (what == 1) {
        g_autoptr(GtkFileLauncher) launcher = gtk_file_launcher_new(file);
        gtk_file_launcher_open_containing_folder(launcher, GTK_WINDOW(UI("window")), NULL, folder_opened, NULL);
        return 1;
    }
    g_autoptr(GAppLaunchContext) app = other_app();
    g_autofree char *uri = g_file_get_uri(file);
    g_app_info_launch_default_for_uri_async(uri, app, NULL, file_opened, NULL);
    return 1;
}
