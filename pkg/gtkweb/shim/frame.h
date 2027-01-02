// GTK owns the adaptive layout. Blood binds its controls and handles input.
static GtkBuilder *frame;
#define UI(name) GTK_WIDGET(gtk_builder_get_object(frame, name))

static void on_click(GtkButton *b, gpointer id);
static void on_text(GtkEditable *e, gpointer id);
static void on_enter(GtkEntry *e, gpointer id);
static void sync_shade(void);
static void read_playback(GtkWidget *, gpointer);
void ic_css(const uint8_t *s, size_t n);

#include "icons.h"

static void set_svg(GtkWidget *image, const uint8_t *data, size_t len) {
    g_autoptr(GBytes) bytes = g_bytes_new_static(data, len);
    g_autoptr(GtkSvg) svg = gtk_svg_new_from_bytes(bytes);
    if (GTK_IS_IMAGE(image)) gtk_image_set_from_paintable(GTK_IMAGE(image), GDK_PAINTABLE(svg));
    else gtk_picture_set_paintable(GTK_PICTURE(image), GDK_PAINTABLE(svg));
}

static void set_landscape(gboolean dark) {
    static const uint8_t day[] = {
#embed "ui/quiet.svg"
    };
    static const uint8_t night[] = {
#embed "ui/moonrise.svg"
    };
    set_svg(UI("landscape"), dark ? night : day, dark ? sizeof night : sizeof day);
}

static void sync_theme(AdwStyleManager *m, GParamSpec *pspec, gpointer data) {
    (void)pspec; (void)data;
    gboolean dark = adw_style_manager_get_dark(m);
    if (gtk_picture_get_paintable(GTK_PICTURE(UI("landscape")))) set_landscape(dark);
    if (dark) gtk_widget_add_css_class(UI("window"), "dark");
    else gtk_widget_remove_css_class(UI("window"), "dark");
    sync_shade();
}

int32_t ic_dark(void) {
    return adw_style_manager_get_dark(adw_style_manager_get_default());
}

void ic_theme(int32_t mode) {
    if (mode == 3) gtk_widget_add_css_class(UI("window"), "oled");
    else gtk_widget_remove_css_class(UI("window"), "oled");
    AdwStyleManager *m = adw_style_manager_get_default();
    if (mode < 0) mode = adw_style_manager_get_dark(m) ? 1 : 2;
    adw_style_manager_set_color_scheme(m, mode == 1 ? ADW_COLOR_SCHEME_FORCE_LIGHT :
                                            mode >= 2 ? ADW_COLOR_SCHEME_FORCE_DARK : ADW_COLOR_SCHEME_DEFAULT);
    sync_shade();
}

#include "bars.h"
#include "split.h"
#include "build.h"

static void activate_field(GtkButton *button, gpointer unused) {
    (void)button; (void)unused;
    g_signal_emit_by_name(UI("field"), "activate");
}

static GtkWidget *build_frame(void) {
    static const uint8_t layout[] = {
#embed "ui/frame.ui"
    };
    static const uint8_t base[] = {
#embed "search/look.css"
    };
    static const uint8_t style[] = {
#embed "ui/frame.css"
    };
    static const uint8_t tasks[] = {
#embed "ui/todo.css"
    };
    static const uint8_t settings[] = {
#embed "ui/settings.css"
    };
    static const uint8_t agent[] = {
#embed "ui/agent.css"
    };
    static const uint8_t logo[] = {
#embed "ui/io.github.AdarshJ173.Ichor.svg"
    };
    adw_init();
    g_type_ensure(ic_shade_get_type());
    g_type_ensure(ic_ring_get_type());
    frame = gtk_builder_new_from_string((const char *)layout, sizeof layout);
    use_icons(frame);
    ic_css(base, sizeof base);
    ic_css(style, sizeof style);
    ic_css(tasks, sizeof tasks);
    ic_css(settings, sizeof settings);
    ic_css(agent, sizeof agent);
    set_svg(UI("symbol"), logo, sizeof logo);
    AdwStyleManager *m = adw_style_manager_get_default();
    g_signal_connect(m, "notify::dark", G_CALLBACK(sync_theme), NULL);
    sync_theme(m, NULL, NULL);
    setup_bars();
    setup_split();
    g_signal_connect(UI("submit"), "clicked", G_CALLBACK(activate_field), NULL);
    g_signal_connect(UI("protection"), "map", G_CALLBACK(read_playback), NULL);
    return UI("window");
}

