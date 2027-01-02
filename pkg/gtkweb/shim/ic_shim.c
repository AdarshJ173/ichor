// GTK bridge. It does two things Blood cannot do yet: receive GTK and WebKit callbacks, and own GObjects.
//
// Safety rules, kept here so the Blood side stays free of `std.Unsafe`:
//  * Blood never sees a pointer. Every object lives in a table and is named by a number Blood picks.
//    A stale, unknown or wrongly typed number is a no-op, so a logic bug cannot become a memory bug.
//  * Callbacks never call back into Blood. They append to a queue that Blood drains from its own loop.
//  * Text crosses as (pointer, length) and is copied on both sides.
// Compiled against the real headers: a changed signature is a build error, not a crash.
#include <glib-unix.h>
#include <adwaita.h>
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>
#include "search/shim.h"
#include "protection.h"
#include "profile.h"

// ---------------------------------------------------------------- events

typedef struct {
    uint32_t kind;
    uint32_t id;
    int64_t a;
    int64_t b;
    uint32_t text_off;
    uint32_t text_len;
} IcEvent;

enum {
    EV_CLOSE = 1,
    EV_LOAD = 2,
    EV_TITLE = 3,
    EV_PROGRESS = 4,
    EV_SNAPSHOT = 5,
    EV_FAILED = 6,
    EV_CLICK = 7,
    EV_TEXT = 8,
    EV_ENTER = 9,
    EV_KEY = 10,
    EV_URI = 11,
    EV_FRAME = 12,
    EV_CRASHED = 13,
    EV_TIMER = 14,
    EV_FD = 15,
    EV_RESULT = 16,
    EV_FILTER = 17,
    EV_PREF = 18,
    EV_PRESS = 19,
    EV_MENU = 20,
    EV_PAGE = 21,
    EV_TOGGLE = 22,
    EV_CLOSED = 23,
    EV_OPEN = 24,
    EV_SHUT = 25,
    EV_OUTSIDE = 26,
    EV_FILE = 27,
    EV_PULL = 28,
    EV_DRAG = 29,
    EV_DROP = 30,
    EV_BLUR = 31,
    EV_PICK = 32,
    EV_LET_GO = 33,
    EV_MIC = 34,
    EV_SPEECH = 35,
    EV_REMIND = 36,
    EV_RECEIPTS = 37,
    EV_CHOSEN = 38,
    EV_AI = 39,
    EV_FOUND = 40,
    EV_TURNED = 41,
    EV_SOUND = 42,
    EV_WANT = 43,
    EV_USES = 44,
    EV_CALLED = 45,
    EV_REFRESHED = 46,
    EV_LOGIN = 47,
    EV_SHORT = 48,
    EV_STARTED = 49,
    EV_REUSE = 50,
    EV_REFUSED = 51,
    EV_WHEEL = 52,
    EV_CERT = 53,
    EV_BROUGHT = 54,
    EV_TYPED = 55,
    EV_CORNER = 56,
    EV_SYNC = 57,
    EV_KEPT = 58,
};

static GArray *g_events;
static GByteArray *g_text;

static void push_n(uint32_t kind, uint32_t id, int64_t a, int64_t b, const char *text, size_t len) {
    IcEvent ev = { kind, id, a, b, g_text->len, (uint32_t)len };
    if (len) g_byte_array_append(g_text, (const guint8 *)text, (guint)len);
    g_array_append_val(g_events, ev);
}

static void push(uint32_t kind, uint32_t id, int64_t a, int64_t b, const char *text) {
    push_n(kind, id, a, b, text, text ? strlen(text) : 0);
}

// Runs the GTK loop until something is queued (or once, when may_block is 0), then hands events over.
// An event is only handed over with its whole text; what does not fit stays for the next call.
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
        if (ev.text_len) memcpy(text + used, g_text->data + ev.text_off, ev.text_len);
        ev.text_off = (uint32_t)used;
        used += ev.text_len;
        out[n++] = ev;
    }
    if (n) g_array_remove_range(g_events, 0, (guint)n);
    if (g_events->len == 0) g_byte_array_set_size(g_text, 0);
    *text_len = used;
    return n;
}

// ---------------------------------------------------------------- objects

static GHashTable *g_objects;  // id -> GObject, one strong reference each
static GHashTable *g_watches;  // id -> GLib source watching a file descriptor

static gpointer get(uint32_t id, GType type) {
    gpointer o = g_hash_table_lookup(g_objects, GUINT_TO_POINTER(id));
    return o && g_type_is_a(G_OBJECT_TYPE(o), type) ? o : NULL;
}

static void put(uint32_t id, gpointer object) {
    g_object_ref_sink(object);
    if (!g_hash_table_replace(g_objects, GUINT_TO_POINTER(id), object)) g_critical("ichor: two things have the number %u", id);
}

#define WIDGET(id) ((GtkWidget *)get((id), GTK_TYPE_WIDGET))
#define VIEW(id) ((WebKitWebView *)get((id), WEBKIT_TYPE_WEB_VIEW))
#define ID(data) GPOINTER_TO_UINT(data)
#define DATA(id) GUINT_TO_POINTER(id)
#define DUP(p, n) g_strndup((const char *)(p), (n))

#include "known.h"
#include "filters.h"
#include "card.h"
#include "start.h"

int32_t ic_init(void) {
    if (g_objects) return 1;
    // Once there are threads, the kernel makes a program wait 10 ms for the room to open a 65th file. Now it is free.
    close(fcntl(STDERR_FILENO, F_DUPFD_CLOEXEC, 1023));
    small_pages(TRUE);
    umask(0077);
    g_unsetenv("WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS");
    g_unsetenv("WEBKIT_INSPECTOR_SERVER");
    g_unsetenv("WEBKIT_INSPECTOR_HTTP_SERVER");
    // Live television and many news sites hand over a list of small pieces (HLS). The engine can play one, but leaves that
    // switched off. "1" would also tell every page so, and pages with a good player of their own would then drop it.
    g_setenv("WEBKIT_GST_ENABLE_HLS_SUPPORT", "asked", FALSE);
    g_set_prgname("io.github.AdarshJ173.Ichor");
    g_set_application_name("Ichor");
    if (!gtk_init_check()) { g_printerr("ichor: no graphical display\n"); return 0; }
    leave_other_card_asleep();
    // Some Wayland sessions leave gtk-xft-dpi unset (-1). WebKitGTK 2.54
    // then gives subsequent views a NaN zoom and a zero-sized CSS viewport.
    // Preserve any real desktop DPI. The GTK fallback is 96 dpi in 1024ths.
    GtkSettings *gtk_settings = gtk_settings_get_default();
    int dpi = -1;
    g_object_get(gtk_settings, "gtk-xft-dpi", &dpi, NULL);
    if (dpi <= 0) g_object_set(gtk_settings, "gtk-xft-dpi", 96 * 1024, NULL);
    if (!make_dirs()) {
        g_printerr("ichor: cannot create profile directories\n");
        return 0;
    }
    if (!prepare_filter()) return 0;
    start_driver_meanwhile();
    published = g_build_filename(cache_dir, "protection-v1", "published", NULL);
    if (g_mkdir_with_parents(published, 0700) || !trusted_path(published, geteuid(), TRUE))
        g_clear_pointer(&published, g_free);
    read_reports(published);
    g_events = g_array_new(FALSE, FALSE, sizeof(IcEvent));
    g_text = g_byte_array_new();
    g_objects = g_hash_table_new_full(NULL, NULL, NULL, g_object_unref);
    g_watches = g_hash_table_new(NULL, NULL);
    hear_knocks();
    return 1;
}

