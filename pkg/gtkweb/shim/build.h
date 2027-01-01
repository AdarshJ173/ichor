// Blood writes the interface as GtkBuilder XML; this puts it on screen and reports what happens to it.
// An object called n123 becomes object 123. Nothing a web page says is ever part of that XML.
static void on_check(GtkCheckButton *b, gpointer id) { push(EV_TOGGLE, ID(id), gtk_check_button_get_active(b), 0, NULL); }

static void on_switch(GtkSwitch *s, GParamSpec *spec, gpointer id) {
    (void)spec;
    push(EV_TOGGLE, ID(id), gtk_switch_get_active(s), 0, NULL);
}

static void on_choice(GtkDropDown *d, GParamSpec *spec, gpointer id) {
    (void)spec;
    guint at = gtk_drop_down_get_selected(d);
    push(EV_PICK, ID(id), at == GTK_INVALID_LIST_POSITION ? -1 : (int64_t)at, 0, NULL);
}

// Changes a value without that counting as the person's own choice.
#define QUIETLY(w, handler, id, change) do { \
    g_signal_handlers_block_by_func(w, handler, DATA(id)); \
    change; \
    g_signal_handlers_unblock_by_func(w, handler, DATA(id)); \
} while (0)

void ic_check(uint32_t id, int32_t on) {
    GtkWidget *w = WIDGET(id);
    if (GTK_IS_CHECK_BUTTON(w)) QUIETLY(w, on_check, id, gtk_check_button_set_active(GTK_CHECK_BUTTON(w), on != 0));
    else if (GTK_IS_SWITCH(w)) QUIETLY(w, on_switch, id, gtk_switch_set_active(GTK_SWITCH(w), on != 0));
}

void ic_pick(uint32_t id, uint32_t at) {
    GtkWidget *w = WIDGET(id);
    if (GTK_IS_DROP_DOWN(w)) QUIETLY(w, on_choice, id, gtk_drop_down_set_selected(GTK_DROP_DOWN(w), at));
}

// A page got too narrow for its usual layout: says under how many pixels. 0 when it is wide enough again.
static void on_squeeze(AdwBreakpointBin *b, GParamSpec *spec, gpointer id) {
    (void)spec;
    AdwBreakpoint *now = adw_breakpoint_bin_get_current_breakpoint(b);
    g_autofree char *limit = now ? adw_breakpoint_condition_to_string(adw_breakpoint_get_condition(now)) : NULL;
    push(EV_TOGGLE, ID(id), limit ? g_ascii_strtoll(limit + strcspn(limit, "0123456789"), NULL, 10) : 0, 0, NULL);
}

static void on_unrolled(GtkMenuButton *b, GParamSpec *spec, gpointer id) {
    (void)spec;
    push(EV_TOGGLE, ID(id), gtk_menu_button_get_active(b), 0, NULL);
}

static void on_blur(GtkEventControllerFocus *f, gpointer id) {
    push(EV_BLUR, ID(id), 0, 0, gtk_editable_get_text(GTK_EDITABLE(gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(f)))));
}

static void wire(uint32_t id, GtkWidget *w) {
    if (GTK_IS_MENU_BUTTON(w)) g_signal_connect(w, "notify::active", G_CALLBACK(on_unrolled), DATA(id));
    if (GTK_IS_CHECK_BUTTON(w)) g_signal_connect(w, "toggled", G_CALLBACK(on_check), DATA(id));
    else if (GTK_IS_BUTTON(w)) g_signal_connect(w, "clicked", G_CALLBACK(on_click), DATA(id));
    if (GTK_IS_SWITCH(w)) g_signal_connect(w, "notify::active", G_CALLBACK(on_switch), DATA(id));
    if (GTK_IS_DROP_DOWN(w)) g_signal_connect(w, "notify::selected", G_CALLBACK(on_choice), DATA(id));
    if (ADW_IS_BREAKPOINT_BIN(w)) g_signal_connect(w, "notify::current-breakpoint", G_CALLBACK(on_squeeze), DATA(id));
    if (GTK_IS_ENTRY(w)) {
        g_signal_connect(w, "changed", G_CALLBACK(on_text), DATA(id));
        g_signal_connect(w, "activate", G_CALLBACK(on_enter), DATA(id));
        GtkEventController *focus = gtk_event_controller_focus_new();
        g_signal_connect(focus, "leave", G_CALLBACK(on_blur), DATA(id));
        gtk_widget_add_controller(w, focus);
    }
}

