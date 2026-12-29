// Settings are built on first use, with the current Blood preferences as input.
static void choose_theme(GtkToggleButton *button, gpointer index) {
    if (gtk_toggle_button_get_active(button)) push(EV_PREF, 0, 0, ID(index), NULL);
}

static void choose_engine(AdwComboRow *row, GParamSpec *spec, GtkWidget *custom) {
    (void)spec;
    guint selected = adw_combo_row_get_selected(row);
    gtk_widget_set_visible(custom, selected == 5);
    if (selected != 5) push(EV_PREF, 0, 1, selected, NULL);
}

static void custom_apply(GtkWidget *widget, gpointer entry) {
    (void)widget;
    push(EV_PREF, 0, 4, 0, gtk_editable_get_text(GTK_EDITABLE(entry)));
}

void ic_custom_feedback(int32_t ok) {
    AdwDialog *dialog = adw_window_get_visible_dialog(ADW_WINDOW(UI("window")));
    GtkLabel *note = dialog ? g_object_get_data(G_OBJECT(dialog), "ic-custom-note") : NULL;
    if (!note) return;
    gtk_label_set_text(note, ok ? "Custom search engine selected." :
        "Enter an HTTPS address with one %s in the path or query.");
    if (ok) gtk_widget_remove_css_class(GTK_WIDGET(note), "error");
    else gtk_widget_add_css_class(GTK_WIDGET(note), "error");
}

static void choose_row(AdwComboRow *row, GParamSpec *spec, gpointer key) {
    (void)spec;
    push(EV_PREF, 0, ID(key), adw_combo_row_get_selected(row), NULL);
}

static void choose_switch(AdwSwitchRow *row, GParamSpec *spec, gpointer key) {
    (void)spec;
    push(EV_PREF, 0, ID(key), adw_switch_row_get_active(row), NULL);
}

static GtkWidget *settings_label(const char *text, const char *style) {
    GtkWidget *label = gtk_label_new(text);
    gtk_label_set_xalign(GTK_LABEL(label), 0);
    gtk_label_set_wrap(GTK_LABEL(label), TRUE);
    gtk_widget_add_css_class(label, style);
    return label;
}

static GtkWidget *settings_list(GtkBox *box) {
    GtkWidget *list = gtk_list_box_new();
    gtk_list_box_set_selection_mode(GTK_LIST_BOX(list), GTK_SELECTION_NONE);
    gtk_widget_add_css_class(list, "boxed-list");
    gtk_box_append(box, list);
    return list;
}

static void settings_choice(GtkWidget *list, const char *name, const char *const *options, guint code, guint now) {
    g_autoptr(GtkStringList) model = gtk_string_list_new(options);
    GtkWidget *row = adw_combo_row_new();
    adw_preferences_row_set_title(ADW_PREFERENCES_ROW(row), name);
    adw_combo_row_set_model(ADW_COMBO_ROW(row), G_LIST_MODEL(model));
    adw_combo_row_set_selected(ADW_COMBO_ROW(row), now);
    g_signal_connect(row, "notify::selected", G_CALLBACK(choose_row), DATA(code));
    gtk_list_box_append(GTK_LIST_BOX(list), row);
}

static void settings_switch(GtkWidget *list, const char *name, const char *note, guint code, gboolean active) {
    GtkWidget *row = adw_switch_row_new();
    adw_preferences_row_set_title(ADW_PREFERENCES_ROW(row), name);
    if (note) adw_action_row_set_subtitle(ADW_ACTION_ROW(row), note);
    adw_switch_row_set_active(ADW_SWITCH_ROW(row), active);
    g_signal_connect(row, "notify::active", G_CALLBACK(choose_switch), DATA(code));
    gtk_list_box_append(GTK_LIST_BOX(list), row);
}