// Takes a widget out of whatever holds it, through that container's own function: one that isn't told keeps
// a pointer to a widget that is gone. Inside anything not listed here, a widget stays until that goes too.
static void leave(GtkWidget *w) {
    GtkWidget *parent = gtk_widget_get_parent(w);
    if (!parent) return;
    if (GTK_IS_POPOVER(w)) gtk_widget_unparent(w);
    else if (GTK_IS_BOX(parent)) gtk_box_remove(GTK_BOX(parent), w);
    else if (GTK_IS_BUTTON(parent)) gtk_button_set_child(GTK_BUTTON(parent), NULL);
    else if (GTK_IS_STACK(parent)) gtk_stack_remove(GTK_STACK(parent), w);
    else if (GTK_IS_GRID(parent)) gtk_grid_remove(GTK_GRID(parent), w);
    else if (ADW_IS_CAROUSEL(parent)) adw_carousel_remove(ADW_CAROUSEL(parent), w);
    else if (GTK_IS_REVEALER(parent)) gtk_revealer_set_child(GTK_REVEALER(parent), NULL);
    else if (ADW_IS_BIN(parent)) adw_bin_set_child(ADW_BIN(parent), NULL);
    else if (GTK_IS_OVERLAY(parent)) {
        if (gtk_overlay_get_child(GTK_OVERLAY(parent)) == w) gtk_overlay_set_child(GTK_OVERLAY(parent), NULL);
        else gtk_overlay_remove_overlay(GTK_OVERLAY(parent), w);
    }
}

int32_t ic_exists(uint32_t id) { return g_hash_table_contains(g_objects, DATA(id)); }

// Forgets an object. A widget still inside a window leaves it first.
// What was built together leaves together: the numbers of everything inside are free again.
static void forget_inside(GtkWidget *w) {
    for (GtkWidget *c = gtk_widget_get_first_child(w); c; c = gtk_widget_get_next_sibling(c)) {
        forget_inside(c);
        const char *name = gtk_buildable_get_buildable_id(GTK_BUILDABLE(c));
        gpointer number = name && *name == 'n' ? DATA(strtoul(name + 1, NULL, 10)) : NULL;
        if (number && g_hash_table_lookup(g_objects, number) == c) g_hash_table_remove(g_objects, number);
    }
}

void ic_drop(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    if (w) forget_inside(w);
    if (w && GTK_IS_WINDOW(w)) gtk_window_destroy(GTK_WINDOW(w));
    else if (w) leave(w);
    g_hash_table_remove(g_objects, DATA(id));
}

// ---------------------------------------------------------------- widgets

static gboolean on_close(GtkWindow *w, gpointer id) {
    (void)w;
    push(EV_CLOSE, ID(id), 0, 0, NULL);
    return TRUE;
}

#define CHORD(key, mods) GSIZE_TO_POINTER(((gsize)(key) << 32) | (gsize)(mods))

static void person_acted(GtkWidget *where);
static GHashTable *chords;  // what the shell claims, and how; everything else belongs to the page
enum { MINE = 1, PAGE_FIRST = 2, SPARE = 3 };
static GtkWidget *just_shut;  // the menu this shortcut has just closed
static gboolean cinema;  // see bars.h
static void leave_cinema(WebKitWebView *v);

static void key_is_done(gpointer data) {
    (void)data;
    just_shut = NULL;
}

static gboolean voice_key(GtkWidget *w, guint key, GdkModifierType mods);
void ic_voice_cancel(void);
static guint32 chord_at;  // when the last shortcut was pressed

// A page that answers hears such a key first. What it doesn't use, WebKit sends on, and then on_spare_key takes it.
static gboolean page_hears(GtkWidget *w) {
    GtkWidget *focus = GTK_IS_WINDOW(w) ? gtk_window_get_focus(GTK_WINDOW(w)) : NULL;
    return WEBKIT_IS_WEB_VIEW(focus) && webkit_web_view_get_is_web_process_responsive(WEBKIT_WEB_VIEW(focus));
}

// GTK's entries keep Ctrl+Z to themselves, even when there is nothing typed that it could take back.
static gboolean untouched(GtkWidget *w) {
    GtkWidget *focus = GTK_IS_WINDOW(w) ? gtk_window_get_focus(GTK_WINDOW(w)) : NULL, *entry = focus ? gtk_widget_get_ancestor(focus, GTK_TYPE_ENTRY) : NULL;
    return entry && !g_object_get_data(G_OBJECT(entry), "ic-typed");
}

static gboolean on_spare_key(GtkEventControllerKey *c, guint key, guint code, GdkModifierType mods, gpointer id) {
    (void)code;
    mods &= GDK_CONTROL_MASK | GDK_SHIFT_MASK | GDK_ALT_MASK | GDK_SUPER_MASK;
    guint lower = gdk_keyval_to_lower(key);
    // The engine leaves taking back and doing again to the browser. A page that has its own has used the key already.
    GtkWidget *focus = gtk_window_get_focus(GTK_WINDOW(gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(c))));
    if (WEBKIT_IS_WEB_VIEW(focus)) {
        const char *edit = (mods == GDK_CONTROL_MASK && lower == GDK_KEY_z) ? WEBKIT_EDITING_COMMAND_UNDO
            : (mods == GDK_CONTROL_MASK && lower == GDK_KEY_y) || (mods == (GDK_CONTROL_MASK | GDK_SHIFT_MASK) && lower == GDK_KEY_z) ? WEBKIT_EDITING_COMMAND_REDO
            : mods == (GDK_CONTROL_MASK | GDK_SHIFT_MASK) && lower == GDK_KEY_v ? WEBKIT_EDITING_COMMAND_PASTE_AS_PLAIN_TEXT : NULL;
        if (edit) {
            webkit_web_view_execute_editing_command(WEBKIT_WEB_VIEW(focus), edit);
            return TRUE;
        }
    }
    if (GPOINTER_TO_INT(g_hash_table_lookup(chords, CHORD(lower, mods))) < PAGE_FIRST) return FALSE;
    chord_at = gtk_event_controller_get_current_event_time(GTK_EVENT_CONTROLLER(c));
    push(EV_KEY, ID(id), lower, mods, NULL);
    return TRUE;
}