void ic_build(const uint8_t *xml, size_t n) {
    g_autoptr(GtkBuilder) b = gtk_builder_new();
    g_autoptr(GError) error = NULL;
    if (!gtk_builder_add_from_string(b, (const char *)xml, (gssize)n, &error)) {
        g_printerr("ichor: bad interface: %s\n", error->message);
        return;
    }
    use_icons(b);
    GSList *all = gtk_builder_get_objects(b);
    for (GSList *l = all; l; l = l->next) {
        const char *name = GTK_IS_WIDGET(l->data) ? gtk_buildable_get_buildable_id(l->data) : NULL;
        if (!name || *name != 'n') continue;
        char *end = NULL;
        guint64 id = g_ascii_strtoull(name + 1, &end, 10);
        if (*end || !id || id > G_MAXUINT32) continue;
        put((uint32_t)id, l->data);
        wire((uint32_t)id, l->data);
    }
    g_slist_free(all);
}

// The mark of a space: ":name" is one of our icons, other text is shown as it is (an emoji), nothing is a small dot.
void ic_sign(uint32_t id, const uint8_t *s, size_t n) {
    GtkWidget *box = WIDGET(id), *old;
    if (!box || !GTK_IS_BOX(box)) return;
    while ((old = gtk_widget_get_first_child(box))) gtk_box_remove(GTK_BOX(box), old);
    g_autofree char *text = DUP(s, n);
    GdkPaintable *icon = *text == ':' ? icon_named(text + 1) : NULL;
    GtkWidget *mark = icon ? gtk_image_new_from_paintable(icon) : *text && *text != ':' ? gtk_label_new(text) :
                      gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0);
    if (!icon) gtk_widget_add_css_class(mark, GTK_IS_LABEL(mark) ? "emoji" : "spot");
    gtk_widget_set_halign(mark, GTK_ALIGN_CENTER);
    gtk_widget_set_valign(mark, GTK_ALIGN_CENTER);
    gtk_box_append(GTK_BOX(box), mark);
}

// Rows also answer to the middle and right buttons.
static void on_press(GtkGestureClick *g, int count, double x, double y, gpointer id) {
    (void)count;
    guint button = gtk_gesture_single_get_current_button(GTK_GESTURE_SINGLE(g));
    gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_CLAIMED);
    push(EV_PRESS, ID(id), button, (int64_t)x << 32 | (uint32_t)(int32_t)y, NULL);
}

void ic_presses(uint32_t id) {
    GtkWidget *w = WIDGET(id);
    if (!w) return;
    for (guint button = GDK_BUTTON_MIDDLE; button <= GDK_BUTTON_SECONDARY; button++) {
        GtkGesture *g = gtk_gesture_click_new();
        gtk_gesture_single_set_button(GTK_GESTURE_SINGLE(g), button);
        g_signal_connect(g, "pressed", G_CALLBACK(on_press), DATA(id));
        gtk_widget_add_controller(w, GTK_EVENT_CONTROLLER(g));
    }
}

// ---------------------------------------------------------------- menus

static gboolean let_go(gpointer popover) {
    if (gtk_widget_get_parent(popover)) gtk_widget_unparent(popover);
    return G_SOURCE_REMOVE;
}

static void on_popover_closed(GtkPopover *p, gpointer id) {
    open_menus--;
    if (id) push(EV_CLOSED, ID(id), 0, 0, NULL);
    // A menu closes just before it runs the chosen action, so it has to outlive this signal.
    g_idle_add_full(G_PRIORITY_LOW, let_go, g_object_ref(p), g_object_unref);
}

// Opens a popover at a point of some widget. It hangs from the window's own layer, so it survives that widget.
// From inside another popover it has to hang from that one.
static void pop_at(GtkPopover *p, uint32_t anchor, int32_t x, int32_t y, uint32_t id) {
    GtkWidget *w = WIDGET(anchor), *outer = w ? gtk_widget_get_ancestor(w, GTK_TYPE_POPOVER) : NULL;
    GtkWidget *layer = outer ? gtk_popover_get_child(GTK_POPOVER(outer)) : UI("layers");
    graphene_point_t at = GRAPHENE_POINT_INIT(0, 0);
    if (!w || !gtk_widget_compute_point(w, layer, &GRAPHENE_POINT_INIT(MAX(x, 0), MAX(y, 0)), &at)) return;
    GdkRectangle spot = { (int)at.x, (int)at.y, 1, 1 };
    if (x < 0) spot.width = gtk_widget_get_width(w);
    if (y < 0) spot.height = gtk_widget_get_height(w);
    gtk_widget_set_parent(GTK_WIDGET(p), layer);
    gtk_popover_set_pointing_to(p, &spot);
    gtk_popover_set_has_arrow(p, FALSE);
    if (x >= 0) gtk_widget_set_halign(GTK_WIDGET(p), GTK_ALIGN_START);
    g_signal_connect(p, "closed", G_CALLBACK(on_popover_closed), DATA(id));
    open_menus++;
    gtk_popover_popup(p);
}