void ic_bind(uint32_t id, const uint8_t *name, size_t n) {
    g_autofree char *s = DUP(name, n);
    GtkWidget *w = UI(s);
    g_return_if_fail(w);
    put(id, w);
    wire(id, w);
    GtkWidget *menu = GTK_IS_BUTTON(w) ? gtk_widget_get_ancestor(w, GTK_TYPE_POPOVER) : NULL;
    if (menu && !gtk_widget_is_ancestor(w, UI("page_commands"))) g_signal_connect_swapped(w, "clicked", G_CALLBACK(gtk_popover_popdown), menu);
}

static void toast(const char *message) {
    AdwToast *t = adw_toast_new(message);
    adw_toast_set_use_markup(t, FALSE);
    adw_toast_set_timeout(t, 2);
    adw_toast_overlay_add_toast(ADW_TOAST_OVERLAY(UI("toasts")), t);
}

void ic_toast(const uint8_t *s, size_t n) {
    g_autofree char *message = DUP(s, n);
    toast(message);
}

static void on_toast_button(AdwToast *t, gpointer id) {
    (void)t;
    push(EV_CLICK, ID(id), 0, 0, NULL);
}

static void on_toast_gone(gpointer table, GObject *t) {
    GHashTableIter all;
    gpointer now;
    g_hash_table_iter_init(&all, table);
    while (g_hash_table_iter_next(&all, NULL, &now)) if (now == t) g_hash_table_iter_remove(&all);
}

static GHashTable *toasts;  // object id -> the toast that offers it

// Takes back an offer that is no longer needed.
void ic_hush(uint32_t id) {
    AdwToast *t = toasts ? g_hash_table_lookup(toasts, DATA(id)) : NULL;
    if (t) adw_toast_dismiss(t);
}

// A toast that offers one thing to do about it, such as taking it back. A newer one of the same kind replaces it.
void ic_offer(uint32_t id, const uint8_t *s, size_t n, const uint8_t *button, size_t button_n) {
    g_autofree char *message = DUP(s, n), *label = DUP(button, button_n);
    AdwToast *t = adw_toast_new(message);
    adw_toast_set_use_markup(t, FALSE);
    adw_toast_set_button_label(t, label);
    adw_toast_set_timeout(t, 6);
    g_signal_connect(t, "button-clicked", G_CALLBACK(on_toast_button), DATA(id));
    if (!toasts) toasts = g_hash_table_new(NULL, NULL);
    ic_hush(id);
    g_hash_table_insert(toasts, DATA(id), t);
    g_object_weak_ref(G_OBJECT(t), on_toast_gone, toasts);
    adw_toast_overlay_add_toast(ADW_TOAST_OVERLAY(UI("toasts")), t);
}

// On the start page the field sits in the middle. While a list hangs from it, it keeps its place and the list grows down.
// Returns how high that list can be.
int32_t ic_hold_field(int32_t on) {
    static int32_t room;
    GtkWidget *clamp = UI("field_box"), *area = gtk_widget_get_parent(clamp);
    graphene_rect_t r;
    if (on == gtk_widget_has_css_class(clamp, "held")) return room;
    if (on && gtk_widget_compute_bounds(clamp, area, &r)) room = gtk_widget_get_height(area) - (int)(r.origin.y + r.size.height) - 14;
    if (on) gtk_widget_add_css_class(clamp, "held");
    else gtk_widget_remove_css_class(clamp, "held");
    if (gtk_widget_has_css_class(clamp, "home")) {
        gtk_widget_set_margin_top(clamp, on ? (int)r.origin.y : 0);
        gtk_widget_set_valign(clamp, on ? GTK_ALIGN_START : GTK_ALIGN_CENTER);
    }
    return room;
}

