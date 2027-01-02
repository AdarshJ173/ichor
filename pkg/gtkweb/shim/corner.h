// The video that stays with you. Its tab is left, and the same view moves into a card in a corner of the window. It is still
// as large as it was, so the page doesn't lay itself out anew, but the card only shows its top left part, and that is where
// ui/corner.js has put the video. Whoever wants the view back just takes it: the card notices and everything is as before.

enum { CORNER_GONE, CORNER_THERE, CORNER_BACK, CORNER_SHUT, CORNER_PLACE, CORNER_WIDE };
enum { CORNER_EDGE = 16, CORNER_LEAST = 200, CORNER_MOST = 960 };

typedef struct {
    GtkWidget *box, *bin, *turn, *line, *shut;
    WebKitWebView *view;
    uint32_t id;
    int page_w, page_h, w, h;
    int place;  // 0 and 1 are on top, 0 and 2 on the left
    int wide, wished;  // the longer side, and what it should be as soon as the page has answered
    gboolean there, asking, held, sizing, moved;
    double grip_x, grip_y;
} Corner;

static Corner *cornered, *trying;  // the one that is seen, and one whose page hasn't said yet whether there is a video

static void corner_end(Corner *c);

static Corner *corner_of(WebKitWebView *v) {
    return cornered && cornered->view == v ? cornered : trying && trying->view == v ? trying : NULL;
}

static void corner_measure(GtkWidget *bin, GtkOrientation o, int for_size, int *least, int *usual, int *a, int *b) {
    (void)for_size; (void)a; (void)b;
    Corner *c = g_object_get_data(G_OBJECT(bin), "ic-corner");
    *least = *usual = c ? o == GTK_ORIENTATION_HORIZONTAL ? c->w : c->h : 1;
}

static void corner_allocate(GtkWidget *bin, int w, int h, int baseline) {
    (void)w; (void)h;
    Corner *c = g_object_get_data(G_OBJECT(bin), "ic-corner");
    GtkWidget *view = gtk_widget_get_first_child(bin);
    if (!c || !view) return;
    gtk_widget_measure(view, GTK_ORIENTATION_HORIZONTAL, -1, NULL, NULL, NULL, NULL);
    gtk_widget_allocate(view, c->page_w, c->page_h, baseline, NULL);
}

static void corner_say(Corner *c, const char *what) {
    g_autofree char *script = g_strdup_printf("globalThis.ichorCorner?.act('%s')", what);
    webkit_web_view_evaluate_javascript(c->view, script, -1, PAGE_WORLD, NULL, NULL, NULL, NULL);
}

static void corner_state(Corner *c, gboolean paused) {
    set_icon(c->turn, paused ? "play" : "pause");
    gtk_widget_set_tooltip_text(c->turn, paused ? "Play" : "Pause");
    set_class(c->box, "paused", paused);
}

static void corner_stand(Corner *c) {
    gtk_widget_set_halign(c->box, c->place & 1 ? GTK_ALIGN_END : GTK_ALIGN_START);
    gtk_widget_set_valign(c->box, c->place & 2 ? GTK_ALIGN_END : GTK_ALIGN_START);
    gtk_widget_set_margin_start(c->box, CORNER_EDGE);
    gtk_widget_set_margin_end(c->box, CORNER_EDGE);
    gtk_widget_set_margin_top(c->box, CORNER_EDGE);
    gtk_widget_set_margin_bottom(c->box, CORNER_EDGE);
    // Away from the corner that is pulled.
    gtk_widget_set_halign(c->shut, c->place & 1 ? GTK_ALIGN_END : GTK_ALIGN_START);
}

// What the page said: how large the video is now and whether it is paused, or nothing when there is none.
static gboolean corner_fits(Corner *c, JSCValue *said) {
    g_autofree char *text = said && jsc_value_is_string(said) ? jsc_value_to_string(said) : NULL;
    int w = 0, h = 0;
    char paused[8] = "";
    if (!text || sscanf(text, "[%d,%d,%7[a-z]", &w, &h, paused) < 2 || w < 8 || h < 8 || w > c->page_w || h > c->page_h) return FALSE;
    c->w = w;
    c->h = h;
    corner_state(c, !strcmp(paused, "true"));
    gtk_widget_queue_resize(c->bin);
    return TRUE;
}

static void corner_size(Corner *c, int wide);