static void on_pick(GSimpleAction *a, GVariant *choice, gpointer anchor) {
    (void)a;
    push(EV_MENU, ID(anchor), g_variant_get_uint32(choice), 0, NULL);
}

static void on_flip(GSimpleAction *a, GVariant *none, gpointer anchor) {
    (void)none;
    push(EV_MENU, ID(anchor), ID(g_object_get_data(G_OBJECT(a), "ic-number")), 0, NULL);
}

// A native menu from a <menu id="menu"> whose items carry the action "m.pick" and a number.
// Items with "m.g0", "m.g1" and so on are choices: in each such group the one with the number in `marks` is the current one.
// An item with "m.c2" is a switch: the third of `marks` is its number, with the top bit set while it is on.
void ic_popup(uint32_t anchor, int32_t x, int32_t y, const uint8_t *xml, size_t n, const uint32_t *marks, size_t groups) {
    g_autoptr(GtkBuilder) b = gtk_builder_new();
    g_autoptr(GError) error = NULL;
    if (!gtk_builder_add_from_string(b, (const char *)xml, (gssize)n, &error)) {
        g_printerr("ichor: bad menu: %s\n", error->message);
        return;
    }
    GObject *model = gtk_builder_get_object(b, "menu");
    if (!G_IS_MENU_MODEL(model) || !WIDGET(anchor)) return;
    g_autoptr(GSimpleActionGroup) group = g_simple_action_group_new();
    for (size_t i = 0; i <= groups; i++) {
        char name[8] = "pick";
        if (i < groups) g_snprintf(name, sizeof name, "g%u", (guint)i);
        g_autoptr(GSimpleAction) action = i < groups ?
            g_simple_action_new_stateful(name, G_VARIANT_TYPE_UINT32, g_variant_new_uint32(marks[i])) :
            g_simple_action_new(name, G_VARIANT_TYPE_UINT32);
        g_signal_connect(action, "activate", G_CALLBACK(on_pick), DATA(anchor));
        g_action_map_add_action(G_ACTION_MAP(group), G_ACTION(action));
        if (i == groups) break;
        name[0] = 'c';
        g_autoptr(GSimpleAction) flip = g_simple_action_new_stateful(name, NULL, g_variant_new_boolean(marks[i] >> 31));
        g_object_set_data(G_OBJECT(flip), "ic-number", DATA(marks[i] & 0x7fffffff));
        g_signal_connect(flip, "activate", G_CALLBACK(on_flip), DATA(anchor));
        g_action_map_add_action(G_ACTION_MAP(group), G_ACTION(flip));
    }
    GtkWidget *p = gtk_popover_menu_new_from_model_full(G_MENU_MODEL(model), GTK_POPOVER_MENU_NESTED);
    gtk_widget_insert_action_group(p, "m", G_ACTION_GROUP(group));
    pop_at(GTK_POPOVER(p), anchor, x, y, 0);
}

// Opens a popover that ic_build made. EV_CLOSED says when it is gone.
void ic_popover(uint32_t id, uint32_t anchor, int32_t x, int32_t y) {
    GtkWidget *p = WIDGET(id);
    if (p && GTK_IS_POPOVER(p) && !gtk_widget_get_parent(p)) pop_at(GTK_POPOVER(p), anchor, x, y, id);
}

void ic_popdown(uint32_t id) {
    GtkWidget *p = WIDGET(id);
    if (p && GTK_IS_POPOVER(p)) gtk_popover_popdown(GTK_POPOVER(p));
}

static void on_answer(AdwAlertDialog *d, const char *answer, gpointer id) {
    (void)d;
    push(strcmp(answer, "yes") ? EV_REFUSED : EV_CLICK, ID(id), 0, 0, NULL);
}

