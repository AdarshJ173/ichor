// Icons come from WebKit's own session. A restored tab never fetches a site just for its icon.
static GHashTable *tab_icons;

static void fallback_icon(GtkWidget *box, const char *url) {
    GtkWidget *initial = gtk_widget_get_first_child(box);
    g_autoptr(GUri) parsed = url ? g_uri_parse(url, G_URI_FLAGS_ENCODED | G_URI_FLAGS_PARSE_RELAXED, NULL) : NULL;
    const char *host = parsed ? g_uri_get_host(parsed) : NULL;
    if (host && g_str_has_prefix(host, "www.")) host += 4;
    gunichar first = host && *host ? g_unichar_toupper(g_utf8_get_char(host)) : 0;
    char text[8] = {0};
    g_unichar_to_utf8(g_unichar_isalnum(first) ? first : 0x25CB, text);
    gtk_label_set_text(GTK_LABEL(initial), text);
}

static void update_tab_icon(WebKitWebView *web, GParamSpec *spec, GtkWidget *box) {
    (void)spec;
    GdkTexture *icon = webkit_web_view_get_favicon(web);
    GtkWidget *image = gtk_widget_get_last_child(box);
    if (!icon) fallback_icon(box, webkit_web_view_get_uri(web));
    gtk_image_set_from_paintable(GTK_IMAGE(image), icon ? GDK_PAINTABLE(icon) : NULL);
    gtk_widget_set_visible(image, icon != NULL);
    gtk_widget_set_visible(gtk_widget_get_first_child(box), icon == NULL);
}

static void connect_tab_icon(WebKitWebView *web, uint32_t id) {
    GtkWidget *box = tab_icons ? g_hash_table_lookup(tab_icons, DATA(id)) : NULL;
    if (!box) return;
    g_signal_connect_object(web, "notify::favicon", G_CALLBACK(update_tab_icon), box, 0);
    g_signal_connect_object(web, "notify::uri", G_CALLBACK(update_tab_icon), box, 0);
}

static void forget_icon(gpointer id, GObject *box) {
    if (g_hash_table_lookup(tab_icons, id) == box) g_hash_table_remove(tab_icons, id);
}

static void setup_row(GtkWidget *row, GtkWidget *line, GtkWidget *label, GtkWidget *shut,
                      uint32_t view, const char *address) {
    if (!GTK_IS_BOX(line) || !label) return;
    if (!tab_icons) tab_icons = g_hash_table_new(NULL, NULL);
    GtkWidget *box = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0);
    GtkWidget *initial = gtk_label_new(NULL), *image = gtk_image_new();
    gtk_widget_add_css_class(box, "site-icon");
    gtk_widget_set_valign(box, GTK_ALIGN_CENTER);
    gtk_widget_set_halign(box, GTK_ALIGN_CENTER);
    gtk_widget_set_visible(image, FALSE);
    gtk_image_set_pixel_size(GTK_IMAGE(image), 16);
    gtk_box_append(GTK_BOX(box), initial);
    gtk_box_append(GTK_BOX(box), image);
    fallback_icon(box, address);
    gtk_box_append(GTK_BOX(line), box);
    g_hash_table_insert(tab_icons, DATA(view), box);
    g_object_weak_ref(G_OBJECT(box), forget_icon, DATA(view));
    g_object_set_data(G_OBJECT(row), "ic-label", label);
    g_object_set_data(G_OBJECT(row), "ic-close", shut);
    sync_row_width(row);
}

// Defer until the row has an allocation, including after restoration of a long list.
static gboolean scroll_row(GtkWidget *row, GdkFrameClock *clock, gpointer data) {
    (void)clock; (void)data;
    if (!gtk_widget_has_css_class(row, "on")) return G_SOURCE_REMOVE;
    graphene_rect_t bounds;
    if (!gtk_widget_compute_bounds(row, UI("tabs"), &bounds) || bounds.size.height <= 0) return G_SOURCE_CONTINUE;
    GtkAdjustment *v = gtk_scrolled_window_get_vadjustment(GTK_SCROLLED_WINDOW(UI("tab_scroller")));
    gtk_adjustment_clamp_page(v, bounds.origin.y, bounds.origin.y + bounds.size.height + 5);
    return G_SOURCE_REMOVE;
}

void ic_reveal_row(uint32_t id) {
    GtkWidget *row = WIDGET(id);
    if (row) gtk_widget_add_tick_callback(row, scroll_row, NULL, NULL);
}