static void on_corner_size(GObject *o, GAsyncResult *r, gpointer unused) {
    (void)unused;
    g_autoptr(JSCValue) said = webkit_web_view_evaluate_javascript_finish(WEBKIT_WEB_VIEW(o), r, NULL);
    Corner *c = corner_of(WEBKIT_WEB_VIEW(o));
    if (!c) return;
    c->asking = FALSE;
    corner_fits(c, said);
    if (c->wished != c->wide) corner_size(c, c->wished);
}

// The longer side of the card. No larger than what the page has to show.
static void corner_size(Corner *c, int wide) {
    c->wished = CLAMP(wide, CORNER_LEAST, MAX(CORNER_LEAST, MIN(CORNER_MOST, MIN(c->page_w, c->page_h * 16 / 9) - 2 * CORNER_EDGE)));
    if (c->asking || c->wished == c->wide) return;
    c->wide = c->wished;
    c->asking = TRUE;
    g_autofree char *script = g_strdup_printf("globalThis.ichorCorner.size(%d)", c->wide);
    webkit_web_view_evaluate_javascript(c->view, script, -1, PAGE_WORLD, NULL, NULL, on_corner_size, NULL);
}

static void on_corner_asked(GObject *o, GAsyncResult *r, gpointer unused) {
    (void)unused;
    g_autoptr(JSCValue) said = webkit_web_view_call_async_javascript_function_finish(WEBKIT_WEB_VIEW(o), r, NULL);
    Corner *c = trying && trying->view == WEBKIT_WEB_VIEW(o) ? trying : NULL;
    if (!c) return;
    if (!corner_fits(c, said)) { corner_end(c); return; }
    // Only one at a time: the last one somebody left.
    if (cornered) corner_end(cornered);
    trying = NULL;
    cornered = c;
    c->there = TRUE;
    gtk_widget_set_opacity(c->box, 1);
    gtk_widget_set_can_target(c->box, TRUE);
    set_class(c->box, "there", TRUE);
    push(EV_CORNER, c->id, CORNER_THERE, 0, NULL);
}

static gboolean corner_free(gpointer card) {
    Corner *c = card;
    gtk_overlay_remove_overlay(GTK_OVERLAY(UI("stage")), c->box);
    g_object_unref(c->box);
    g_free(c);
    return G_SOURCE_REMOVE;
}

static void corner_shown_again(GObject *o, GAsyncResult *r, gpointer unused) {
    (void)unused;
    g_autoptr(JSCValue) said = webkit_web_view_evaluate_javascript_finish(WEBKIT_WEB_VIEW(o), r, NULL);
    (void)said;
    gtk_widget_set_opacity(GTK_WIDGET(o), 1);
}

static void show_anyway(gpointer view) { gtk_widget_set_opacity(view, 1); }

// The view has been taken out: its tab is shown again, closed or asleep.
static void on_corner_left(GtkWidget *bin, GParamSpec *p, gpointer card) {
    (void)p;
    Corner *c = card;
    if (adw_bin_get_child(ADW_BIN(bin))) return;
    if (c == cornered) cornered = NULL;
    if (c == trying) trying = NULL;
    gtk_widget_set_visible(c->box, FALSE);
    gtk_widget_set_can_target(GTK_WIDGET(c->view), TRUE);
    AdwAnimation *slide = g_object_get_data(G_OBJECT(c->box), "ic-slide");
    if (slide) adw_animation_skip(slide);
    if (c->there) {
        // Until the video is back in its place the page isn't shown, but a page that hangs is.
        gtk_widget_set_opacity(GTK_WIDGET(c->view), 0);
        g_timeout_add_full(G_PRIORITY_DEFAULT, 120, (GSourceFunc)(void (*)(void))show_anyway, g_object_ref(c->view), g_object_unref);
        webkit_web_view_evaluate_javascript(c->view, "globalThis.ichorCorner?.act('home')", -1, PAGE_WORLD, NULL, NULL, corner_shown_again, NULL);
    } else corner_say(c, "home");
    g_clear_object(&c->view);
    push(EV_CORNER, c->id, CORNER_GONE, 0, NULL);
    g_idle_add(corner_free, c);
}

// Back behind the other tabs, where the view was.
static void corner_end(Corner *c) {
    GtkWidget *view = GTK_WIDGET(c->view);
    g_object_ref(view);
    leave(view);
    gtk_stack_add_child(GTK_STACK(UI("pages")), view);
    g_object_unref(view);
}

static void on_corner_turn(GtkButton *b, gpointer card) { (void)b; corner_say(card, "turn"); }