void ic_palette(int32_t shown, int32_t home, int32_t ephemeral) {
    GtkWidget *clamp = UI("field_box");
    if (home) {
        if (!gtk_picture_get_paintable(GTK_PICTURE(UI("landscape"))))
            set_landscape(adw_style_manager_get_dark(adw_style_manager_get_default()));
        gtk_widget_add_css_class(clamp, "home");
        gtk_window_set_title(GTK_WINDOW(UI("window")), "Ichor");
    } else gtk_widget_remove_css_class(clamp, "home");
    if (ephemeral) gtk_widget_add_css_class(UI("query"), "private");
    else gtk_widget_remove_css_class(UI("query"), "private");
    set_icon(UI("search_icon"), ephemeral ? "hat-glasses" : "search");
    gtk_widget_set_valign(clamp, home ? GTK_ALIGN_CENTER : GTK_ALIGN_START);
    gtk_widget_set_margin_top(clamp, home ? 0 : 48);
    gtk_widget_set_visible(UI("landscape"), home);
    gtk_widget_set_visible(UI("scrim"), shown && !home);
    gtk_widget_set_visible(clamp, shown);
}

void ic_shield(uint32_t id) {
    WebKitWebView *web = VIEW(id);
    g_autofree char *host = web ? top_host(web) : NULL;
    gtk_widget_set_visible(UI("shield"), host != NULL);
    if (!host) return;
    gboolean open = g_object_get_data(G_OBJECT(web), "ic-open") != NULL, off = open && !strcmp(let_through, "*");
    int64_t count = ic_blocked(id);
    set_icon(UI("shield"), open ? "shield-off" : count < 0 ? "shield" : "shield-check");
    gtk_label_set_text(GTK_LABEL(UI("shield_title")), off ? "Protection is off" : open ? "Protection paused" :
                       count < 0 ? "Basic protection" : "Protection on");
    g_autofree char *note = off ? g_strdup("Ads and trackers may load on every site.") : open ? g_strdup_printf("Ads and trackers may load on %s.", host)
        : count < 0 ? g_strdup("Built-in WebKit rules are active. The additional filter lists are unavailable.")
        : g_strdup_printf("EasyList and EasyPrivacy blocked %ld request%s. Built-in WebKit rules are also active.",
                          (long)count, count == 1 ? "" : "s");
    gtk_label_set_text(GTK_LABEL(UI("shield_note")), note);
    gtk_button_set_label(GTK_BUTTON(UI("pause")), off ? "Turn on and reload" : open ? "Resume and reload" : "Pause on this site");
}

static struct { uint32_t id; int32_t loading, ephemeral; char *name, *icon; } whereabouts;

// Only the current opening of this popover can receive the snapshot.
static guint playback_serial;
static void clear_playback(void) {
    ++playback_serial;
    gtk_widget_set_visible(UI("playback_note"), FALSE);
    gtk_label_set_text(GTK_LABEL(UI("playback_note")), "");
}

static void on_playback_read(GObject *o, GAsyncResult *r, gpointer serial) {
    g_autoptr(JSCValue) result = webkit_web_view_evaluate_javascript_finish(WEBKIT_WEB_VIEW(o), r, NULL);
    if (ID(serial) != playback_serial || !g_objects || VIEW(whereabouts.id) != WEBKIT_WEB_VIEW(o) ||
        !gtk_widget_get_mapped(UI("protection")) || !result || !jsc_value_is_string(result)) return;
    g_autofree char *note = jsc_value_to_string(result);
    if (!note || !*note || strlen(note) > 256) return;
    gtk_label_set_text(GTK_LABEL(UI("playback_note")), note);
    gtk_widget_set_visible(UI("playback_note"), TRUE);
}

