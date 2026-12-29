// Icons come from WebKit's own session. A restored tab never fetches a site just for its icon.
static GHashTable *tab_icons;  // view id -> the box that shows its site's icon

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

static void show_paintable(GtkWidget *box, GdkPaintable *icon) {
    GtkWidget *image = gtk_widget_get_last_child(box);
    gtk_image_set_from_paintable(GTK_IMAGE(image), icon);
    gtk_widget_set_visible(image, icon != NULL);
    gtk_widget_set_visible(gtk_widget_get_first_child(box), icon == NULL);
}

static void show_icon(GtkWidget *box, GdkTexture *icon) { show_paintable(box, icon ? GDK_PAINTABLE(icon) : NULL); }

// Pins and favorites keep a copy of their icon, so they look right while they sleep and after a restart.
static char *icon_file(const char *url) {
    g_autofree char *hash = g_compute_checksum_for_string(G_CHECKSUM_SHA256, url, -1);
    g_autofree char *name = g_strconcat(hash, ".png", NULL);
    return g_build_filename(cache_dir, "icons", name, NULL);
}

static void keep_icon(GtkWidget *box, GdkTexture *icon) {
    const char *file = g_object_get_data(G_OBJECT(box), "ic-file");
    if (!file || gdk_texture_get_width(icon) > 512 || gdk_texture_get_height(icon) > 512) return;
    // Some sites redraw their icon every second. Once per minute is plenty.
    gint64 now = g_get_monotonic_time() / G_USEC_PER_SEC, last = GPOINTER_TO_SIZE(g_object_get_data(G_OBJECT(box), "ic-kept"));
    if (last && now - last < 60) return;
    g_object_set_data(G_OBJECT(box), "ic-kept", GSIZE_TO_POINTER((gsize)now));
    g_autofree char *dir = g_path_get_dirname(file);
    if (!g_mkdir_with_parents(dir, 0700)) gdk_texture_save_to_png(icon, file);
}

static void update_tab_icon(WebKitWebView *web, GParamSpec *spec, GtkWidget *box) {
    (void)spec;
    GdkTexture *icon = webkit_web_view_get_favicon(web);
    if (icon) { show_icon(box, icon); keep_icon(box, icon); return; }
    // Between two pages there is no icon for a moment. A pin keeps showing its own.
    if (g_object_get_data(G_OBJECT(box), "ic-file") && gtk_widget_get_visible(gtk_widget_get_last_child(box))) return;
    fallback_icon(box, webkit_web_view_get_uri(web));
    show_icon(box, NULL);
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

static void found_icon(GObject *db, GAsyncResult *result, gpointer data) {
    g_autoptr(GtkWidget) box = data;
    g_autoptr(GdkTexture) icon = webkit_favicon_database_get_favicon_finish(WEBKIT_FAVICON_DATABASE(db), result, NULL);
    if (icon && !gtk_widget_get_visible(gtk_widget_get_last_child(box))) show_icon(box, icon);
}

// The icon of a tab: what its view shows, or for a sleeping one what this computer already has.
void ic_site_icon(uint32_t id, uint32_t view, const uint8_t *url, size_t n, const uint8_t *home, size_t home_n) {
    g_autofree char *address = DUP(url, n), *keep = home_n ? DUP(home, home_n) : NULL;
    if (!tab_icons) tab_icons = g_hash_table_new(NULL, NULL);
    GtkWidget *box = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0);
    GtkWidget *initial = gtk_label_new(NULL), *image = gtk_image_new();
    gtk_widget_add_css_class(box, "site-icon");
    gtk_widget_set_valign(box, GTK_ALIGN_CENTER);
    gtk_widget_set_halign(box, GTK_ALIGN_CENTER);
    gtk_image_set_pixel_size(GTK_IMAGE(image), 16);
    gtk_box_append(GTK_BOX(box), initial);
    gtk_box_append(GTK_BOX(box), image);
    fallback_icon(box, address);
    show_icon(box, NULL);
    put(id, box);
    g_hash_table_insert(tab_icons, DATA(view), box);
    g_object_weak_ref(G_OBJECT(box), forget_icon, DATA(view));
    if (keep) g_object_set_data_full(G_OBJECT(box), "ic-file", icon_file(keep), g_free);
    WebKitWebView *web = VIEW(view);
    if (web) {
        connect_tab_icon(web, view);
        update_tab_icon(web, NULL, box);
        return;
    }
    g_autoptr(GdkTexture) kept = keep ? gdk_texture_new_from_filename(g_object_get_data(G_OBJECT(box), "ic-file"), NULL) : NULL;
    if (kept) { show_icon(box, kept); return; }
    if (!regular || !(g_str_has_prefix(address, "https://") || g_str_has_prefix(address, "http://"))) return;
    WebKitWebsiteDataManager *data = webkit_network_session_get_website_data_manager(regular);
    webkit_favicon_database_get_favicon(webkit_website_data_manager_get_favicon_database(data), address, NULL,
                                        found_icon, g_object_ref(box));
}