// The pointer is on the card: it says how far the video is.
static void on_corner_look(GtkEventControllerMotion *m, double x, double y, gpointer card) { (void)m; (void)x; (void)y; if (((Corner *)card)->view) corner_say(card, "look"); }
static void on_corner_away(GtkEventControllerMotion *m, gpointer card) { (void)m; if (((Corner *)card)->view) corner_say(card, "away"); }

static void corner_time(Corner *c, double at, double all) {
    gtk_widget_set_visible(c->line, all > 0);
    if (all <= 0) return;
    gtk_range_set_range(GTK_RANGE(c->line), 0, all);
    gtk_range_set_value(GTK_RANGE(c->line), at);
}

static gboolean on_corner_to(GtkRange *line, GtkScrollType how, double at, gpointer card) {
    (void)line; (void)how;
    char number[G_ASCII_DTOSTR_BUF_SIZE];
    g_autofree char *what = g_strconcat("to ", g_ascii_formatd(number, sizeof number, "%.2f", MAX(0, at)), NULL);
    corner_say(card, what);
    return FALSE;
}

static void on_corner_shut(GtkButton *b, gpointer card) {
    (void)b;
    Corner *c = card;
    push(EV_CORNER, c->id, CORNER_SHUT, 0, NULL);
    corner_say(c, "shut");
    corner_end(c);
}

// Where the pointer is in the whole page area. The card moves under it meanwhile.
static gboolean corner_pointer(GtkGestureDrag *g, Corner *c, double *x, double *y) {
    double sx, sy, dx, dy;
    graphene_point_t at;
    if (!gtk_gesture_drag_get_start_point(g, &sx, &sy) || !gtk_gesture_drag_get_offset(g, &dx, &dy)) return FALSE;
    (void)c;
    if (!gtk_widget_compute_point(gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(g)), UI("stage"), &GRAPHENE_POINT_INIT((float)(sx + dx), (float)(sy + dy)), &at)) return FALSE;
    *x = at.x;
    *y = at.y;
    return TRUE;
}

static void on_corner_grip(GtkGestureDrag *g, double x, double y, gpointer card) {
    Corner *c = card;
    int w = gtk_widget_get_width(c->box), h = gtk_widget_get_height(c->box), zone = 22;
    // The buttons and the line have their own use for a press.
    GtkWidget *under = gtk_widget_pick(c->box, x, y, GTK_PICK_DEFAULT);
    if (under && (gtk_widget_is_ancestor(under, c->turn) || gtk_widget_is_ancestor(under, c->shut) || gtk_widget_is_ancestor(under, c->line) ||
                  under == c->turn || under == c->shut || under == c->line)) {
        c->held = FALSE;
        gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_DENIED);
        return;
    }
    c->held = TRUE;
    c->moved = FALSE;
    c->grip_x = x;
    c->grip_y = y;
    // The corner that points to the middle of the window makes it larger and smaller.
    c->sizing = (c->place & 1 ? x < zone : x > w - zone) && (c->place & 2 ? y < zone : y > h - zone);
    gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_CLAIMED);
}

static void on_corner_pull(GtkGestureDrag *g, double dx, double dy, gpointer card) {
    Corner *c = card;
    double x, y;
    if (!c->view || !c->held || (!c->moved && dx * dx + dy * dy < 36)) return;
    if (!corner_pointer(g, c, &x, &y)) return;
    c->moved = TRUE;
    int room_w = gtk_widget_get_width(UI("stage")), room_h = gtk_widget_get_height(UI("stage"));
    if (c->sizing) {
        double w = c->place & 1 ? room_w - CORNER_EDGE - x : x - CORNER_EDGE, h = c->place & 2 ? room_h - CORNER_EDGE - y : y - CORNER_EDGE;
        // Whichever way the hand goes further.
        double by = MAX(w / c->w, h / c->h);
        corner_size(c, (int)(MAX(c->w, c->h) * by));
        return;
    }
    gtk_widget_set_halign(c->box, GTK_ALIGN_START);
    gtk_widget_set_valign(c->box, GTK_ALIGN_START);
    gtk_widget_set_margin_start(c->box, (int)CLAMP(x - c->grip_x, 0, MAX(0, room_w - c->w)));
    gtk_widget_set_margin_top(c->box, (int)CLAMP(y - c->grip_y, 0, MAX(0, room_h - c->h)));
}

static void corner_slides(double part, gpointer card) {
    Corner *c = card;
    const int *way = g_object_get_data(G_OBJECT(c->box), "ic-way");
    gtk_widget_set_margin_start(c->box, way[0] + (int)((way[2] - way[0]) * part));
    gtk_widget_set_margin_top(c->box, way[1] + (int)((way[3] - way[1]) * part));
}