static void read_playback(GtkWidget *popover, gpointer data) {
    (void)popover; (void)data;
    clear_playback();
    WebKitWebView *v = VIEW(whereabouts.id);
    if (v) webkit_web_view_evaluate_javascript(v, "globalThis.ichorPlayback?.()", -1, PAGE_WORLD, NULL, NULL,
        on_playback_read, DATA(playback_serial));
}

void ic_location(uint32_t id, int32_t loading, int32_t ephemeral) {
    if (id != whereabouts.id) clear_playback();
    whereabouts.id = id;
    whereabouts.loading = loading;
    whereabouts.ephemeral = ephemeral;
    WebKitWebView *v = VIEW(id);
    if (id) { g_clear_pointer(&whereabouts.name, g_free); g_clear_pointer(&whereabouts.icon, g_free); }
    const char *own = whereabouts.name;
    gboolean there = FALSE;
    const char *url = v ? known(v, &there) : NULL;
    g_autoptr(GUri) uri = url ? g_uri_parse(url, G_URI_FLAGS_PARSE_RELAXED | G_URI_FLAGS_ENCODED, NULL) : NULL;
    const char *host = uri ? g_uri_get_host(uri) : NULL;
    gboolean secure = FALSE;
    GTlsCertificateFlags errors = 0;
    GTlsCertificate *cert = NULL;
    // The certificate is that of the page that is there, whatever the view is on its way to.
    if (there && uri && g_strcmp0(g_uri_get_scheme(uri), "https") == 0)
        secure = webkit_web_view_get_tls_info(v, &cert, &errors) && cert && !errors;
    g_autofree char *origin = host && *host ? (g_uri_get_port(uri) < 0 ? g_strdup(host) :
        g_strdup_printf("%s:%d", host, g_uri_get_port(uri))) : g_strdup(v ? url ? "Local page" : "New page" : own ? own : "Search or type an address");
    g_autofree char *caption = ephemeral ? g_strdup_printf("Private   ·   %s", origin) : g_strdup(origin);
    gtk_label_set_text(GTK_LABEL(UI("origin")), caption);
    // Until the page is really there its address is only a wish.
    if (v && !webkit_web_view_is_loading(v)) show_sign(origin, secure);
    gboolean unsafe = v && there && !secure;
    gtk_widget_set_tooltip_text(UI("address"), v ? (secure ? "Secure connection  ·  Edit address  ·  Ctrl+L" :
                                !there ? "On the way  ·  Edit address  ·  Ctrl+L" :
                                "No verified HTTPS connection  ·  Edit address  ·  Ctrl+L") : "Search or enter an address");
    set_icon(UI("connection"), own ? whereabouts.icon : !v ? "search" : secure ? "lock" : !there ? "globe" : "triangle-exclamation-point");
    gtk_widget_set_visible(UI("address"), v != NULL || own || all_in_side());
    gtk_widget_set_visible(UI("page_commands"), v != NULL);
    gtk_widget_set_visible(UI("progress"), v && loading);
    if (v) {
        g_autofree char *value = g_strdup_printf("%.0f%%", webkit_web_view_get_zoom_level(v) * 100);
        gtk_button_set_label(GTK_BUTTON(UI("reset_zoom")), value);
        gtk_progress_bar_set_fraction(GTK_PROGRESS_BAR(UI("progress")), webkit_web_view_get_estimated_load_progress(v));
    }
    ic_shield(id);
    if (unsafe) gtk_widget_add_css_class(UI("address"), "caution");
    else gtk_widget_remove_css_class(UI("address"), "caution");
    gtk_widget_set_sensitive(UI("back"), v && webkit_web_view_can_go_back(v));
    gtk_widget_set_sensitive(UI("forward"), v && webkit_web_view_can_go_forward(v));
    gtk_widget_set_sensitive(UI("reload"), v != NULL);
    set_icon(UI("reload"), loading ? "x" : "rotate-cw");
    gtk_widget_set_tooltip_text(UI("reload"), loading ? "Stop loading" : "Reload  ·  Ctrl+R");
}