static gboolean on_key(GtkEventControllerKey *c, guint key, guint code, GdkModifierType mods, gpointer id) {
    (void)code;
    GtkWidget *w = gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(c));
    person_acted(GTK_IS_WINDOW(w) ? gtk_window_get_focus(GTK_WINDOW(w)) : NULL);
    if (ADW_IS_WINDOW(w) && adw_window_get_visible_dialog(ADW_WINDOW(w))) return FALSE;
    mods &= GDK_CONTROL_MASK | GDK_SHIFT_MASK | GDK_ALT_MASK | GDK_SUPER_MASK;
    guint lower = gdk_keyval_to_lower(key);
    if (voice_key(w, lower, mods)) return TRUE;
    // A video that fills the screen gets Escape first.
    if (lower == GDK_KEY_Escape && cinema) return FALSE;
    int claim = GPOINTER_TO_INT(g_hash_table_lookup(chords, CHORD(lower, mods)));
    if (!claim || (claim == SPARE && !((mods & GDK_CONTROL_MASK) && untouched(w))) || (claim == PAGE_FIRST && page_hears(w))) return FALSE;
    chord_at = gtk_event_controller_get_current_event_time(GTK_EVENT_CONTROLLER(c));
    if (GTK_IS_POPOVER(w)) {
        just_shut = w;
        gtk_popover_popdown(GTK_POPOVER(w));
        g_idle_add_once(key_is_done, NULL);
    }
    push(EV_KEY, ID(id), lower, mods, NULL);
    return TRUE;
}

static void on_key_up(GtkEventControllerKey *c, guint key, guint code, GdkModifierType mods, gpointer id) {
    (void)code; (void)mods;
    if (key != GDK_KEY_Control_L && key != GDK_KEY_Control_R) return;
    // An input method may send a key on a second time, when the next shortcut has already been pressed.
    if ((gint32)(gtk_event_controller_get_current_event_time(GTK_EVENT_CONTROLLER(c)) - chord_at) >= 0) push(EV_LET_GO, ID(id), 0, 0, NULL);
}

// A window that isn't in front hears no keys, so it wouldn't hear Ctrl go up either.
static void on_active(GtkWindow *w, GParamSpec *p, gpointer id) {
    (void)p;
    if (!gtk_window_is_active(w)) ic_voice_cancel();
    if (!gtk_window_is_active(w)) push(EV_LET_GO, ID(id), 0, 0, NULL);
}

// Listens for the shell's shortcuts. A menu hears keys on its own, so it needs this as well as the window.
static void hear(GtkWidget *w, uint32_t id) {
    GtkEventController *keys = gtk_event_controller_key_new();
    gtk_event_controller_set_propagation_phase(keys, GTK_PHASE_CAPTURE);
    g_signal_connect(keys, "key-pressed", G_CALLBACK(on_key), DATA(id));
    g_signal_connect(keys, "key-released", G_CALLBACK(on_key_up), DATA(id));
    gtk_widget_add_controller(w, keys);
}

#include "ring.h"
#include "frame.h"
#include "updates.h"
#include "drag.h"
#include "downloads.h"
#include "choices.h"
#include "pull.h"
#include "router.h"
#include "voice.h"
#include "reminders.h"

void ic_window(uint32_t id, int32_t width, int32_t height) {
    GtkWidget *w = build_frame();
    gtk_window_set_default_size(GTK_WINDOW(w), width, height);
    chords = g_hash_table_new(NULL, NULL);
    hear(w, id);
    GtkEventController *spare = gtk_event_controller_key_new();
    g_signal_connect(spare, "key-pressed", G_CALLBACK(on_spare_key), DATA(id));
    gtk_widget_add_controller(w, spare);
    g_autoptr(GSList) all = gtk_builder_get_objects(frame);
    for (GSList *l = all; l; l = l->next) if (GTK_IS_POPOVER(l->data)) hear(l->data, id);
    g_signal_connect(w, "close-request", G_CALLBACK(on_close), DATA(id));
    g_signal_connect(w, "notify::is-active", G_CALLBACK(on_active), DATA(id));
    put(id, w);
}

// Claims a chord for the shell (1), lets a page use it first (2), or anything that has the keyboard (3), or gives it back (0).
void ic_window_chord(uint32_t key, uint32_t mods, int32_t on) {
    if (on) g_hash_table_insert(chords, CHORD(key, mods), GINT_TO_POINTER(on));
    else g_hash_table_remove(chords, CHORD(key, mods));
}

// How wide (0) and tall (1) the window is when nothing stretches it, and whether it fills the screen (2).
int32_t ic_window_size(uint32_t id, int32_t which) {
    GtkWidget *w = WIDGET(id);
    int size[2] = {0, 0};
    if (!w) return 0;
    gtk_window_get_default_size(GTK_WINDOW(w), &size[0], &size[1]);
    return which == 2 ? gtk_window_is_maximized(GTK_WINDOW(w)) : size[which & 1];
}

void ic_window_shape(uint32_t id, int32_t width, int32_t height, int32_t full) {
    GtkWidget *w = WIDGET(id);
    if (!w) return;
    gtk_window_set_default_size(GTK_WINDOW(w), width, height);
    if (full) gtk_window_maximize(GTK_WINDOW(w));
}

void ic_window_present(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    if (w && GTK_IS_WINDOW(w)) gtk_window_present(GTK_WINDOW(w));
}

// Whether what is typed goes to this window.
int32_t ic_window_active(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    return w && GTK_IS_WINDOW(w) && gtk_window_is_active(GTK_WINDOW(w));
}

static void on_first_frame(GdkFrameClock *clock, gpointer id) {
    push(EV_FRAME, ID(id), g_get_monotonic_time(), 0, NULL);
    g_signal_handlers_disconnect_by_func(clock, on_first_frame, id);
}

// Reports the next frame this window really draws, for honest startup numbers.
void ic_window_watch_frame(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    GdkFrameClock *clock = w ? gtk_widget_get_frame_clock(w) : NULL;
    if (clock) g_signal_connect(clock, "after-paint", G_CALLBACK(on_first_frame), DATA(id));
}

void ic_window_title(uint32_t id, const uint8_t *s, size_t n) {
    GtkWidget *w = WIDGET(id);
    g_autofree char *t = DUP(s, n);
    if (w && GTK_IS_WINDOW(w)) gtk_window_set_title(GTK_WINDOW(w), t);
}

void ic_box(uint32_t id, int32_t vertical, int32_t gap) {
    put(id, gtk_box_new(vertical ? GTK_ORIENTATION_VERTICAL : GTK_ORIENTATION_HORIZONTAL, gap));
}

void ic_stack(uint32_t id) { put(id, gtk_stack_new()); }

void ic_overlay(uint32_t id) { put(id, gtk_overlay_new()); }

void ic_label(uint32_t id) {
    GtkWidget *w = gtk_label_new(NULL);
    gtk_label_set_ellipsize(GTK_LABEL(w), PANGO_ELLIPSIZE_END);
    gtk_label_set_xalign(GTK_LABEL(w), 0);
    put(id, w);
}

