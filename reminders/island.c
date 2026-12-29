// A short-lived, non-focusable reminder. On GNOME, Xwayland gives this
// transient surface an exact position without modifying the user's shell.
#include <gtk/gtk.h>
#include <stdio.h>
#include <math.h>
#include <sys/prctl.h>
#include <signal.h>

static const char css[] =
    "window { background: transparent; }"
    "#pill { background: #171819; border-radius: 31px; padding: 9px 12px 9px 15px;"
    " border: 1px solid rgba(255,255,255,.13); box-shadow: 0 5px 12px rgba(0,0,0,.24); }"
    "#task { color: #faf9f7; font-size: 14px; font-weight: 600; }"
    "#when { color: #c5c3bf; font-size: 11.5px; font-weight: 500; }"
    "button { border: none; background: #303133; border-radius: 18px; padding: 0 13px; min-height: 32px;"
    " min-width: 0; box-shadow: none; text-shadow: none; color: #eee; font-size: 12px; font-weight: 600; }"
    "button:hover { background: #494a4d; }"
    "button#done { background: #ffb48d; color: #30211a; }"
    "button#done:hover { background: #ffcfb6; }"
    "button#close { padding: 0; min-width: 27px; color: #b8b9ba; background: transparent; font-size: 18px; }"
    "button#close:hover { color: white; }";

static guint timeout;
static const char *answer = "dismiss";
static gint64 start;
static gboolean fade;
static GtkWidget *window;

static void finish(GtkButton *button, gpointer data) {
    (void)button;
    answer = data;
    gtk_main_quit();
}

static gboolean expire(gpointer data) {
    (void)data;
    timeout = 0;
    gtk_main_quit();
    return G_SOURCE_REMOVE;
}

static gboolean hover(GtkWidget *widget, GdkEventCrossing *event, gpointer data) {
    (void)widget; (void)data;
    if (event->detail == GDK_NOTIFY_INFERIOR) return FALSE;
    g_clear_handle_id(&timeout, g_source_remove);
    if (event->type == GDK_LEAVE_NOTIFY) timeout = g_timeout_add_seconds(8, expire, NULL);
    return FALSE;
}

static void button(GtkWidget *box, const char *text, const char *name, const char *help) {
    GtkWidget *b = gtk_button_new_with_label(text);
    gtk_widget_set_name(b, name);
    gtk_widget_set_tooltip_text(b, help);
    gtk_widget_set_valign(b, GTK_ALIGN_CENTER);
    gtk_widget_set_can_focus(b, FALSE);
    g_signal_connect(b, "clicked", G_CALLBACK(finish), (gpointer)name);
    gtk_box_pack_start(GTK_BOX(box), b, FALSE, FALSE, 0);
}

static gboolean bell(GtkWidget *w, cairo_t *c, gpointer data) {
    (void)data;
    cairo_translate(c, gtk_widget_get_allocated_width(w) / 2., gtk_widget_get_allocated_height(w) / 2.);
    cairo_set_source_rgb(c, .26, .208, .184);
    cairo_arc(c, 0, 0, 18, 0, 2 * G_PI);
    cairo_fill(c);
    cairo_set_source_rgb(c, 1, .706, .55);
    cairo_set_line_width(c, 1.65);
    cairo_set_line_cap(c, CAIRO_LINE_CAP_ROUND);
    cairo_set_line_join(c, CAIRO_LINE_JOIN_ROUND);
    cairo_move_to(c, -6.7, 4);
    cairo_curve_to(c, -3.8, 1, -7, -7, 0, -7);
    cairo_curve_to(c, 7, -7, 3.8, 1, 6.7, 4);
    cairo_close_path(c);
    cairo_move_to(c, -1.65, 7);
    cairo_curve_to(c, -.8, 8.2, .8, 8.2, 1.65, 7);
    cairo_stroke(c);
    return FALSE;
}

static gboolean appear(gpointer data) {
    (void)data;
    double p = MIN(1., (g_get_monotonic_time() - start) / 180000.);
    gtk_widget_set_opacity(window, 1 - (1-p)*(1-p));
    return p < 1;
}