// The address of one of Ichor's own pages is just its name.
void ic_own_location(const uint8_t *name, size_t n, const uint8_t *icon, size_t icon_n) {
    g_free(whereabouts.name);
    g_free(whereabouts.icon);
    whereabouts.name = n ? DUP(name, n) : NULL;
    whereabouts.icon = n ? DUP(icon, icon_n) : NULL;
    ic_location(0, 0, 0);
}

// Shows it all again after the bars have moved.
static void relocate(void) {
    if (g_objects) ic_location(whereabouts.id, whereabouts.loading, whereabouts.ephemeral);
}

#include "tabs.h"

void ic_command(uint32_t id, int group, const uint8_t *title, size_t title_n, const uint8_t *symbol,
                size_t symbol_n, const uint8_t *keys, size_t keys_n) {
    g_autofree char *name = DUP(title, title_n), *icon = DUP(symbol, symbol_n), *hint = DUP(keys, keys_n);
    GtkWidget *button = gtk_button_new(), *line = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 11);
    GtkWidget *label = gtk_label_new(name), *shortcut = gtk_label_new(hint);
    gtk_label_set_xalign(GTK_LABEL(label), 0);
    gtk_widget_set_hexpand(label, TRUE);
    gtk_widget_add_css_class(shortcut, "hint");
    gtk_widget_add_css_class(button, "command");
    GtkWidget *image = gtk_image_new();
    set_icon(image, icon);
    gtk_box_append(GTK_BOX(line), image);
    gtk_box_append(GTK_BOX(line), label);
    gtk_box_append(GTK_BOX(line), shortcut);
    gtk_button_set_child(GTK_BUTTON(button), line);
    g_signal_connect(button, "clicked", G_CALLBACK(on_click), DATA(id));
    g_signal_connect_swapped(button, "clicked", G_CALLBACK(gtk_popover_popdown), UI("main_menu"));
    GtkWidget *area = UI(group == 1 ? "page_commands" : group == 2 ? "more_commands" : "common_commands");
    gtk_box_append(GTK_BOX(area), button);
    put(id, button);
}

// The desktop turns a menu away when the key that asked for it is up again before the menu is ready, as happens on a
// busy computer. GTK then takes it for open while nobody can see it, so it is asked for once more.
static gboolean really_open(gpointer button) {
    GtkPopover *hangs = gtk_menu_button_get_popover(button);
    if (hangs && gtk_menu_button_get_active(button) && !gtk_widget_get_mapped(GTK_WIDGET(hangs))) {
        gtk_menu_button_popdown(button);
        gtk_menu_button_popup(button);
    }
    return G_SOURCE_REMOVE;
}

// Opens what hangs from a button, after bringing out the bar the button is in. If it hangs there already, it goes.
void ic_unroll(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    if (!w || !GTK_IS_MENU_BUTTON(w)) return;
    if (gtk_menu_button_get_active(GTK_MENU_BUTTON(w))) { gtk_menu_button_popdown(GTK_MENU_BUTTON(w)); return; }
    // The shortcut that opens a menu came from inside it, so it means "close".
    if (just_shut && just_shut == GTK_WIDGET(gtk_menu_button_get_popover(GTK_MENU_BUTTON(w)))) return;
    call_bar(gtk_widget_is_ancestor(w, UI("side")) ? &side_bar : &top_bar);
    gtk_menu_button_popup(GTK_MENU_BUTTON(w));
    g_idle_add_full(G_PRIORITY_DEFAULT, really_open, g_object_ref(w), g_object_unref);
}