static void on_click(GtkButton *b, gpointer id) {
    (void)b;
    push(EV_CLICK, ID(id), 0, 0, NULL);
}

void ic_button(uint32_t id) {
    GtkWidget *w = gtk_button_new();
    gtk_widget_set_focus_on_click(w, FALSE);
    g_signal_connect(w, "clicked", G_CALLBACK(on_click), DATA(id));
    put(id, w);
}

// A tab that already has a page can be shown while the button is still down.
// The row's drag controller has seen the press. Consume it before GtkButton
// sees it as well, or release would open the newly selected tab's address.
static gboolean on_tab_button(GtkEventControllerLegacy *controller, GdkEvent *event, gpointer id) {
    GdkEventType type = gdk_event_get_event_type(event);
    if ((type != GDK_BUTTON_PRESS && type != GDK_BUTTON_RELEASE) || gdk_event_get_pointer_emulated(event) ||
        gdk_button_event_get_button(event) != GDK_BUTTON_PRIMARY) return FALSE;
    if (g_object_steal_data(G_OBJECT(controller), "ic-down")) push(EV_PRESS, ID(id), 0, 0, NULL);
    if (type == GDK_BUTTON_RELEASE) return FALSE;
    WebKitWebView *page = VIEW(ID(g_object_get_data(G_OBJECT(controller), "ic-view")));
    // Don't fetch an unopened tab on a drag. A visible page keeps its normal
    // click, as do keyboard activations, touch gestures and the row's tools.
    if (!page || gtk_widget_get_mapped(GTK_WIDGET(page))) return FALSE;
    g_object_set_data(G_OBJECT(controller), "ic-down", id);
    push(EV_PRESS, ID(id), GDK_BUTTON_PRIMARY, 0, NULL);
    return TRUE;
}

void ic_tab_button(uint32_t id, uint32_t view) {
    ic_button(id);
    GtkEventController *press = gtk_event_controller_legacy_new();
    gtk_event_controller_set_propagation_phase(press, GTK_PHASE_CAPTURE);
    g_object_set_data(G_OBJECT(press), "ic-view", DATA(view));
    g_signal_connect(press, "event", G_CALLBACK(on_tab_button), DATA(id));
    gtk_widget_add_controller(WIDGET(id), press);
}

static void on_text(GtkEditable *e, gpointer id) {
    g_object_set_data(G_OBJECT(e), "ic-typed", DATA(1));
    push(EV_TEXT, ID(id), 0, 0, gtk_editable_get_text(e));
}

static void on_enter(GtkEntry *e, gpointer id) { push(EV_ENTER, ID(id), 0, 0, gtk_editable_get_text(GTK_EDITABLE(e))); }

void ic_entry(uint32_t id) {
    GtkWidget *w = gtk_entry_new();
    g_signal_connect(w, "changed", G_CALLBACK(on_text), DATA(id));
    g_signal_connect(w, "activate", G_CALLBACK(on_enter), DATA(id));
    put(id, w);
}

void ic_text(uint32_t id, const uint8_t *s, size_t n) {
    GtkWidget *w = WIDGET(id);
    g_autofree char *t = DUP(s, n);
    if (!w) return;
    if (GTK_IS_LABEL(w)) gtk_label_set_text(GTK_LABEL(w), t);
    else if (GTK_IS_BUTTON(w)) gtk_button_set_label(GTK_BUTTON(w), t);
    else if (GTK_IS_EDITABLE(w)) {
        g_signal_handlers_block_by_func(w, on_text, DATA(id));
        gtk_editable_set_text(GTK_EDITABLE(w), t);
        g_signal_handlers_unblock_by_func(w, on_text, DATA(id));
        g_object_set_data(G_OBJECT(w), "ic-typed", NULL);
    }
}

// What was typed in an entry so far is no longer what Ctrl+Z is about.
void ic_typing_done(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    if (!w || !GTK_IS_EDITABLE(w)) return;
    gtk_editable_set_enable_undo(GTK_EDITABLE(w), FALSE);
    gtk_editable_set_enable_undo(GTK_EDITABLE(w), TRUE);
    g_object_set_data(G_OBJECT(w), "ic-typed", NULL);
}

void ic_hint(uint32_t id, const uint8_t *s, size_t n) {
    GtkWidget *w = WIDGET(id);
    g_autofree char *t = DUP(s, n);
    if (w && GTK_IS_ENTRY(w)) gtk_entry_set_placeholder_text(GTK_ENTRY(w), t);
    else if (w) gtk_widget_set_tooltip_text(w, t);
}

// Puts a child into any container Ichor uses.
void ic_add(uint32_t parent, uint32_t child) {
    GtkWidget *p = WIDGET(parent), *c = WIDGET(child);
    if (!p || !c || gtk_widget_get_parent(c)) return;
    if (GTK_IS_WINDOW(p)) gtk_window_set_child(GTK_WINDOW(p), c);
    else if (GTK_IS_BOX(p)) gtk_box_append(GTK_BOX(p), c);
    else if (GTK_IS_STACK(p)) gtk_stack_add_child(GTK_STACK(p), c);
    else if (GTK_IS_REVEALER(p)) gtk_revealer_set_child(GTK_REVEALER(p), c);
    else if (GTK_IS_BUTTON(p)) gtk_button_set_child(GTK_BUTTON(p), c);
    else if (GTK_IS_OVERLAY(p)) {
        if (!gtk_overlay_get_child(GTK_OVERLAY(p))) gtk_overlay_set_child(GTK_OVERLAY(p), c);
        else gtk_overlay_add_overlay(GTK_OVERLAY(p), c);
    }
}

// Puts a child at a position in a box, or moves it there; past the end means last.
void ic_insert(uint32_t box, uint32_t child, int32_t at) {
    GtkWidget *p = WIDGET(box), *c = WIDGET(child), *now = c ? gtk_widget_get_parent(c) : NULL;
    if (!p || !c || !GTK_IS_BOX(p) || (now && now != p)) return;
    GtkWidget *before = NULL;
    for (GtkWidget *next = gtk_widget_get_first_child(p); next && at > 0; next = gtk_widget_get_next_sibling(next)) {
        if (next == c) continue;
        before = next;
        at--;
    }
    if (now) { gtk_box_reorder_child_after(GTK_BOX(p), c, before); return; }
    gtk_box_insert_child_after(GTK_BOX(p), c, before);
    sync_wide(c);
}

void ic_stack_show(uint32_t stack, uint32_t child) {
    GtkWidget *s = WIDGET(stack), *c = WIDGET(child);
    if (s && c && GTK_IS_STACK(s) && gtk_widget_get_parent(c) == s) gtk_stack_set_visible_child(GTK_STACK(s), c);
}

void ic_visible(uint32_t id, int32_t on) {
    GtkWidget *w = WIDGET(id);
    if (w) gtk_widget_set_visible(w, on != 0);
}