// Asks before something important. Saying yes is a click on object `id`, no is EV_REFUSED. With `destroys` 1 yes is red. With 1 or 2 the
// Enter key alone never says yes, as a page may ask while somebody types.
void ic_confirm(uint32_t id, const uint8_t *title, size_t title_n, const uint8_t *body, size_t body_n,
                const uint8_t *button, size_t button_n, int32_t destroys) {
    g_autofree char *t = DUP(title, title_n), *text = DUP(body, body_n), *yes = DUP(button, button_n);
    AdwAlertDialog *d = ADW_ALERT_DIALOG(adw_alert_dialog_new(NULL, NULL));
    adw_alert_dialog_set_heading(d, t);
    adw_alert_dialog_set_body(d, text);
    adw_alert_dialog_add_response(d, "no", "Cancel");
    adw_alert_dialog_add_response(d, "yes", yes);
    adw_alert_dialog_set_response_appearance(d, "yes", destroys == 1 ? ADW_RESPONSE_DESTRUCTIVE : ADW_RESPONSE_SUGGESTED);
    if (!destroys) adw_alert_dialog_set_default_response(d, "yes");
    else adw_alert_dialog_set_default_response(d, "no");
    adw_alert_dialog_set_close_response(d, "no");
    g_signal_connect(d, "response", G_CALLBACK(on_answer), DATA(id));
    adw_dialog_present(ADW_DIALOG(d), UI("window"));
}

// ---------------------------------------------------------------- spaces side by side

// The sidebar, washed in the color of the space in front. During a swipe the colors of both spaces mix.
typedef struct { GtkBox box; } IcShade;
typedef struct { GtkBoxClass box; } IcShadeClass;
static GType ic_shade_get_type(void);
G_DEFINE_FINAL_TYPE(IcShade, ic_shade, GTK_TYPE_BOX)
static GdkRGBA shade;

static void ic_shade_snapshot(GtkWidget *w, GtkSnapshot *s) {
    if (shade.alpha > 0) {
        float width = (float)gtk_widget_get_width(w), height = (float)gtk_widget_get_height(w);
        GdkRGBA low = shade;
        low.alpha *= .3f;
        const GskColorStop stops[] = { { 0, shade }, { 1, low } };
        gtk_snapshot_append_linear_gradient(s, &GRAPHENE_RECT_INIT(0, 0, width, height), &GRAPHENE_POINT_INIT(0, 0),
                                            &GRAPHENE_POINT_INIT(0, height), stops, G_N_ELEMENTS(stops));
    }
    GTK_WIDGET_CLASS(ic_shade_parent_class)->snapshot(w, s);
}

static void ic_shade_class_init(IcShadeClass *c) { GTK_WIDGET_CLASS(c)->snapshot = ic_shade_snapshot; }
static void ic_shade_init(IcShade *s) { (void)s; }

static GdkRGBA page_color(AdwCarousel *c, guint at, gboolean dark) {
    if (at >= adw_carousel_get_n_pages(c)) return (GdkRGBA){0};
    GObject *page = G_OBJECT(adw_carousel_get_nth_page(c, at));
    guint rgb = GPOINTER_TO_UINT(g_object_get_data(page, dark ? "ic-night" : "ic-day"));
    if (!rgb) return (GdkRGBA){0};
    float strength = gtk_widget_has_css_class(UI("window"), "oled") ? .16f : dark ? .2f : .34f;
    return (GdkRGBA){ (float)(rgb >> 16 & 255) / 255, (float)(rgb >> 8 & 255) / 255, (float)(rgb & 255) / 255, strength };
}

static void sync_shade(void) {
    AdwCarousel *c = ADW_CAROUSEL(UI("spaces"));
    gboolean dark = adw_style_manager_get_dark(adw_style_manager_get_default());
    double at = MAX(adw_carousel_get_position(c), 0);
    GdkRGBA a = page_color(c, (guint)at, dark), b = page_color(c, (guint)at + 1, dark);
    float t = (float)(at - (guint)at);
    if (a.alpha <= 0) a = (GdkRGBA){ b.red, b.green, b.blue, 0 };
    if (b.alpha <= 0) b = (GdkRGBA){ a.red, a.green, a.blue, 0 };
    shade = (GdkRGBA){ a.red + (b.red - a.red) * t, a.green + (b.green - a.green) * t,
                       a.blue + (b.blue - a.blue) * t, a.alpha + (b.alpha - a.alpha) * t };
    gtk_widget_queue_draw(UI("side"));
}