void ic_settings(uint32_t theme, uint32_t engine, const uint8_t *url, size_t len,
                 uint32_t sidebar, int32_t right, int32_t together, int32_t alone, int32_t reveal, int32_t restore, int32_t history, int32_t ephemeral) {
    AdwDialog *dialog = adw_dialog_new();
    adw_dialog_set_title(dialog, "Settings");
    adw_dialog_set_content_width(dialog, 490);
    adw_dialog_set_content_height(dialog, 510);
    gtk_widget_add_css_class(GTK_WIDGET(dialog), "settings");
    GtkWidget *view = adw_toolbar_view_new();
    adw_toolbar_view_add_top_bar(ADW_TOOLBAR_VIEW(view), adw_header_bar_new());
    GtkWidget *scroll = gtk_scrolled_window_new();
    gtk_scrolled_window_set_policy(GTK_SCROLLED_WINDOW(scroll), GTK_POLICY_NEVER, GTK_POLICY_AUTOMATIC);
    adw_toolbar_view_set_content(ADW_TOOLBAR_VIEW(view), scroll);
    adw_dialog_set_child(dialog, view);
    GtkBox *body = GTK_BOX(gtk_box_new(GTK_ORIENTATION_VERTICAL, 10));
    gtk_widget_add_css_class(GTK_WIDGET(body), "preferences");
    gtk_scrolled_window_set_child(GTK_SCROLLED_WINDOW(scroll), GTK_WIDGET(body));
    if (ephemeral) gtk_box_append(body, settings_label("Changes apply only to this private window.", "private"));
    gtk_box_append(body, settings_label("Appearance", "heading"));
    GtkWidget *themes = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 8);
    gtk_box_set_homogeneous(GTK_BOX(themes), TRUE);
    gtk_box_append(body, themes);
    const char *const names[] = {"System", "Light", "Dark", "OLED Black"};
    const char *const styles[] = {"auto", "day", "night", "black"};
    GtkToggleButton *first = NULL;
    for (guint i = 0; i < G_N_ELEMENTS(names); ++i) {
        GtkWidget *button = gtk_toggle_button_new();
        if (first) gtk_toggle_button_set_group(GTK_TOGGLE_BUTTON(button), first);
        else first = GTK_TOGGLE_BUTTON(button);
        gtk_widget_add_css_class(button, "swatch");
        GtkWidget *stack = gtk_box_new(GTK_ORIENTATION_VERTICAL, 7);
        GtkWidget *sample = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
        gtk_widget_add_css_class(sample, "sample");
        gtk_widget_add_css_class(sample, styles[i]);
        GtkWidget *line = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0);
        gtk_widget_add_css_class(line, "swatch-line");
        gtk_box_append(GTK_BOX(sample), line);
        gtk_box_append(GTK_BOX(stack), sample);
        GtkWidget *label = gtk_label_new(names[i]);
        gtk_label_set_wrap(GTK_LABEL(label), TRUE);
        gtk_label_set_justify(GTK_LABEL(label), GTK_JUSTIFY_CENTER);
        gtk_box_append(GTK_BOX(stack), label);
        gtk_button_set_child(GTK_BUTTON(button), stack);
        gtk_box_append(GTK_BOX(themes), button);
        gtk_toggle_button_set_active(GTK_TOGGLE_BUTTON(button), theme == i);
        g_signal_connect(button, "toggled", G_CALLBACK(choose_theme), DATA(i));
        if (i == theme) adw_dialog_set_focus(dialog, button);
    }
    gtk_box_append(body, settings_label("Search", "heading"));
    const char *const engines[] = {"Google", "Brave Search", "DuckDuckGo", "Bing", "Startpage", "Custom", NULL};
    g_autoptr(GtkStringList) model = gtk_string_list_new(engines);
    GtkWidget *combo = adw_combo_row_new();
    adw_preferences_row_set_title(ADW_PREFERENCES_ROW(combo), "Search engine");
    adw_combo_row_set_model(ADW_COMBO_ROW(combo), G_LIST_MODEL(model));
    adw_combo_row_set_selected(ADW_COMBO_ROW(combo), engine);
    gtk_list_box_append(GTK_LIST_BOX(settings_list(body)), combo);
    GtkWidget *custom = gtk_box_new(GTK_ORIENTATION_VERTICAL, 6);
    gtk_widget_set_visible(custom, engine == 5);
    GtkWidget *field = gtk_entry_new();
    gtk_entry_set_placeholder_text(GTK_ENTRY(field), "https://example.org/search?q=%s");
    gtk_entry_set_max_length(GTK_ENTRY(field), 2048);
    gtk_widget_set_hexpand(field, TRUE);
    g_autofree char *template = DUP(url, len);
    gtk_editable_set_text(GTK_EDITABLE(field), template);
    GtkWidget *apply = gtk_button_new_with_label("Apply");
    GtkWidget *line = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 6);
    gtk_box_append(GTK_BOX(line), field);
    gtk_box_append(GTK_BOX(line), apply);
    gtk_box_append(GTK_BOX(custom), line);
    GtkWidget *note = settings_label("Use %s for your search terms, then choose Apply.", "caption");
    g_object_set_data(G_OBJECT(dialog), "ic-custom-note", note);
    gtk_box_append(GTK_BOX(custom), note);
    gtk_box_append(body, custom);
    g_signal_connect(combo, "notify::selected", G_CALLBACK(choose_engine), custom);
    g_signal_connect(field, "activate", G_CALLBACK(custom_apply), field);
    g_signal_connect(apply, "clicked", G_CALLBACK(custom_apply), field);
    gtk_box_append(body, settings_label("Searches are sent only when you submit them.", "caption"));
    gtk_box_append(body, settings_label("Layout", "heading"));
    GtkWidget *bar = settings_list(body);
    const char *const modes[] = {"Full", "Icons only", "Hidden", NULL}, *const sides[] = {"Left", "Right", NULL};
    const char *const places[] = {"On top", "In the sidebar", NULL};
    settings_choice(bar, "Sidebar", modes, 5, sidebar);
    settings_choice(bar, "Side", sides, 8, right != 0);
    settings_choice(bar, "Address and buttons", places, 9, together != 0);
    settings_switch(bar, "Zen mode", "Only the page. Both bars come back at their edge.", 7, alone);
    settings_switch(bar, "Reveal a hidden sidebar at its edge", NULL, 6, reveal);
    gtk_box_append(body, settings_label("Ctrl+Shift+S changes the sidebar, Ctrl+Alt+Z is Zen mode.", "caption"));
    if (!ephemeral) {
        gtk_box_append(body, settings_label("On this device", "heading"));
        GtkWidget *local = settings_list(body);
        settings_switch(local, "Restore tabs at startup", NULL, 2, restore);
        (void)history;
        gtk_box_append(body, settings_label("Private tabs always stay out of history and saved sessions.", "caption"));
    }
    adw_dialog_present(dialog, UI("window"));
}
