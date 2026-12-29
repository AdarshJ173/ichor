// The overlay uses the same controls and rows as the docked sidebar.
// It never changes the website's viewport when summoned by a hover.
static guint rail_mode, rail_delay;
static gboolean allow_reveal = TRUE, peeking, opening;
static gboolean compact_rail(void) { return rail_mode == 1; }
int32_t ic_rail_visible(void) { return adw_overlay_split_view_get_show_sidebar(SPLIT); }
int32_t ic_narrow(void) { return adw_window_get_current_breakpoint(ADW_WINDOW(UI("window"))) != NULL; }

static void cancel_peek(void) {
    if (rail_delay) { g_source_remove(rail_delay); rail_delay = 0; }
}

static void sync_sidebar(AdwOverlaySplitView *s, GParamSpec *pspec, gpointer data) {
    (void)pspec; (void)data;
    gboolean shown = adw_overlay_split_view_get_show_sidebar(s);
    if (!shown) peeking = FALSE;
    gboolean folded = !shown || adw_overlay_split_view_get_collapsed(s);
    gtk_widget_set_visible(UI("unfold"), folded);
    gtk_widget_set_visible(UI("plus"), folded);
}

static void sync_row_width(GtkWidget *row) {
    GtkWidget *label = g_object_get_data(G_OBJECT(row), "ic-label");
    GtkWidget *close = g_object_get_data(G_OBJECT(row), "ic-close");
    if (label) gtk_widget_set_visible(label, !compact_rail());
    if (close) gtk_widget_set_visible(close, !compact_rail());
    GtkWidget *line = gtk_button_get_child(GTK_BUTTON(row));
    if (line) gtk_widget_set_halign(line, compact_rail() ? GTK_ALIGN_CENTER : GTK_ALIGN_FILL);
}

static void rail_layout(void) {
    cancel_peek();
    peeking = FALSE;
    gboolean mini = compact_rail();
    gboolean overlay = rail_mode == 2 || (ic_narrow() && !mini);
    if (mini) gtk_widget_add_css_class(UI("side"), "compact");
    else gtk_widget_remove_css_class(UI("side"), "compact");
    const char *labels[] = {"symbol", "brand_name", "new_label", "new_keys", "foot_spacer"};
    for (guint i = 0; i < G_N_ELEMENTS(labels); i++) gtk_widget_set_visible(UI(labels[i]), !mini);
    gtk_widget_set_halign(UI("brand_line"), mini ? GTK_ALIGN_CENTER : GTK_ALIGN_FILL);
    gtk_widget_set_halign(gtk_button_get_child(GTK_BUTTON(UI("new_tab"))), mini ? GTK_ALIGN_CENTER : GTK_ALIGN_FILL);
    gtk_orientable_set_orientation(GTK_ORIENTABLE(UI("foot")), mini ? GTK_ORIENTATION_VERTICAL : GTK_ORIENTATION_HORIZONTAL);
    gtk_button_set_icon_name(GTK_BUTTON(UI("fold")), mini ? "view-conceal-symbolic" : "sidebar-show-symbolic");
    gtk_widget_set_tooltip_text(UI("fold"), mini || overlay ? "Hide tabs  ·  Ctrl+S" : "Compact tabs  ·  Ctrl+Shift+S");
    adw_overlay_split_view_set_min_sidebar_width(SPLIT, mini ? 56 : 200);
    adw_overlay_split_view_set_max_sidebar_width(SPLIT, mini ? 56 : 240);
    for (GtkWidget *row = gtk_widget_get_first_child(UI("tabs")); row; row = gtk_widget_get_next_sibling(row))
        sync_row_width(row);
    adw_overlay_split_view_set_collapsed(SPLIT, overlay);
    adw_overlay_split_view_set_show_sidebar(SPLIT, !overlay);
    sync_sidebar(SPLIT, NULL, NULL);
}

void ic_rail(uint32_t mode, int32_t reveal) {
    rail_mode = MIN(mode, 2);
    allow_reveal = reveal;
    rail_layout();
}

void ic_sidebar(int32_t show) {
    cancel_peek();
    peeking = FALSE;
    if (show == 2) {
        if (adw_overlay_split_view_get_collapsed(SPLIT)) adw_overlay_split_view_set_show_sidebar(SPLIT, FALSE);
        return;
    }
    adw_overlay_split_view_set_show_sidebar(SPLIT, show < 0 ? !ic_rail_visible() : show);
}

static gboolean delayed_rail(gpointer data) {
    (void)data;
    rail_delay = 0;
    if (adw_window_get_visible_dialog(ADW_WINDOW(UI("window"))) ||
        !adw_overlay_split_view_get_collapsed(SPLIT) || !allow_reveal) return G_SOURCE_REMOVE;
    if (opening && !ic_rail_visible()) {
        peeking = TRUE;
        adw_overlay_split_view_set_show_sidebar(SPLIT, TRUE);
    } else if (!opening && peeking) {
        adw_overlay_split_view_set_show_sidebar(SPLIT, FALSE);
        peeking = FALSE;
    }
    return G_SOURCE_REMOVE;
}

static void delay_rail(gboolean open) {
    if (rail_delay && opening == open) return;
    cancel_peek();
    opening = open;
    rail_delay = g_timeout_add(open ? 125 : 195, delayed_rail, NULL);
}

static void rail_motion(GtkEventControllerMotion *motion, double x, double y, gpointer data) {
    (void)motion; (void)y; (void)data;
    if (!allow_reveal || !adw_overlay_split_view_get_collapsed(SPLIT)) return;
    if (!ic_rail_visible() && x <= 5) delay_rail(TRUE);
    else if (peeking && x > MAX(200, gtk_widget_get_width(UI("side"))) + 5) delay_rail(FALSE);
    else cancel_peek();
}

static void rail_leave(GtkEventControllerMotion *motion, gpointer data) {
    (void)motion; (void)data;
    cancel_peek();
    if (peeking) delay_rail(FALSE);
}

static void breakpoint_changed(AdwWindow *window, GParamSpec *spec, gpointer data) {
    (void)window; (void)spec; (void)data;
    rail_layout();
}

static void setup_sidebar(void) {
    g_signal_connect(SPLIT, "notify::show-sidebar", G_CALLBACK(sync_sidebar), NULL);
    g_signal_connect(UI("window"), "notify::current-breakpoint", G_CALLBACK(breakpoint_changed), NULL);
    GtkEventController *motion = gtk_event_controller_motion_new();
    gtk_event_controller_set_propagation_phase(motion, GTK_PHASE_CAPTURE);
    g_signal_connect(motion, "motion", G_CALLBACK(rail_motion), NULL);
    g_signal_connect(motion, "enter", G_CALLBACK(rail_motion), NULL);
    g_signal_connect(motion, "leave", G_CALLBACK(rail_leave), NULL);
    gtk_widget_add_controller(UI("window"), motion);
}