int main(void) {
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() == 1 || !g_getenv("DISPLAY")) return 1;
    char clock[128] = {0}, task[4096] = {0};
    if (!fgets(clock, sizeof clock, stdin) || !fgets(task, sizeof task, stdin)) return 1;
    g_strchomp(task);
    g_strchomp(clock);
    if (!g_utf8_validate(task, -1, NULL) || !g_utf8_validate(clock, -1, NULL)) return 1;
    g_setenv("GDK_BACKEND", "x11", TRUE);
    gdk_set_allowed_backends("x11");
    if (!gtk_init_check(NULL, NULL)) return 1;
    GdkDisplay *display = gdk_display_get_default();
    GdkMonitor *monitor = gdk_display_get_primary_monitor(display);
    if (!monitor) monitor = gdk_display_get_monitor(display, 0);
    if (!monitor) return 1;
    GdkRectangle screen;
    gdk_monitor_get_workarea(monitor, &screen);
    if (screen.width < 450) return 1;
    window = gtk_window_new(GTK_WINDOW_POPUP);
    gtk_window_set_title(GTK_WINDOW(window), "Ichor reminder");
    gtk_window_set_type_hint(GTK_WINDOW(window), GDK_WINDOW_TYPE_HINT_NOTIFICATION);
    gtk_window_set_accept_focus(GTK_WINDOW(window), FALSE);
    gtk_window_set_skip_taskbar_hint(GTK_WINDOW(window), TRUE);
    gtk_window_set_skip_pager_hint(GTK_WINDOW(window), TRUE);
    gtk_window_set_keep_above(GTK_WINDOW(window), TRUE);
    gtk_window_set_decorated(GTK_WINDOW(window), FALSE);
    gtk_widget_set_app_paintable(window, TRUE);
    GdkScreen *gdk = gtk_widget_get_screen(window);
    GdkVisual *visual = gdk_screen_get_rgba_visual(gdk);
    if (visual) gtk_widget_set_visual(window, visual);
    GtkCssProvider *style = gtk_css_provider_new();
    gtk_css_provider_load_from_data(style, css, -1, NULL);
    gtk_style_context_add_provider_for_screen(gdk, GTK_STYLE_PROVIDER(style), GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
    GtkWidget *outer = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0);
    gtk_container_set_border_width(GTK_CONTAINER(outer), 16);
    gtk_container_add(GTK_CONTAINER(window), outer);
    GtkWidget *pill = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 7);
    gtk_widget_set_name(pill, "pill");
    gtk_box_pack_start(GTK_BOX(outer), pill, TRUE, TRUE, 0);
    GtkWidget *icon = gtk_drawing_area_new();
    gtk_widget_set_size_request(icon, 36, 38);
    g_signal_connect(icon, "draw", G_CALLBACK(bell), NULL);
    gtk_box_pack_start(GTK_BOX(pill), icon, FALSE, FALSE, 0);
    GtkWidget *words = gtk_box_new(GTK_ORIENTATION_VERTICAL, 1);
    gtk_widget_set_valign(words, GTK_ALIGN_CENTER);
    gtk_widget_set_margin_start(words, 4);
    gtk_widget_set_margin_end(words, 9);
    gtk_box_pack_start(GTK_BOX(pill), words, TRUE, TRUE, 0);
    GtkWidget *title = gtk_label_new(task);
    gtk_widget_set_name(title, "task");
    gtk_label_set_ellipsize(GTK_LABEL(title), PANGO_ELLIPSIZE_END);
    gtk_label_set_max_width_chars(GTK_LABEL(title), 38);
    gtk_label_set_xalign(GTK_LABEL(title), 0);
    gtk_box_pack_start(GTK_BOX(words), title, FALSE, FALSE, 0);
    GtkWidget *when = gtk_label_new(clock);
    gtk_widget_set_name(when, "when");
    gtk_label_set_xalign(GTK_LABEL(when), 0);
    gtk_box_pack_start(GTK_BOX(words), when, FALSE, FALSE, 0);
    button(pill, "10 min", "snooze", "Remind me again in 10 minutes");
    button(pill, "Done", "done", "Complete task");
    button(pill, "×", "close", "Dismiss reminder");
    gtk_widget_add_events(window, GDK_ENTER_NOTIFY_MASK | GDK_LEAVE_NOTIFY_MASK);
    g_signal_connect(window, "enter-notify-event", G_CALLBACK(hover), NULL);
    g_signal_connect(window, "leave-notify-event", G_CALLBACK(hover), NULL);
    gtk_widget_show_all(outer);
    GtkRequisition min, natural;
    gtk_widget_get_preferred_size(outer, &min, &natural);
    int width = CLAMP(natural.width, 440, MIN(628, screen.width - 8));
    gtk_window_set_default_size(GTK_WINDOW(window), width, natural.height);
    gtk_window_move(GTK_WINDOW(window), screen.x + (screen.width - width) / 2, screen.y + 3);
    g_object_get(gtk_settings_get_default(), "gtk-enable-animations", &fade, NULL);
    if (fade) gtk_widget_set_opacity(window, 0);
    gtk_widget_show(window);
    start = g_get_monotonic_time();
    if (fade) g_timeout_add(16, appear, NULL);
    timeout = g_timeout_add_seconds(16, expire, NULL);
    gtk_main();
    puts(answer);
    return 0;
}