// Lines of a list are used again for other pages, so an icon only counts while its page is still the wanted one.
typedef struct { GtkImage *image; char *url; } IconWish;

static void found_page_icon(GObject *db, GAsyncResult *result, gpointer data) {
    IconWish *wish = data;
    g_autoptr(GdkTexture) icon = webkit_favicon_database_get_favicon_finish(WEBKIT_FAVICON_DATABASE(db), result, NULL);
    if (icon && !g_strcmp0(g_object_get_data(G_OBJECT(wish->image), "ic-wants"), wish->url))
        gtk_image_set_from_paintable(wish->image, GDK_PAINTABLE(icon));
    g_object_unref(wish->image);
    g_free(wish->url);
    g_free(wish);
}

// The icon this computer has of a page, for an image that shows something else until it is found.
void ic_page_icon(uint32_t id, const uint8_t *url, size_t n) {
    GtkWidget *image = WIDGET(id);
    if (!image || !GTK_IS_IMAGE(image) || !regular || !n) return;
    IconWish *wish = g_new(IconWish, 1);
    *wish = (IconWish){ g_object_ref(GTK_IMAGE(image)), DUP(url, n) };
    g_object_set_data_full(G_OBJECT(image), "ic-wants", g_strdup(wish->url), g_free);
    WebKitWebsiteDataManager *data = webkit_network_session_get_website_data_manager(regular);
    webkit_favicon_database_get_favicon(webkit_website_data_manager_get_favicon_database(data), wish->url, NULL,
                                        found_page_icon, wish);
}

// A tab that shows one of Ichor's own pages gets one of its icons.
void ic_own_icon(uint32_t id, const uint8_t *name, size_t n) {
    GtkWidget *box = WIDGET(id);
    g_autofree char *s = DUP(name, n);
    GdkPaintable *icon = icon_named(s);
    if (box && icon) show_paintable(box, icon);
}

// Defer until the row has an allocation, including after restoration of a long list.
static gboolean scroll_row(GtkWidget *row, GdkFrameClock *clock, gpointer data) {
    (void)clock; (void)data;
    GtkWidget *port = gtk_widget_get_ancestor(row, GTK_TYPE_VIEWPORT);
    if (!port || !gtk_widget_has_css_class(row, "on") || !gtk_widget_get_mapped(row)) return G_SOURCE_REMOVE;
    if (gtk_widget_get_height(row) <= 0) return G_SOURCE_CONTINUE;
    gtk_viewport_scroll_to(GTK_VIEWPORT(port), row, NULL);
    return G_SOURCE_REMOVE;
}

// Scrolls to the row, tile or dot that is on.
void ic_reveal_row(uint32_t id) {
    GtkWidget *row = WIDGET(id);
    if (row) gtk_widget_add_tick_callback(row, scroll_row, NULL, NULL);
}

// Back to the start of a list, however far it was scrolled.
void ic_to_top(uint32_t id) {
    GtkWidget *list = WIDGET(id), *scroller = list ? gtk_widget_get_ancestor(list, GTK_TYPE_SCROLLED_WINDOW) : NULL;
    if (!scroller) return;
    // A wheel that was still gliding when the list closed would glide on when it opens. This stops it.
    gtk_scrolled_window_set_kinetic_scrolling(GTK_SCROLLED_WINDOW(scroller), FALSE);
    gtk_scrolled_window_set_kinetic_scrolling(GTK_SCROLLED_WINDOW(scroller), TRUE);
    gtk_adjustment_set_value(gtk_scrolled_window_get_vadjustment(GTK_SCROLLED_WINDOW(scroller)), 0);
}