void ic_class(uint32_t id, const uint8_t *s, size_t n, int32_t on) {
    GtkWidget *w = WIDGET(id);
    g_autofree char *t = DUP(s, n);
    if (w && on) gtk_widget_add_css_class(w, t);
    else if (w) gtk_widget_remove_css_class(w, t);
}

void ic_expand(uint32_t id, int32_t h, int32_t v) {
    GtkWidget *w = WIDGET(id);
    if (!w) return;
    gtk_widget_set_hexpand(w, h != 0);
    gtk_widget_set_vexpand(w, v != 0);
}

void ic_align(uint32_t id, int32_t h, int32_t v) {
    GtkWidget *w = WIDGET(id);
    if (!w) return;
    gtk_widget_set_halign(w, (GtkAlign)CLAMP(h, 0, 3));
    gtk_widget_set_valign(w, (GtkAlign)CLAMP(v, 0, 3));
}

void ic_size(uint32_t id, int32_t width, int32_t height) {
    GtkWidget *w = WIDGET(id);
    if (w) gtk_widget_set_size_request(w, width, height);
}

void ic_focus(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    AdwDialog *d = adw_window_get_visible_dialog(ADW_WINDOW(UI("window")));
    // A question on screen keeps the keyboard.
    if (!w || (d && !gtk_widget_is_ancestor(w, GTK_WIDGET(d)))) return;
    gtk_widget_grab_focus(w);
    if (GTK_IS_EDITABLE(w)) gtk_editable_select_region(GTK_EDITABLE(w), 0, -1);
}

uint32_t ic_focused(void) {
    for (GtkWidget *w = gtk_window_get_focus(GTK_WINDOW(UI("window"))); w; w = gtk_widget_get_parent(w)) {
        const char *name = gtk_buildable_get_buildable_id(GTK_BUILDABLE(w));
        uint32_t id = name && *name == 'n' ? (uint32_t)g_ascii_strtoull(name + 1, NULL, 10) : 0;
        if (id && WIDGET(id) == w) return id;
    }
    return 0;
}

// Goes on typing at the end of an entry.
void ic_caret(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    if (w && GTK_IS_EDITABLE(w)) gtk_editable_set_position(GTK_EDITABLE(w), -1);
}

