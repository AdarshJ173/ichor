// GTK owns the adaptive layout. Blood binds its controls and handles input.
static GtkBuilder *frame;
#define UI(name) GTK_WIDGET(gtk_builder_get_object(frame, name))
#define SPLIT ADW_OVERLAY_SPLIT_VIEW(UI("split"))

static void on_click(GtkButton *b, gpointer id);
static void on_text(GtkEditable *e, gpointer id);
static void on_enter(GtkEntry *e, gpointer id);
void ic_css(const uint8_t *s, size_t n);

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
    gtk_button_set_icon_name(GTK_BUTTON(UI("theme")), dark ? "weather-clear-symbolic" : "weather-clear-night-symbolic");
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
}

static void sync_sidebar(AdwOverlaySplitView *s, GParamSpec *pspec, gpointer data) {
    (void)pspec; (void)data;
    gboolean shown = adw_overlay_split_view_get_show_sidebar(s);
    gtk_widget_set_visible(UI("unfold"), !shown);
    gtk_widget_set_visible(UI("plus"), !shown);

}

void ic_sidebar(int32_t show) {
    if (show == 2) {
        if (adw_overlay_split_view_get_collapsed(SPLIT)) adw_overlay_split_view_set_show_sidebar(SPLIT, FALSE);
        return;
    }
    adw_overlay_split_view_set_show_sidebar(SPLIT, show < 0 ? !adw_overlay_split_view_get_show_sidebar(SPLIT) : show);
}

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
    static const uint8_t logo[] = {
#embed "ui/io.github.AdarshJ173.Ichor.svg"
    };
    adw_init();
    frame = gtk_builder_new_from_string((const char *)layout, sizeof layout);
    ic_css(base, sizeof base);
    ic_css(style, sizeof style);
    set_svg(UI("symbol"), logo, sizeof logo);
    AdwStyleManager *m = adw_style_manager_get_default();
    g_signal_connect(m, "notify::dark", G_CALLBACK(sync_theme), NULL);
    sync_theme(m, NULL, NULL);
    g_signal_connect(SPLIT, "notify::show-sidebar", G_CALLBACK(sync_sidebar), NULL);
    sync_sidebar(SPLIT, NULL, NULL);
    g_signal_connect(UI("submit"), "clicked", G_CALLBACK(activate_field), NULL);
    return UI("window");
}

void ic_bind(uint32_t id, const uint8_t *name, size_t n) {
    g_autofree char *s = DUP(name, n);
    GtkWidget *w = UI(s);
    g_return_if_fail(w);
    put(id, w);
    if (GTK_IS_BUTTON(w)) {
        g_signal_connect(w, "clicked", G_CALLBACK(on_click), DATA(id));
        GtkWidget *menu = gtk_widget_get_ancestor(w, GTK_TYPE_POPOVER);
        if (menu && !gtk_widget_is_ancestor(w, UI("page_commands"))) g_signal_connect_swapped(w, "clicked", G_CALLBACK(gtk_popover_popdown), menu);
    }
    if (GTK_IS_ENTRY(w)) {
        g_signal_connect(w, "changed", G_CALLBACK(on_text), DATA(id));
        g_signal_connect(w, "activate", G_CALLBACK(on_enter), DATA(id));
    }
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
    gtk_image_set_from_icon_name(GTK_IMAGE(UI("search_icon")), ephemeral ? "changes-prevent-symbolic" : "system-search-symbolic");
    gtk_widget_set_valign(clamp, home ? GTK_ALIGN_CENTER : GTK_ALIGN_START);
    gtk_widget_set_margin_top(clamp, home ? 0 : 48);
    gtk_widget_set_visible(UI("landscape"), home);
    gtk_widget_set_visible(UI("scrim"), shown && !home);
    gtk_widget_set_visible(clamp, shown);
    sync_sidebar(SPLIT, NULL, NULL);
}

