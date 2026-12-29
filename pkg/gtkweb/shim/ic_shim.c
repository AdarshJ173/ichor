// Ichor's only C: it turns GTK and WebKitGTK callbacks into a queue that Blood pulls from.
// Compiled against the real headers, so a changed signature is a build error and not a crash.
#include <gtk/gtk.h>
#include <stdint.h>
#include <string.h>
#include <webkit/webkit.h>

typedef struct {
    uint32_t kind;
    uint32_t id;
    int64_t a;
    int64_t b;
    uint32_t text_off;
    uint32_t text_len;
} IcEvent;

enum { EV_CLOSE = 1, EV_LOAD = 2, EV_TITLE = 3, EV_PROGRESS = 4, EV_SNAPSHOT = 5, EV_FAILED = 6 };

static GArray *g_events;
static GByteArray *g_text;

static void push(uint32_t kind, uint32_t id, int64_t a, int64_t b, const char *text) {
    size_t len = text ? strlen(text) : 0;
    IcEvent ev = { kind, id, a, b, g_text->len, (uint32_t)len };
    if (len) g_byte_array_append(g_text, (const guint8 *)text, (guint)len);
    g_array_append_val(g_events, ev);
}

int32_t ic_init(void) {
    if (!gtk_init_check()) return 0;
    g_events = g_array_new(FALSE, FALSE, sizeof(IcEvent));
    g_text = g_byte_array_new();
    return 1;
}

static gboolean on_close(GtkWindow *w, gpointer id) {
    (void)w;
    push(EV_CLOSE, GPOINTER_TO_UINT(id), 0, 0, NULL);
    return TRUE;
}

uint64_t ic_window_new(uint32_t id, int32_t width, int32_t height) {
    GtkWidget *w = gtk_window_new();
    gtk_window_set_default_size(GTK_WINDOW(w), width, height);
    g_signal_connect(w, "close-request", G_CALLBACK(on_close), GUINT_TO_POINTER(id));
    return (uint64_t)(uintptr_t)w;
}

static void on_load(WebKitWebView *v, WebKitLoadEvent e, gpointer id) {
    push(EV_LOAD, GPOINTER_TO_UINT(id), (int64_t)e, 0, webkit_web_view_get_uri(v));
}

static gboolean on_failed(WebKitWebView *v, WebKitLoadEvent e, const char *uri, GError *err, gpointer id) {
    (void)v; (void)uri;
    push(EV_FAILED, GPOINTER_TO_UINT(id), (int64_t)e, err ? err->code : 0, err ? err->message : NULL);
    return FALSE;
}

static void on_title(WebKitWebView *v, GParamSpec *p, gpointer id) {
    (void)p;
    push(EV_TITLE, GPOINTER_TO_UINT(id), 0, 0, webkit_web_view_get_title(v));
}

uint64_t ic_view_new(uint32_t id) {
    GtkWidget *v = webkit_web_view_new();
    g_signal_connect(v, "load-changed", G_CALLBACK(on_load), GUINT_TO_POINTER(id));
    g_signal_connect(v, "load-failed", G_CALLBACK(on_failed), GUINT_TO_POINTER(id));
    g_signal_connect(v, "notify::title", G_CALLBACK(on_title), GUINT_TO_POINTER(id));
    return (uint64_t)(uintptr_t)v;
}

void ic_window_set_child(uint64_t win, uint64_t child) {
    gtk_window_set_child(GTK_WINDOW((void *)(uintptr_t)win), GTK_WIDGET((void *)(uintptr_t)child));
}

void ic_window_present(uint64_t win) { gtk_window_present(GTK_WINDOW((void *)(uintptr_t)win)); }

void ic_view_load(uint64_t view, const uint8_t *url, size_t len) {
    g_autofree char *s = g_strndup((const char *)url, len);
    webkit_web_view_load_uri(WEBKIT_WEB_VIEW((void *)(uintptr_t)view), s);
}

typedef struct { uint32_t id; char *path; } Snap;

static void on_snapshot(GObject *o, GAsyncResult *r, gpointer data) {
    Snap *s = data;
    g_autoptr(GError) err = NULL;
    g_autoptr(GdkTexture) t = webkit_web_view_get_snapshot_finish(WEBKIT_WEB_VIEW(o), r, &err);
    gboolean ok = t && gdk_texture_save_to_png(t, s->path);
    push(EV_SNAPSHOT, s->id, ok, 0, err ? err->message : NULL);
    g_free(s->path);
    g_free(s);
}

void ic_view_snapshot(uint64_t view, uint32_t id, const uint8_t *path, size_t len) {
    Snap *s = g_new0(Snap, 1);
    s->id = id;
    s->path = g_strndup((const char *)path, len);
    webkit_web_view_get_snapshot(WEBKIT_WEB_VIEW((void *)(uintptr_t)view), WEBKIT_SNAPSHOT_REGION_VISIBLE,
                                 WEBKIT_SNAPSHOT_OPTIONS_NONE, NULL, on_snapshot, s);
}

// Runs the GTK loop until something is queued (or once, when may_block is 0), then hands events over.
uint64_t ic_poll(int32_t may_block, IcEvent *out, size_t cap, uint8_t *text, size_t text_cap, uint64_t *text_len) {
    *text_len = 0;
    if (g_events->len == 0) {
        do g_main_context_iteration(NULL, may_block); while (may_block && g_events->len == 0);
    }
    size_t n = 0, used = 0;
    while (n < g_events->len && n < cap) {
        IcEvent ev = g_array_index(g_events, IcEvent, n);
        if (used + ev.text_len > text_cap) {
            if (n) break;
            ev.text_len = (uint32_t)text_cap;
        }
        memcpy(text + used, g_text->data + ev.text_off, ev.text_len);
        ev.text_off = (uint32_t)used;
        used += ev.text_len;
        out[n++] = ev;
    }
    if (n) g_array_remove_range(g_events, 0, (guint)n);
    if (g_events->len == 0) g_byte_array_set_size(g_text, 0);
    *text_len = used;
    return n;
}