void ic_css(const uint8_t *s, size_t n) {
    GtkCssProvider *p = gtk_css_provider_new();
    g_autofree char *t = DUP(s, n);
    gtk_css_provider_load_from_string(p, t);
    gtk_style_context_add_provider_for_display(gdk_display_get_default(), GTK_STYLE_PROVIDER(p),
                                               GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
    g_object_unref(p);
}

typedef struct { uint32_t id; } Timer;

static gboolean on_timer(gpointer data) {
    push(EV_TIMER, ((Timer *)data)->id, 0, 0, NULL);
    return G_SOURCE_REMOVE;
}

void ic_timer(uint32_t id, uint32_t ms) {
    Timer *t = g_new(Timer, 1);
    t->id = id;
    g_timeout_add_full(G_PRIORITY_DEFAULT, ms, on_timer, t, g_free);
}

// A file descriptor with something to read becomes an event, so Blood's own threads and sockets can wake the loop.
static gboolean on_fd(int fd, GIOCondition why, gpointer id) {
    push(EV_FD, ID(id), fd, (why & (G_IO_HUP | G_IO_ERR)) != 0, NULL);
    return G_SOURCE_CONTINUE;
}

void ic_unwatch(uint32_t id) {
    guint source = GPOINTER_TO_UINT(g_hash_table_lookup(g_watches, DATA(id)));
    if (!source) return;
    g_source_remove(source);
    g_hash_table_remove(g_watches, DATA(id));
}

void ic_watch(uint32_t id, int32_t fd) {
    ic_unwatch(id);
    guint source = g_unix_fd_add(fd, G_IO_IN | G_IO_HUP | G_IO_ERR, on_fd, DATA(id));
    g_hash_table_insert(g_watches, DATA(id), GUINT_TO_POINTER(source));
}

// ---------------------------------------------------------------- web views

static void login_moved_on(WebKitWebView *v, uint32_t id);

#include "held.h"
#include "memory.h"
#include "awake.h"
#include "corner.h"

static void hear_anyway(WebKitWebView *v);

static void on_load(WebKitWebView *v, WebKitLoadEvent e, gpointer id) {
    if (e == WEBKIT_LOAD_STARTED) {
        guint turn = ID(g_object_steal_data(G_OBJECT(v), "ic-reuse-turn"));
        if (turn && turn == popup_input_turn && popup_input_view == whereabouts.id && !windows_opened &&
            g_get_monotonic_time() - popup_input_at < G_TIME_SPAN_SECOND && !gtk_widget_get_mapped(GTK_WIDGET(v))) {
            ++windows_opened;
            push(EV_REUSE, ID(id), popup_input_view, 0, NULL);
        }
    }
    // Another load took the place of the one the person asked for, or that one is over. The end of the load before it is
    // told as well, and then the view is on its way already.
    const char *asked = g_object_get_data(G_OBJECT(v), "ic-asked");
    if (asked && (e == WEBKIT_LOAD_COMMITTED || (e != WEBKIT_LOAD_REDIRECTED && g_strcmp0(asked, webkit_web_view_get_uri(v))))) asked_for(v, NULL);
    if (e == WEBKIT_LOAD_FINISHED) hear_anyway(v);
    if (e == WEBKIT_LOAD_COMMITTED) {
        if (whereabouts.id == ID(id)) clear_playback();
        if (g_object_get_data(G_OBJECT(v), "ic-trouble") != DATA(2)) g_object_set_data(G_OBJECT(v), "ic-cert", NULL);
        if (g_object_get_data(G_OBJECT(v), "ic-trouble") != DATA(2)) g_object_set_data(G_OBJECT(v), "ic-retry", NULL);
        g_object_set_data(G_OBJECT(v), "ic-acted", NULL);
        g_object_set_data_full(G_OBJECT(v), "ic-here", g_strdup(webkit_web_view_get_uri(v)), g_free);
        g_object_set_data(G_OBJECT(v), "ic-trouble", DATA(g_object_get_data(G_OBJECT(v), "ic-trouble") == DATA(2)));
        login_moved_on(v, ID(id));
        arrive_with(v);
        watching(v, FALSE);
        corner_moved_on(v);
    }
    tell_address(v, ID(id), FALSE);
    push(EV_LOAD, ID(id), (int64_t)e, g_get_monotonic_time(), webkit_web_view_get_uri(v));
}

#include "trouble.h"

// Some old sites have no https at all. A site that has it and shows a wrong certificate is not one of them.
static gboolean no_https(WebKitWebView *v, const char *uri, GError *err) {
    const char *guess = g_object_get_data(G_OBJECT(v), "ic-guess");
    if (!guess || !uri || !err || !g_str_has_prefix(guess, "https://") || strcmp(guess, uri)) return FALSE;
    // Never silently downgrade public sites or a bad certificate. Only a local appliance
    // without a TLS endpoint can justify trying the typed host over cleartext.
    if (!g_error_matches(err, G_TLS_ERROR, G_TLS_ERROR_NOT_TLS) &&
        !g_error_matches(err, G_IO_ERROR, G_IO_ERROR_CONNECTION_REFUSED) &&
        !g_error_matches(err, G_TLS_ERROR, G_TLS_ERROR_EOF)) return FALSE;
    g_autoptr(GUri) parsed = g_uri_parse(uri, G_URI_FLAGS_ENCODED, NULL);
    const char *host = parsed ? g_uri_get_host(parsed) : NULL;
    if (!host || g_uri_get_userinfo(parsed)) return FALSE;
    return nearby(host);
}

static gboolean on_failed(WebKitWebView *v, WebKitLoadEvent e, const char *uri, GError *err, gpointer unused) {
    (void)e; (void)unused;
    if (no_https(v, uri, err)) {
        g_autofree char *plain = g_strconcat("http", uri + strlen("https"), NULL);
        g_object_set_data(G_OBJECT(v), "ic-guess", NULL);
        asked_for(v, plain);
        webkit_web_view_load_uri(v, plain);
        return TRUE;
    }
    return explain(v, uri, err);
}

static void on_title(WebKitWebView *v, GParamSpec *p, gpointer id) {
    (void)p;
    push(EV_TITLE, ID(id), 0, 0, webkit_web_view_get_title(v));
}

static void on_uri(WebKitWebView *v, GParamSpec *p, gpointer id) {
    (void)p;
    const char *uri = webkit_web_view_get_uri(v), *asked = g_object_get_data(G_OBJECT(v), "ic-asked");
    guard(v, uri);
    // What the person asked for never set out.
    if (asked && g_strcmp0(uri, asked) && !webkit_web_view_is_loading(v)) asked_for(v, NULL);
    tell_address(v, ID(id), !webkit_web_view_is_loading(v) && !g_object_get_data(G_OBJECT(v), "ic-trouble"));
    // An app that changes its page without loading one may have another colour there.
    if (!webkit_web_view_is_loading(v)) webkit_web_view_evaluate_javascript(v, "globalThis.ichorTop?.()", -1, PAGE_WORLD, NULL, NULL, NULL, NULL);
}

static void on_progress(WebKitWebView *v, GParamSpec *p, gpointer id) {
    (void)p;
    push(EV_PROGRESS, ID(id), (int64_t)(webkit_web_view_get_estimated_load_progress(v) * 1000), 0, NULL);
}

static void on_sound(WebKitWebView *v, GParamSpec *p, gpointer id) {
    (void)p;
    gboolean plays = webkit_web_view_is_playing_audio(v);
    webkit_web_view_evaluate_javascript(v, plays ? "globalThis.ichorSound?.(true)" : "globalThis.ichorSound?.(false)", -1, PAGE_WORLD, NULL, NULL, NULL, NULL);
    push(EV_SOUND, ID(id), plays, 0, NULL);
}

void ic_mute(uint32_t id, int32_t on) {
    WebKitWebView *v = VIEW(id);
    if (v) webkit_web_view_set_is_muted(v, on != 0);
}

#include "part.h"
#include "links.h"
#include "rest.h"
#include "find.h"
#include "permits.h"
#include "logins.h"
#include "sync.h"
#include "kept.h"
#include "bring.h"

static void wire_view(uint32_t id, GtkWidget *v) {
    connect_tab_icon(WEBKIT_WEB_VIEW(v), id);
    g_object_set_data(G_OBJECT(v), "ic-id", DATA(id));
    g_signal_connect(webkit_web_view_get_user_content_manager(WEBKIT_WEB_VIEW(v)), "script-message-received::logins", G_CALLBACK(on_login_said), DATA(id));
    g_signal_connect(webkit_web_view_get_user_content_manager(WEBKIT_WEB_VIEW(v)), "script-message-received::held", G_CALLBACK(on_held), DATA(id));
    g_signal_connect(webkit_web_view_get_user_content_manager(WEBKIT_WEB_VIEW(v)), "script-message-received::watching", G_CALLBACK(on_watching), DATA(id));
    g_signal_connect(webkit_web_view_get_user_content_manager(WEBKIT_WEB_VIEW(v)), "script-message-received::corner", G_CALLBACK(on_corner_said), DATA(id));
    g_signal_connect(webkit_web_view_get_user_content_manager(WEBKIT_WEB_VIEW(v)), "script-message-received::wheel", G_CALLBACK(on_wheel), DATA(id));
    g_signal_connect(webkit_web_view_get_user_content_manager(WEBKIT_WEB_VIEW(v)), "script-message-received::anyway", G_CALLBACK(on_anyway), DATA(id));
    g_signal_connect(webkit_web_view_get_user_content_manager(WEBKIT_WEB_VIEW(v)), "script-message-received::top", G_CALLBACK(on_top), DATA(id));
    g_signal_connect(v, "create", G_CALLBACK(on_create), DATA(id));
    g_signal_connect(v, "close", G_CALLBACK(on_page_done), DATA(id));
    g_signal_connect(v, "script-dialog", G_CALLBACK(on_script_dialog), DATA(id));
    g_signal_connect(v, "decide-policy", G_CALLBACK(on_policy), DATA(id));
    g_signal_connect(v, "context-menu", G_CALLBACK(on_page_menu), DATA(id));
    g_signal_connect(v, "mouse-target-changed", G_CALLBACK(on_target), NULL);
    g_signal_connect(v, "user-message-received", G_CALLBACK(on_filter_message), DATA(id));
    g_signal_connect(v, "load-changed", G_CALLBACK(on_load), DATA(id));
    g_signal_connect(v, "load-failed", G_CALLBACK(on_failed), DATA(id));
    g_signal_connect(v, "load-failed-with-tls-errors", G_CALLBACK(on_certificate), DATA(id));
    g_signal_connect(v, "notify::title", G_CALLBACK(on_title), DATA(id));
    g_signal_connect(v, "notify::uri", G_CALLBACK(on_uri), DATA(id));
    g_signal_connect(v, "notify::estimated-load-progress", G_CALLBACK(on_progress), DATA(id));
    g_signal_connect(v, "notify::is-playing-audio", G_CALLBACK(on_sound), DATA(id));
    g_signal_connect(v, "query-permission-state", G_CALLBACK(on_query), DATA(id));
    g_signal_connect(v, "show-notification", G_CALLBACK(on_note), DATA(id));
    g_signal_connect(v, "notify::camera-capture-state", G_CALLBACK(on_capture), DATA(id));
    g_signal_connect(v, "notify::microphone-capture-state", G_CALLBACK(on_capture), DATA(id));
    g_signal_connect(v, "notify::display-capture-state", G_CALLBACK(on_capture), DATA(id));
    g_signal_connect(v, "web-process-terminated", G_CALLBACK(on_crashed), DATA(id));
    g_signal_connect(v, "print", G_CALLBACK(on_print), NULL);
    g_signal_connect(v, "enter-fullscreen", G_CALLBACK(on_cinema), GINT_TO_POINTER(1));
    g_signal_connect(v, "leave-fullscreen", G_CALLBACK(on_cinema), NULL);
    put(id, v);
}

#include "spelling.h"

// Flags can be the first use of WebKit. Determine the page module's availability
// before creating settings so a trip to Flags cannot change call permissions.
static void prepare_views(void) {
    static gboolean first = TRUE;
    if (first) {
        first = FALSE;
        page_module = configure_extension();
        if (!page_module) g_printerr("ichor: basic blocking only, and no calls. Run tools/filters.sh for the rest.\n");
        views_prepared = TRUE;
        check_spelling();
        g_signal_connect(pages(), "initialize-notification-permissions", G_CALLBACK(note_rules), NULL);
    }
}

#include "flags.h"

// `jar` says whose cookies it uses: 0 the shared ones, more than 0 those of one space, -1 none that last.
// With `like`, it uses those of that view instead.
void ic_view(uint32_t id, int32_t jar, uint32_t like, uint32_t sibling, const uint8_t *url, size_t n) {
    prepare_views();
    WebKitWebView *other = VIEW(like);
    g_autoptr(WebKitNetworkSession) session = other ? g_object_ref(webkit_web_view_get_network_session(other)) : open_jar(jar);
    WebKitWebView *related = VIEW(sibling);
    if (related && jar >= 0 && !(kept && g_hash_table_contains(kept, DATA(id))) &&
        webkit_web_view_get_network_session(related) == session &&
        !webkit_web_view_is_loading(related) && !g_object_get_data(G_OBJECT(related), "ic-trouble")) {
        const char *here = g_object_get_data(G_OBJECT(related), "ic-here");
        g_autofree char *there = DUP(url, n);
        g_autoptr(WebKitSecurityOrigin) a = here ? webkit_security_origin_new_for_uri(here) : NULL;
        g_autoptr(WebKitSecurityOrigin) b = webkit_security_origin_new_for_uri(there);
        g_autofree char *origin = a ? webkit_security_origin_to_string(a) : NULL;
        g_autofree char *target = b ? webkit_security_origin_to_string(b) : NULL;
        if (origin && target && !strcmp(origin, target) &&
            (g_str_has_prefix(target, "https://") || g_str_has_prefix(target, "http://"))) {
            wire_view(id, opened_view(related));
            return;
        }
    }
    wire_view(id, protected_view(session));
}

// Gives a view that a page opened its place among the others. 0 when it is gone already.
int32_t ic_adopt(uint32_t id, uint32_t token) {
    GtkWidget *v = waiting ? g_hash_table_lookup(waiting, DATA(token)) : NULL;
    if (!v) return 0;
    g_object_set_data(G_OBJECT(v), "ic-opened", v);
    wire_view(id, v);
    ic_refuse(token);
    return 1;
}

void ic_view_load(uint32_t id, const uint8_t *url, size_t n) {
    WebKitWebView *v = VIEW(id);
    g_autofree char *s = DUP(url, n);
    if (!v) return;
    if (reported_site(s)) {
        show_trouble(v, s, "Suspected phishing site",
                     "This address appears on the Phishing Army list. Ichor blocked it before sending a request.",
                     "Check the spelling or open a trusted bookmark instead.", FALSE);
        return;
    }
    guard(v, s);
    g_object_set_data(G_OBJECT(v), "ic-guess", NULL);
    g_object_set_data(G_OBJECT(v), "ic-login", NULL);
    g_object_set_data(G_OBJECT(v), "ic-went", v);
    asked_for(v, s);
    webkit_web_view_load_uri(v, s);
    // The way WebKit spells it, to know that load again.
    if (webkit_web_view_get_uri(v)) asked_for(v, webkit_web_view_get_uri(v));
}

// The person typed a name without a scheme, so https was only our guess.
void ic_view_guessed(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    if (v) g_object_set_data_full(G_OBJECT(v), "ic-guess", g_strdup(webkit_web_view_get_uri(v)), g_free);
}

// 0 stop, 1 reload, 2 reload bypassing the cache, 3 back, 4 forward
void ic_view_do(uint32_t id, int32_t what) {
    WebKitWebView *v = VIEW(id);
    if (!v) return;
    const char *retry = g_object_get_data(G_OBJECT(v), "ic-retry");
    if ((what == 1 || what == 2) && retry && (g_str_has_prefix(retry, "https://") || g_str_has_prefix(retry, "http://"))) {
        ic_view_load(id, (const uint8_t *)retry, strlen(retry));
        return;
    }
    switch (what) {
        case 0: webkit_web_view_stop_loading(v); break;
        case 1: webkit_web_view_reload(v); break;
        case 2: webkit_web_view_reload_bypass_cache(v); break;
        case 3: webkit_web_view_go_back(v); break;
        case 4: webkit_web_view_go_forward(v); break;
        case 5: inspect(v); break;
        default: break;
    }
}

typedef struct { uint32_t id; int64_t token; } Ask;

static void on_result(GObject *o, GAsyncResult *r, gpointer data) {
    g_autofree Ask *ask = data;
    g_autoptr(GError) err = NULL;
    g_autoptr(JSCValue) v = webkit_web_view_evaluate_javascript_finish(WEBKIT_WEB_VIEW(o), r, &err);
    g_autofree char *json = v ? jsc_value_to_json(v, 0) : NULL;
    push(EV_RESULT, ask->id, ask->token, v != NULL, v ? json : err ? err->message : NULL);
}

// Runs a script and reports its value as JSON. A named world shares the page's DOM but none of its variables,
// so a page can neither see nor change what Ichor runs there. No name means the page's own world.
void ic_view_eval(uint32_t id, const uint8_t *world, size_t world_n, const uint8_t *js, size_t n, int64_t token) {
    WebKitWebView *v = VIEW(id);
    if (!v) { push(EV_RESULT, id, token, 0, "no such view"); return; }
    g_autofree char *name = world_n ? DUP(world, world_n) : NULL;
    Ask *ask = g_new(Ask, 1);
    *ask = (Ask){ id, token };
    webkit_web_view_evaluate_javascript(v, (const char *)js, (gssize)n, name, NULL, NULL, on_result, ask);
}

// The AI looks at a page, after doing `moves` there when there are any. See ui/agent.js. It shares a world with
// ui/logins.js, which knows the password fields that a page turned into plain ones.
static void on_turn(GObject *o, GAsyncResult *r, gpointer data) {
    g_autofree Ask *ask = data;
    g_autoptr(GError) err = NULL;
    g_autoptr(JSCValue) v = webkit_web_view_call_async_javascript_function_finish(WEBKIT_WEB_VIEW(o), r, &err);
    g_autofree char *json = v ? jsc_value_to_json(v, 0) : NULL;
    push(EV_RESULT, ask->id, ask->token, json != NULL, json ? json : err ? err->message : NULL);
}

void ic_view_turn(uint32_t id, const uint8_t *moves, size_t n, int64_t token) {
    static const char script[] = {
#embed "ui/agent.js" suffix(,)
        0
    };
    WebKitWebView *v = VIEW(id);
    if (!v) { push(EV_RESULT, id, token, 0, "no such view"); return; }
    if (n) {
        // The person asked for this, so it may open a window or save a file like their own click.
        windows_opened = files_started = apps_asked = pages_printed = 0;
        g_object_set_data(G_OBJECT(v), "ic-acted", v);
    }
    // WebKit forgets a world, and with it the numbers of things, when nothing holds on to it. A handler does.
    webkit_user_content_manager_register_script_message_handler(webkit_web_view_get_user_content_manager(v), "ichor", PAGE_WORLD);
    g_autofree char *text = DUP(moves, n);
    GVariantDict said;
    g_variant_dict_init(&said, NULL);
    g_variant_dict_insert(&said, "moves", "s", text);
    Ask *ask = g_new(Ask, 1);
    *ask = (Ask){ id, token };
    webkit_web_view_call_async_javascript_function(v, script, -1, g_variant_dict_end(&said), PAGE_WORLD, NULL, NULL, on_turn, ask);
}

#include "reader.h"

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

void ic_view_snapshot(uint32_t id, const uint8_t *path, size_t n) {
    WebKitWebView *v = VIEW(id);
    if (!v) { push(EV_SNAPSHOT, id, 0, 0, "no such view"); return; }
    Snap *s = g_new0(Snap, 1);
    s->id = id;
    s->path = DUP(path, n);
    webkit_web_view_get_snapshot(v, WEBKIT_SNAPSHOT_REGION_VISIBLE, WEBKIT_SNAPSHOT_OPTIONS_NONE, NULL, on_snapshot, s);
}

// Where an object is inside the window: x, y, width, height. 0 when it can't be seen. For tests that click on it.
int32_t ic_where(uint32_t id, int32_t *out, size_t n) {
    GtkWidget *w = WIDGET(id);
    graphene_rect_t r;
    if (n < 4 || !w || !gtk_widget_get_mapped(w) || !gtk_widget_compute_bounds(w, UI("window"), &r)) return 0;
    graphene_point_t middle = GRAPHENE_POINT_INIT((float)gtk_widget_get_width(w) / 2, (float)gtk_widget_get_height(w) / 2), here;
    for (GtkWidget *p = gtk_widget_get_parent(w); p && !GTK_IS_NATIVE(p); p = gtk_widget_get_parent(p)) {
        // Scrolled out of sight.
        if (gtk_widget_get_overflow(p) == GTK_OVERFLOW_HIDDEN && gtk_widget_compute_point(w, p, &middle, &here) &&
            (here.x < 0 || here.y < 0 || here.x > (float)gtk_widget_get_width(p) || here.y > (float)gtk_widget_get_height(p))) return 0;
    }
    out[0] = (int32_t)r.origin.x;
    out[1] = (int32_t)r.origin.y;
    out[2] = (int32_t)r.size.width;
    out[3] = (int32_t)r.size.height;
    return 1;
}

static void read_out(GtkWidget *w, GString *all) {
    if (GTK_IS_LABEL(w) && gtk_widget_get_mapped(w)) g_string_append_printf(all, "%s%s", all->len ? "\n" : "", gtk_label_get_text(GTK_LABEL(w)));
    for (GtkWidget *c = gtk_widget_get_first_child(w); c; c = gtk_widget_get_next_sibling(c)) read_out(c, all);
}

// What a person can read on a widget, its tooltip last. An open question comes with the window. For tests.
uint64_t ic_words(uint32_t id, uint8_t *out, size_t cap) {
    GtkWidget *w = WIDGET(id);
    g_autoptr(GString) all = g_string_new(NULL);
    if (w) read_out(w, all);
    const char *tip = w ? gtk_widget_get_tooltip_text(w) : NULL;
    if (tip) g_string_append_printf(all, "\n%s", tip);
    size_t len = MIN(all->len, cap);
    if (len) memcpy(out, all->str, len);
    return len;
}

// Open menus are surfaces of their own, above the window. Draws them where they are on screen.
static void draw_popovers(GtkSnapshot *snap, GtkWidget *w, double x, double y) {
    for (GtkWidget *c = gtk_widget_get_first_child(w); c; c = gtk_widget_get_next_sibling(c)) {
        double cx = x, cy = y;
        if (GTK_IS_POPOVER(c)) {
            GdkSurface *surface = gtk_native_get_surface(GTK_NATIVE(c));
            if (!surface || !gdk_surface_get_mapped(surface)) continue;
            double dx = 0, dy = 0;
            gtk_native_get_surface_transform(GTK_NATIVE(c), &dx, &dy);
            cx += gdk_popup_get_position_x(GDK_POPUP(surface));
            cy += gdk_popup_get_position_y(GDK_POPUP(surface));
            g_autoptr(GdkPaintable) paintable = gtk_widget_paintable_new(c);
            gtk_snapshot_save(snap);
            gtk_snapshot_translate(snap, &GRAPHENE_POINT_INIT((float)(cx + dx), (float)(cy + dy)));
            gdk_paintable_snapshot(paintable, snap, gtk_widget_get_width(c), gtk_widget_get_height(c));
            gtk_snapshot_restore(snap);
        }
        draw_popovers(snap, c, cx, cy);
    }
}

// Draws a whole window, chrome and open menus included, into a PNG. For tests: it shows what a person would see.
int32_t ic_window_snapshot(uint32_t id, const uint8_t *path, size_t n) {
    GtkWidget *w = WIDGET(id);
    // A window that lies over it, like the one for a printer, is what a person looks at.
    GListModel *all = gtk_window_get_toplevels();
    for (guint i = 0; w && i < g_list_model_get_n_items(all); i++) {
        g_autoptr(GtkWidget) over = g_list_model_get_item(all, i);
        if (gtk_widget_get_mapped(over) && gtk_window_get_transient_for(GTK_WINDOW(over)) == (GtkWindow *)w) w = over;
    }
    GtkNative *native = w ? gtk_widget_get_native(w) : NULL;
    GskRenderer *renderer = native ? gtk_native_get_renderer(native) : NULL;
    if (!renderer) return 0;
    int width = gtk_widget_get_width(w), height = gtk_widget_get_height(w);
    g_autoptr(GdkPaintable) paintable = gtk_widget_paintable_new(w);
    GtkSnapshot *snap = gtk_snapshot_new();
    gdk_paintable_snapshot(paintable, snap, width, height);
    double x = 0, y = 0;
    gtk_native_get_surface_transform(native, &x, &y);
    draw_popovers(snap, w, -x, -y);
    GskRenderNode *node = gtk_snapshot_free_to_node(snap);
    if (!node) return 0;
    g_autoptr(GdkTexture) t = gsk_renderer_render_texture(renderer, node, &GRAPHENE_RECT_INIT(0, 0, width, height));
    gsk_render_node_unref(node);
    g_autofree char *p = DUP(path, n);
    return t && gdk_texture_save_to_png(t, p);
}