void ic_shield(uint32_t id) {
    WebKitWebView *web = VIEW(id);
    g_autofree char *host = web ? top_host(web) : NULL;
    gtk_widget_set_visible(UI("shield"), host != NULL);
    if (!host) return;
    gboolean paused = g_object_get_data(G_OBJECT(web), "ic-paused") != NULL;
    int64_t count = ic_blocked(id);
    gtk_menu_button_set_icon_name(GTK_MENU_BUTTON(UI("shield")), paused ? "security-low-symbolic" :
                                   count < 0 ? "security-medium-symbolic" : "security-high-symbolic");
    gtk_label_set_text(GTK_LABEL(UI("shield_title")), paused ? "Protection paused" :
                       count < 0 ? "Basic protection" : "Protection on");
    g_autofree char *note = paused ? g_strdup_printf("Blocking is paused on %s in this tab until you leave the site.", host)
        : count < 0 ? g_strdup("Built-in WebKit rules are active. The additional filter lists are unavailable.")
        : g_strdup_printf("EasyList and EasyPrivacy blocked %ld request%s. Built-in WebKit rules are also active.",
                          (long)count, count == 1 ? "" : "s");
    gtk_label_set_text(GTK_LABEL(UI("shield_note")), note);
    gtk_button_set_label(GTK_BUTTON(UI("pause")), paused ? "Resume and reload" : "Pause on this site");
}

void ic_location(uint32_t id, int32_t loading, int32_t ephemeral) {
    WebKitWebView *v = VIEW(id);
    const char *url = v ? webkit_web_view_get_uri(v) : NULL;
    g_autoptr(GUri) uri = url ? g_uri_parse(url, G_URI_FLAGS_PARSE_RELAXED | G_URI_FLAGS_ENCODED, NULL) : NULL;
    const char *host = uri ? g_uri_get_host(uri) : NULL;
    gboolean secure = FALSE;
    GTlsCertificateFlags errors = 0;
    GTlsCertificate *cert = NULL;
    if (v && uri && g_strcmp0(g_uri_get_scheme(uri), "https") == 0)
        secure = webkit_web_view_get_tls_info(v, &cert, &errors) && cert && !errors;
    g_autofree char *origin = host && *host ? (g_uri_get_port(uri) < 0 ? g_strdup(host) :
        g_strdup_printf("%s:%d", host, g_uri_get_port(uri))) : g_strdup(v ? "Local page" : "New tab");
    g_autofree char *caption = ephemeral ? g_strdup_printf("Private   ·   %s", origin) : g_strdup(origin);
    gtk_label_set_text(GTK_LABEL(UI("origin")), caption);
    gtk_widget_set_tooltip_text(UI("address"), v ? (secure ? "Secure connection  ·  Edit address  ·  Ctrl+L" :
                                "No verified HTTPS connection  ·  Edit address  ·  Ctrl+L") : "Search or enter an address");
    gtk_image_set_from_icon_name(GTK_IMAGE(UI("connection")), secure ? "changes-prevent-symbolic" : "dialog-warning-symbolic");
    gtk_widget_set_visible(UI("address"), v != NULL);
    gtk_widget_set_visible(UI("page_commands"), v != NULL);
    gtk_widget_set_visible(UI("progress"), v && loading);
    if (v) {
        g_autofree char *value = g_strdup_printf("%.0f%%", webkit_web_view_get_zoom_level(v) * 100);
        gtk_button_set_label(GTK_BUTTON(UI("reset_zoom")), value);
        gtk_progress_bar_set_fraction(GTK_PROGRESS_BAR(UI("progress")), webkit_web_view_get_estimated_load_progress(v));
    }
    ic_shield(id);
    if (secure) gtk_widget_remove_css_class(UI("address"), "caution");
    else gtk_widget_add_css_class(UI("address"), "caution");
    gtk_widget_set_sensitive(UI("back"), v && webkit_web_view_can_go_back(v));
    gtk_widget_set_sensitive(UI("forward"), v && webkit_web_view_can_go_forward(v));
    gtk_widget_set_sensitive(UI("reload"), v != NULL);
    gtk_button_set_icon_name(GTK_BUTTON(UI("reload")), loading ? "process-stop-symbolic" : "view-refresh-symbolic");
    gtk_widget_set_tooltip_text(UI("reload"), loading ? "Stop loading" : "Reload  ·  Ctrl+R");
}

