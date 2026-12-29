// Lucide icons (ISC, see icons/LICENSE), one per line: name, tab, shapes. GTK draws them in the text color.
static const char icon_lines[] = {
#embed "icons/lucide.txt" suffix(,)
    0
};

static GdkPaintable *icon_named(const char *name) {
    static GHashTable *made;
    if (!made) made = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_object_unref);
    GdkPaintable *known = g_hash_table_lookup(made, name);
    size_t n = strlen(name);
    if (known || !n) return known;
    for (const char *line = icon_lines; *line;) {
        const char *end = strchrnul(line, '\n');
        if (!strncmp(line, name, n) && line[n] == '\t') {
            const char *shapes = line + n + 1;
            g_autofree char *text = g_strdup_printf(
                "<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' "
                "stroke='url(#gpa:foreground)' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>%.*s</svg>",
                (int)(end - shapes), shapes);
            g_autoptr(GBytes) bytes = g_bytes_new(text, strlen(text));
            known = GDK_PAINTABLE(gtk_svg_new_from_bytes(bytes));
            g_hash_table_insert(made, g_strdup(name), known);
            return known;
        }
        line = *end ? end + 1 : end;
    }
    return NULL;
}

// Shows one of our icons in an image or on a button. An unknown name leaves the widget as it is.
static void set_icon(GtkWidget *w, const char *name) {
    GdkPaintable *icon = icon_named(name);
    if (!icon) return;
    if (GTK_IS_IMAGE(w)) { gtk_image_set_from_paintable(GTK_IMAGE(w), icon); return; }
    GtkWidget *image = GTK_IS_BUTTON(w) ? gtk_button_get_child(GTK_BUTTON(w)) :
                       GTK_IS_MENU_BUTTON(w) ? gtk_menu_button_get_child(GTK_MENU_BUTTON(w)) : NULL;
    if (GTK_IS_IMAGE(image)) { gtk_image_set_from_paintable(GTK_IMAGE(image), icon); return; }
    image = gtk_image_new_from_paintable(icon);
    if (GTK_IS_BUTTON(w)) gtk_button_set_child(GTK_BUTTON(w), image);
    else if (GTK_IS_MENU_BUTTON(w)) gtk_menu_button_set_child(GTK_MENU_BUTTON(w), image);
}

void ic_icon(uint32_t id, const uint8_t *name, size_t n) {
    GtkWidget *w = WIDGET(id);
    g_autofree char *s = DUP(name, n);
    if (!w) return;
    g_object_set_data(G_OBJECT(w), "ic-wants", NULL);
    set_icon(w, s);
}

// Interface files ask for one of ours as icon-name "ic-something".
static void use_icons(GtkBuilder *b) {
    GSList *all = gtk_builder_get_objects(b);
    for (GSList *l = all; l; l = l->next) {
        const char *name = GTK_IS_IMAGE(l->data) ? gtk_image_get_icon_name(l->data) :
                           GTK_IS_BUTTON(l->data) ? gtk_button_get_icon_name(l->data) :
                           GTK_IS_MENU_BUTTON(l->data) ? gtk_menu_button_get_icon_name(l->data) : NULL;
        if (name && g_str_has_prefix(name, "ic-")) {
            g_autofree char *ours = g_strdup(name + 3);
            set_icon(l->data, ours);
        }
    }
    g_slist_free(all);
}