void ic_copy(const uint8_t *s, size_t n) {
    g_autofree char *text = DUP(s, n);
    gdk_clipboard_set_text(gtk_widget_get_clipboard(UI("window")), text);
}

void ic_fullscreen(void) {
    GtkWindow *window = GTK_WINDOW(UI("window"));
    if (gtk_window_is_fullscreen(window)) gtk_window_unfullscreen(window);
    else gtk_window_fullscreen(window);
}

#include "pdf.h"

static gboolean choosing_printer;

static void on_print_failed(WebKitPrintOperation *job, GError *why, gpointer data) {
    (void)job; (void)data;
    g_autofree char *text = g_strdup_printf("Couldn’t print: %s", why->message);
    toast(text);
}

static void on_printer(GObject *dialog, GAsyncResult *r, gpointer view) {
    g_autoptr(WebKitWebView) web = view;
    GtkPrintSetup *how = gtk_print_dialog_setup_finish(GTK_PRINT_DIALOG(dialog), r, NULL);
    choosing_printer = FALSE;
    if (!how) return;
    if (is_pdf(web)) {
        print_pdf(web, GTK_PRINT_DIALOG(dialog), how);
    } else {
        WebKitPrintOperation *job = webkit_print_operation_new(web);
        webkit_print_operation_set_print_settings(job, gtk_print_setup_get_print_settings(how));
        webkit_print_operation_set_page_setup(job, gtk_print_setup_get_page_setup(how));
        g_signal_connect(job, "failed", G_CALLBACK(on_print_failed), NULL);
        g_signal_connect(job, "finished", G_CALLBACK(g_object_unref), NULL);
        webkit_print_operation_print(job);
    }
    gtk_print_setup_unref(how);  // GTK 4.22 has no autoptr cleanup for this type.
}

// WebKit's own window for this would hold up everything else until it is closed.
void ic_print_page(uint32_t id) {
    WebKitWebView *web = VIEW(id);
    if (!web || choosing_printer) return;
    choosing_printer = TRUE;
    g_autoptr(GtkPrintDialog) dialog = gtk_print_dialog_new();
    gtk_print_dialog_setup(dialog, GTK_WINDOW(UI("window")), NULL, on_printer, g_object_ref(web));
}

// A page asks to be printed. Only one that is in front may, and only once for each click or key. WebKit's own window stays
// for these, as only WebKit knows which part of the page is meant.
static gboolean on_print(WebKitWebView *v, WebKitPrintOperation *job, gpointer data) {
    (void)job; (void)data;
    return !gtk_widget_get_mapped(GTK_WIDGET(v)) || choosing_printer || pages_printed++;
}

// A bar of its own, for something in a list. Less than 0 means nobody knows how far it is.
void ic_level(uint32_t id, int32_t thousandths) {
    GtkWidget *w = WIDGET(id);
    if (!w || !GTK_IS_PROGRESS_BAR(w)) return;
    if (thousandths < 0) gtk_progress_bar_pulse(GTK_PROGRESS_BAR(w));
    else gtk_progress_bar_set_fraction(GTK_PROGRESS_BAR(w), MIN(thousandths, 1000) / 1000.0);
}

void ic_progress(int64_t value) {
    gtk_progress_bar_set_fraction(GTK_PROGRESS_BAR(UI("progress")), CLAMP(value, 0, 1000) / 1000.0);
}

void ic_zoom(uint32_t id, int32_t percent) {
    WebKitWebView *v = VIEW(id);
    if (!v) return;
    webkit_web_view_set_zoom_level(v, CLAMP(percent, 30, 500) / 100.0);
}

// Tells the person how big the page is now: in the menu if it is open, or in passing.
void ic_zoomed(int32_t percent) {
    g_autofree char *value = g_strdup_printf("%d%%", percent);
    gtk_button_set_label(GTK_BUTTON(UI("reset_zoom")), value);
    if (!gtk_widget_get_visible(UI("main_menu"))) toast(value);
}