static void corner_landed(AdwAnimation *a, gpointer card) { (void)a; corner_stand(card); }

static void on_corner_drop(GtkGestureDrag *g, double dx, double dy, gpointer card) {
    (void)g; (void)dx; (void)dy;
    Corner *c = card;
    if (!c->view || !c->held) return;
    c->held = FALSE;
    if (!c->moved) { if (!c->sizing) push(EV_CORNER, c->id, CORNER_BACK, 0, NULL); return; }
    if (c->sizing) { push(EV_CORNER, c->id, CORNER_WIDE, c->wished, NULL); return; }
    int room_w = gtk_widget_get_width(UI("stage")), room_h = gtk_widget_get_height(UI("stage"));
    int x = gtk_widget_get_margin_start(c->box), y = gtk_widget_get_margin_top(c->box);
    c->place = (x + c->w / 2 > room_w / 2 ? 1 : 0) | (y + c->h / 2 > room_h / 2 ? 2 : 0);
    int *way = g_new(int, 4);
    way[0] = x;
    way[1] = y;
    way[2] = c->place & 1 ? room_w - c->w - CORNER_EDGE : CORNER_EDGE;
    way[3] = c->place & 2 ? room_h - c->h - CORNER_EDGE : CORNER_EDGE;
    g_object_set_data_full(G_OBJECT(c->box), "ic-way", way, g_free);
    AdwAnimation *slide = adw_timed_animation_new(c->box, 0, 1, 180, adw_callback_animation_target_new(corner_slides, c, NULL));
    g_signal_connect(slide, "done", G_CALLBACK(corner_landed), c);
    g_object_set_data_full(G_OBJECT(c->box), "ic-slide", slide, g_object_unref);
    adw_animation_play(slide);
    push(EV_CORNER, c->id, CORNER_PLACE, c->place, NULL);
}

static void on_corner_motion(GtkEventControllerMotion *m, double x, double y, gpointer card) {
    (void)m;
    Corner *c = card;
    int zone = 22;
    gboolean grip = (c->place & 1 ? x < zone : x > c->w - zone) && (c->place & 2 ? y < zone : y > c->h - zone);
    gtk_widget_set_cursor_from_name(c->box, !grip ? "pointer" : c->place == 0 || c->place == 3 ? "nwse-resize" : "nesw-resize");
}

static GtkWidget *corner_button(Corner *c, const char *icon, const char *says, GtkAlign side, GCallback done) {
    GtkWidget *b = gtk_button_new();
    set_icon(b, icon);
    gtk_widget_set_tooltip_text(b, says);
    gtk_widget_set_focus_on_click(b, FALSE);
    gtk_widget_set_halign(b, side);
    gtk_widget_set_valign(b, side == GTK_ALIGN_CENTER ? GTK_ALIGN_CENTER : GTK_ALIGN_START);
    g_signal_connect(b, "clicked", done, c);
    gtk_overlay_add_overlay(GTK_OVERLAY(c->box), b);
    return b;
}