static void on_page(AdwCarousel *c, guint at, gpointer id) {
    (void)c;
    push(EV_PAGE, ID(id), at, 0, NULL);
}

void ic_carousel(uint32_t id) {
    GtkWidget *c = WIDGET(id);
    if (!c || !ADW_IS_CAROUSEL(c)) return;
    // Two fingers move between spaces. The mouse drags tabs here: with both, the spaces would snap back after a drag.
    adw_carousel_set_allow_mouse_drag(ADW_CAROUSEL(c), FALSE);
    g_signal_connect(c, "notify::position", G_CALLBACK(sync_shade), NULL);
    g_signal_connect(c, "page-changed", G_CALLBACK(on_page), DATA(id));
}

void ic_page_insert(uint32_t carousel, uint32_t page, int32_t at) {
    GtkWidget *c = WIDGET(carousel), *p = WIDGET(page);
    if (!c || !p || !ADW_IS_CAROUSEL(c)) return;
    if (gtk_widget_get_parent(p) == c) adw_carousel_reorder(ADW_CAROUSEL(c), p, at);
    else if (!gtk_widget_get_parent(p)) adw_carousel_insert(ADW_CAROUSEL(c), p, at);
    sync_wide(p);
}

static gboolean slide_there(GtkWidget *c, GdkFrameClock *clock, gpointer page) {
    (void)clock;
    if (gtk_widget_get_parent(page) == c) adw_carousel_scroll_to(ADW_CAROUSEL(c), page, TRUE);
    return G_SOURCE_REMOVE;
}

// A carousel goes to where a page was last laid out. Asked for a new one too early, it stays on the first page and
// reports that, as if a person had moved there. In a frame the layout comes next, out of sight it is done here.
void ic_page_show(uint32_t carousel, uint32_t page, int32_t slide) {
    GtkWidget *c = WIDGET(carousel), *p = WIDGET(page);
    if (!c || !p || !ADW_IS_CAROUSEL(c) || gtk_widget_get_parent(p) != c) return;
    if (gtk_widget_get_mapped(c) && slide) {
        gtk_widget_add_tick_callback(c, slide_there, g_object_ref(p), g_object_unref);
        return;
    }
    int w = gtk_widget_get_width(c), h = gtk_widget_get_height(c), least = 0;
    graphene_point_t at = GRAPHENE_POINT_INIT_ZERO;
    if (gtk_widget_get_parent(c)) (void)!gtk_widget_compute_point(c, gtk_widget_get_parent(c), &GRAPHENE_POINT_INIT(0, 0), &at);
    gtk_widget_measure(c, GTK_ORIENTATION_HORIZONTAL, -1, &least, NULL, NULL, NULL);
    w = MAX(w, least);
    gtk_widget_measure(c, GTK_ORIENTATION_VERTICAL, w, &least, NULL, NULL, NULL);
    gtk_widget_allocate(c, w, MAX(h, least), -1, gsk_transform_translate(NULL, &at));
    adw_carousel_scroll_to(ADW_CAROUSEL(c), p, FALSE);
}

// Two washes, 0xRRGGBB each, for the light and the dark sidebar. 0 is no wash.
void ic_page_tint(uint32_t page, uint32_t day, uint32_t night) {
    GtkWidget *p = WIDGET(page);
    if (!p) return;
    g_object_set_data(G_OBJECT(p), "ic-day", GUINT_TO_POINTER(day));
    g_object_set_data(G_OBJECT(p), "ic-night", GUINT_TO_POINTER(night));
    sync_shade();
}

void ic_grid_place(uint32_t grid, uint32_t child, int32_t column, int32_t row) {
    GtkWidget *g = WIDGET(grid), *c = WIDGET(child);
    if (!g || !c || !GTK_IS_GRID(g)) return;
    if (gtk_widget_get_parent(c) == g) {
        GtkLayoutChild *spot = gtk_layout_manager_get_layout_child(gtk_widget_get_layout_manager(g), c);
        gtk_grid_layout_child_set_column(GTK_GRID_LAYOUT_CHILD(spot), column);
        gtk_grid_layout_child_set_row(GTK_GRID_LAYOUT_CHILD(spot), row);
    } else if (!gtk_widget_get_parent(c)) gtk_grid_attach(GTK_GRID(g), c, column, row, 1, 1);
}