static void middle_click(GtkGestureClick *press, gint count, double x, double y, gpointer id) {
    (void)press; (void)count; (void)x; (void)y;
    push(EV_CLICK, ID(id), 0, 0, NULL);
}

#include "tabs.h"

void ic_tab_controls(uint32_t row, uint32_t close, uint32_t line, uint32_t label, uint32_t view, const uint8_t *url, size_t n) {
    GtkWidget *w = WIDGET(row), *shut = WIDGET(close);
    if (!w || !GTK_IS_BUTTON(shut)) return;
    g_autofree char *address = DUP(url, n);
    setup_row(w, WIDGET(line), WIDGET(label), shut, view, address);
    gtk_button_set_icon_name(GTK_BUTTON(shut), "window-close-symbolic");
    gtk_widget_set_tooltip_text(shut, "Close tab  ·  Ctrl+W");
    GtkGesture *g = gtk_gesture_click_new();
    gtk_gesture_single_set_button(GTK_GESTURE_SINGLE(g), GDK_BUTTON_MIDDLE);
    g_signal_connect(g, "pressed", G_CALLBACK(middle_click), DATA(close));
    gtk_widget_add_controller(w, GTK_EVENT_CONTROLLER(g));
}

void ic_command(uint32_t id, int group, const uint8_t *title, size_t title_n, const uint8_t *symbol,
                size_t symbol_n, const uint8_t *keys, size_t keys_n) {
    g_autofree char *name = DUP(title, title_n), *icon = DUP(symbol, symbol_n), *hint = DUP(keys, keys_n);
    GtkWidget *button = gtk_button_new(), *line = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 11);
    GtkWidget *label = gtk_label_new(name), *shortcut = gtk_label_new(hint);
    gtk_label_set_xalign(GTK_LABEL(label), 0);
    gtk_widget_set_hexpand(label, TRUE);
    gtk_widget_add_css_class(shortcut, "hint");
    gtk_widget_add_css_class(button, "command");
    gtk_box_append(GTK_BOX(line), gtk_image_new_from_icon_name(icon));
    gtk_box_append(GTK_BOX(line), label);
    gtk_box_append(GTK_BOX(line), shortcut);
    gtk_button_set_child(GTK_BUTTON(button), line);
    g_signal_connect(button, "clicked", G_CALLBACK(on_click), DATA(id));
    g_signal_connect_swapped(button, "clicked", G_CALLBACK(gtk_popover_popdown), UI("main_menu"));
    GtkWidget *area = UI(group == 1 ? "page_commands" : group == 2 ? "more_commands" : "common_commands");
    gtk_box_append(GTK_BOX(area), button);
    put(id, button);
}

void ic_menu(void) { gtk_menu_button_popup(GTK_MENU_BUTTON(UI("menu"))); }

void ic_copy(const uint8_t *s, size_t n) {
    g_autofree char *text = DUP(s, n);
    gdk_clipboard_set_text(gtk_widget_get_clipboard(UI("window")), text);
}

void ic_fullscreen(void) {
    GtkWindow *window = GTK_WINDOW(UI("window"));
    if (gtk_window_is_fullscreen(window)) gtk_window_unfullscreen(window);
    else gtk_window_fullscreen(window);
}

void ic_print_page(uint32_t id) {
    WebKitWebView *web = VIEW(id);
    if (!web) return;
    g_autoptr(WebKitPrintOperation) job = webkit_print_operation_new(web);
    webkit_print_operation_run_dialog(job, GTK_WINDOW(UI("window")));
}

void ic_progress(int64_t value) {
    gtk_progress_bar_set_fraction(GTK_PROGRESS_BAR(UI("progress")), CLAMP(value, 0, 1000) / 1000.0);
}

void ic_zoom(uint32_t id, int32_t percent) {
    WebKitWebView *v = VIEW(id);
    if (!v) return;
    percent = CLAMP(percent, 30, 500);
    webkit_web_view_set_zoom_level(v, percent / 100.0);
    g_autofree char *value = g_strdup_printf("%d%%", percent);
    gtk_button_set_label(GTK_BUTTON(UI("reset_zoom")), value);
    if (!gtk_widget_get_visible(UI("main_menu"))) toast(value);
}