// The view of a tab that was just left. If a video plays in it, it goes on in the corner. EV_CORNER says what came of it.
void ic_corner(uint32_t id, uint32_t place, uint32_t wide) {
    WebKitWebView *v = VIEW(id);
    int w = v ? gtk_widget_get_width(GTK_WIDGET(v)) : 0, h = v ? gtk_widget_get_height(GTK_WIDGET(v)) : 0;
    if (!v || corner_of(v)) return;
    // Left again before it was even laid out.
    if (w < CORNER_LEAST || h < CORNER_LEAST) { w = gtk_widget_get_width(UI("stage")); h = gtk_widget_get_height(UI("stage")); }
    if (w < CORNER_LEAST || h < CORNER_LEAST) return;
    if (trying) corner_end(trying);
    Corner *c = trying = g_new0(Corner, 1);
    c->id = id;
    c->view = g_object_ref(v);
    c->page_w = w;
    c->page_h = h;
    c->w = c->h = 1;
    c->place = place & 3;
    c->wide = c->wished = CLAMP((int)wide, CORNER_LEAST, MAX(CORNER_LEAST, MIN(CORNER_MOST, MIN(w, h * 16 / 9) - 2 * CORNER_EDGE)));
    c->box = g_object_ref(gtk_overlay_new());
    gtk_widget_add_css_class(c->box, "corner");
    gtk_widget_set_overflow(c->box, GTK_OVERFLOW_HIDDEN);
    c->bin = adw_bin_new();
    g_object_set_data(G_OBJECT(c->bin), "ic-corner", c);
    gtk_widget_set_layout_manager(c->bin, gtk_custom_layout_new(NULL, corner_measure, corner_allocate));
    gtk_widget_set_overflow(c->bin, GTK_OVERFLOW_HIDDEN);
    // The page gets no clicks here, and no keys.
    gtk_widget_set_can_target(c->bin, FALSE);
    gtk_widget_set_can_focus(c->bin, FALSE);
    gtk_overlay_set_child(GTK_OVERLAY(c->box), c->bin);
    c->turn = corner_button(c, "pause", "Pause", GTK_ALIGN_CENTER, G_CALLBACK(on_corner_turn));
    c->shut = corner_button(c, "x", "Pause and close", GTK_ALIGN_END, G_CALLBACK(on_corner_shut));
    c->line = gtk_scale_new(GTK_ORIENTATION_HORIZONTAL, NULL);
    gtk_widget_set_valign(c->line, GTK_ALIGN_END);
    gtk_widget_set_visible(c->line, FALSE);
    gtk_widget_set_focus_on_click(c->line, FALSE);
    g_signal_connect(c->line, "change-value", G_CALLBACK(on_corner_to), c);
    gtk_overlay_add_overlay(GTK_OVERLAY(c->box), c->line);
    corner_stand(c);
    GtkGesture *drag = gtk_gesture_drag_new();
    g_signal_connect(drag, "drag-begin", G_CALLBACK(on_corner_grip), c);
    g_signal_connect(drag, "drag-update", G_CALLBACK(on_corner_pull), c);
    g_signal_connect(drag, "drag-end", G_CALLBACK(on_corner_drop), c);
    gtk_widget_add_controller(c->box, GTK_EVENT_CONTROLLER(drag));
    GtkEventController *motion = gtk_event_controller_motion_new();
    g_signal_connect(motion, "motion", G_CALLBACK(on_corner_motion), c);
    g_signal_connect(motion, "enter", G_CALLBACK(on_corner_look), c);
    g_signal_connect(motion, "leave", G_CALLBACK(on_corner_away), c);
    gtk_widget_add_controller(c->box, motion);

    // It moves at once, still unseen. A page that was hidden in between would stop its video.
    gtk_widget_set_opacity(c->box, 0);
    gtk_widget_set_can_target(c->box, FALSE);
    gtk_overlay_add_overlay(GTK_OVERLAY(UI("stage")), c->box);
    leave(GTK_WIDGET(v));
    adw_bin_set_child(ADW_BIN(c->bin), GTK_WIDGET(v));
    g_signal_connect(c->bin, "notify::child", G_CALLBACK(on_corner_left), c);
    webkit_web_view_call_async_javascript_function(v, "return globalThis.ichorCorner ? ichorCorner.ask(wide, zoom) : 'null'", -1,
        g_variant_new_parsed("{'wide': <%i>, 'zoom': <%d>}", c->wide, webkit_web_view_get_zoom_level(v)), PAGE_WORLD, NULL, NULL, on_corner_asked, NULL);
}

// Puts the card away, and its video goes on behind the other tabs.
void ic_corner_away(void) {
    if (trying) corner_end(trying);
    if (cornered) corner_end(cornered);
}

// The page says what its lifted video does.
static void on_corner_said(WebKitUserContentManager *content, JSCValue *said, gpointer id) {
    (void)content;
    WebKitWebView *v = VIEW(ID(id));
    Corner *c = v ? corner_of(v) : NULL;
    if (!c || !c->there) return;
    if (jsc_value_is_array(said)) {
        g_autofree char *text = jsc_value_to_json(said, 0);
        g_autoptr(JSCValue) third = jsc_value_object_get_property_at_index(said, 2);
        if (jsc_value_is_undefined(third)) {
            g_autoptr(JSCValue) at = jsc_value_object_get_property_at_index(said, 0);
            g_autoptr(JSCValue) all = jsc_value_object_get_property_at_index(said, 1);
            corner_time(c, jsc_value_to_double(at), jsc_value_to_double(all));
            return;
        }
        g_autoptr(JSCValue) again = jsc_value_new_string(jsc_value_get_context(said), text);
        corner_fits(c, again);
        return;
    }
    g_autofree char *what = jsc_value_to_string(said);
    if (!strcmp(what, "gone")) corner_end(c);
    else corner_state(c, !strcmp(what, "paused"));
}

// Another page is there, and it has nothing to do with the video.
static void corner_moved_on(WebKitWebView *v) {
    Corner *c = corner_of(v);
    if (c && c->there) { c->there = FALSE; corner_end(c); }
}
