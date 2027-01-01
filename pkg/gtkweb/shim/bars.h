// The sidebar and the top bar: which side they are on, when they hide, and how they come back.
// A hidden bar waits past its edge and floats over the page while the pointer visits. The page never changes size for it.
#define FRAME ADW_TOOLBAR_VIEW(UI("frame"))

enum { EDGE = 4, OPEN_MS = 110, SHUT_MS = 220, LINGER_MS = 900 };
enum { NARROWEST = 190, WIDEST = 480, GRIP = 6 };  // how wide the sidebar can be pulled, and where to grab it

typedef struct {
    guint timer;
    gboolean opening;   // what the timer will do
    gboolean visiting;  // it is out only because the pointer is there
} Bar;

static Bar side_bar, top_bar;
static guint rail_mode;  // 0 icons and names, 1 icons, 2 hidden
static int rail_width;   // 0 is the usual one
static gboolean on_right, zen, cinema, one_bar, allow_reveal = TRUE;
static gboolean two_pages;  // see split.h
static guint open_menus;
static double last_x, last_y, step_x, step_y;

static gboolean compact_rail(void) { return rail_mode == 1; }

// Only the page: Zen mode, fullscreen, or a video that asked for the whole screen.
static gboolean page_only(void) { return zen || cinema || gtk_window_is_fullscreen(GTK_WINDOW(UI("window"))); }

// Which edge the sidebar is really at. In right-to-left languages everything is mirrored once more.
static gboolean at_right(void) { return on_right != (gtk_widget_get_direction(UI("window")) == GTK_TEXT_DIR_RTL); }

static gboolean small_window(void) { return adw_window_get_current_breakpoint(ADW_WINDOW(UI("window"))) != NULL; }

// Address and buttons are in the sidebar, and there is no top bar. An icon rail has no room for them, and a small
// window has no lasting sidebar, so both keep the top bar.
static gboolean all_in_side(void) { return one_bar && rail_mode != 1 && !small_window(); }

static gboolean floats(Bar *b) {
    return b == &side_bar ? gtk_widget_has_css_class(UI("side"), "float") : adw_toolbar_view_get_extend_content_to_top_edge(FRAME);
}

static gboolean is_out(Bar *b) {
    return b == &side_bar ? gtk_widget_get_can_target(UI("side")) : adw_toolbar_view_get_reveal_top_bars(FRAME);
}

static void set_class(GtkWidget *w, const char *name, gboolean on) {
    if (on) gtk_widget_add_css_class(w, name);
    else gtk_widget_remove_css_class(w, name);
}

static void put_out(Bar *b, gboolean out) {
    if (b == &top_bar) { adw_toolbar_view_set_reveal_top_bars(FRAME, out); return; }
    // The style sheet slides it in and out. Off screen it takes no clicks and no focus.
    GtkWidget *side = UI("side");
    if (!out) side_bar.visiting = FALSE;
    set_class(side, "out", out);
    gtk_widget_set_can_target(side, out);
    gtk_widget_set_can_focus(side, out);
    gboolean folded = floats(&side_bar) || !out;
    gtk_widget_set_visible(UI("unfold"), folded);
    gtk_widget_set_visible(UI("plus"), folded);
}

int32_t ic_rail_visible(void) { return is_out(&side_bar); }
int32_t ic_bar_visible(void) { return is_out(&top_bar); }
// Whether the sidebar floats for now, so showing it changes no setting.
int32_t ic_narrow(void) { return rail_mode != 2 && floats(&side_bar); }

static void stop(Bar *b) { g_clear_handle_id(&b->timer, g_source_remove); }

// In the icon rail everything marked "wide" is hidden and everything marked "mid" sits in the middle.
static void sync_wide(GtkWidget *w) {
    gboolean mini = compact_rail();
    if (gtk_widget_has_css_class(w, "wide")) gtk_widget_set_visible(w, !mini);
    if (gtk_widget_has_css_class(w, "mid")) gtk_widget_set_halign(w, mini ? GTK_ALIGN_CENTER : GTK_ALIGN_FILL);
    for (GtkWidget *c = gtk_widget_get_first_child(w); c; c = gtk_widget_get_next_sibling(c)) sync_wide(c);
}

static gboolean show_controls(const char *name, gboolean here) {
    gboolean some = here && !gtk_window_controls_get_empty(GTK_WINDOW_CONTROLS(UI(name)));
    gtk_widget_set_visible(UI(name), some);
    return some;
}

static void relocate(void);

static void place(const char *name, const char *box, const char *after) {
    GtkWidget *w = UI(name), *to = UI(box), *now = gtk_widget_get_parent(w), *before = after ? UI(after) : NULL;
    if (now == to) { gtk_box_reorder_child_after(GTK_BOX(to), w, before); return; }
    g_object_ref(w);
    if (now) gtk_box_remove(GTK_BOX(now), w);
    gtk_box_insert_child_after(GTK_BOX(to), w, before);
    g_object_unref(w);
}

// The same buttons serve in either bar.
static void place_tools(gboolean side) {
    if (side) {
        place("menu", "brand_line", "side_start");
        place("fold", "brand_line", "menu");
        place("spring", "brand_line", "fold");
        place("back", "brand_line", "spring");
        place("forward", "brand_line", "back");
        place("reload", "brand_line", "forward");
        place("address", "site_line", NULL);
        place("shield", "site_line", "address");
    } else {
        place("back", "bar", "bar_start");
        place("forward", "bar", "back");
        place("reload", "bar", "forward");
        place("address", "address_space", NULL);
        place("shield", "bar", "address_space");
        place("menu", "bar", "plus");
        // The buttons that show and hide the sidebar stay next to it.
        place("unfold", "bar", on_right ? "menu" : "bar_start");
        place("fold", "brand_line", on_right ? "side_start" : "brand_name");
    }
    gtk_box_set_spacing(GTK_BOX(UI("brand_line")), side ? 1 : 8);
    gtk_widget_set_hexpand(UI("address"), side);
    gtk_widget_set_halign(UI("address_line"), side ? GTK_ALIGN_START : GTK_ALIGN_CENTER);
    gtk_widget_set_visible(UI("site_line"), side);
    gtk_widget_set_visible(UI("spring"), side);
    // The menu opens over the page, not out of the window.
    gtk_widget_set_halign(UI("main_menu"), side && !at_right() ? GTK_ALIGN_START : GTK_ALIGN_END);
    gtk_widget_set_halign(UI("files_panel"), at_right() ? GTK_ALIGN_END : GTK_ALIGN_START);
}

static int side_width(void) { return compact_rail() ? 56 : rail_width ? rail_width : 230; }

static void lay_out(void) {
    stop(&side_bar);
    stop(&top_bar);
    side_bar.visiting = top_bar.visiting = FALSE;
    gboolean mini = compact_rail(), alone = page_only(), right = at_right(), side = all_in_side();
    gboolean over = alone || rail_mode == 2 || (small_window() && !mini);
    set_class(UI("side"), "compact", mini);
    set_class(UI("side"), "float", over);
    set_class(UI("side"), "right", right);
    set_class(UI("side"), "all", side);
    set_class(UI("bar"), "float", alone);
    sync_wide(UI("side"));
    GtkOrientation along = mini ? GTK_ORIENTATION_VERTICAL : GTK_ORIENTATION_HORIZONTAL;
    gtk_orientable_set_orientation(GTK_ORIENTABLE(UI("foot")), along);
    gtk_orientable_set_orientation(GTK_ORIENTABLE(UI("switcher")), along);

    const char *icon = right ? "panel-right" : "panel-left";
    set_icon(UI("fold"), icon);
    set_icon(UI("unfold"), icon);
    place_tools(side);
    gtk_widget_set_tooltip_text(UI("fold"), mini || over ? "Hide tabs  ·  Ctrl+S" : "Compact tabs  ·  Ctrl+Shift+S");

    // The window's own buttons belong in its corners, whichever bar is there.
    gboolean corner = !over && !mini;
    show_controls("bar_start", !side && !(corner && !on_right));
    show_controls("bar_end", !side && !(corner && on_right));
    show_controls("side_start", side || (corner && !on_right));
    gboolean crowded = show_controls("side_end", side || (corner && on_right));
    gtk_widget_set_visible(UI("symbol"), !mini && !side && !crowded);
    gtk_widget_set_visible(UI("brand_name"), !mini && !side);

    gtk_widget_set_halign(UI("side"), on_right ? GTK_ALIGN_END : GTK_ALIGN_START);
    gtk_widget_set_size_request(UI("side"), side_width(), -1);
    gtk_box_reorder_child_after(GTK_BOX(UI("split")), UI("berth"), on_right ? UI("frame") : NULL);
    gtk_widget_set_visible(UI("berth"), !over);
    put_out(&side_bar, !over);
    adw_toolbar_view_set_extend_content_to_top_edge(FRAME, alone || side);
    adw_toolbar_view_set_reveal_top_bars(FRAME, !alone && !side);
    relocate();
}

void ic_layout(uint32_t mode, int32_t right, int32_t alone, int32_t reveal, int32_t together, uint32_t width) {
    rail_mode = MIN(mode, 2);
    rail_width = width ? CLAMP((int)width, NARROWEST, WIDEST) : 0;
    one_bar = together != 0;
    on_right = right != 0;
    zen = alone != 0;
    allow_reveal = reveal != 0;
    lay_out();
}

// 1 show, 0 hide, -1 the other of the two, 2 a tab was chosen: a sidebar that was called for has done its work.
void ic_sidebar(int32_t show) {
    if (show == 2) {
        if (floats(&side_bar) && !side_bar.visiting) put_out(&side_bar, FALSE);
        return;
    }
    stop(&side_bar);
    side_bar.visiting = FALSE;
    put_out(&side_bar, show < 0 ? !is_out(&side_bar) : show);
}

// ---------------------------------------------------------------- the pointer at an edge

// Something that hangs from a bar is open, so the bar has to stay.
static gboolean in_use(void) {
    return open_menus || gtk_menu_button_get_active(GTK_MENU_BUTTON(UI("menu"))) ||
           gtk_menu_button_get_active(GTK_MENU_BUTTON(UI("downloads"))) ||
           gtk_menu_button_get_active(GTK_MENU_BUTTON(UI("shield"))) || adw_window_get_visible_dialog(ADW_WINDOW(UI("window")));
}

static gboolean may_visit(Bar *b) {
    return floats(b) && !cinema && (b == &top_bar ? !all_in_side() : allow_reveal || page_only());
}

static gboolean visit(gpointer data) {
    Bar *b = data;
    if (!b->opening && b->visiting && in_use()) return G_SOURCE_CONTINUE;
    b->timer = 0;
    if (b->opening && may_visit(b) && !is_out(b) && !in_use()) {
        b->visiting = TRUE;
        put_out(b, TRUE);
    } else if (!b->opening && b->visiting) {
        b->visiting = FALSE;
        if (floats(b)) put_out(b, FALSE);
    }
    return G_SOURCE_REMOVE;
}

static void soon(Bar *b, gboolean open, guint ms) {
    if (b->timer && b->opening == open) return;
    stop(b);
    b->opening = open;
    b->timer = g_timeout_add(ms, visit, b);
}

// Brings a hidden bar out for something that is about to open from it. It leaves again after that closes.
static void call_bar(Bar *b) {
    if (!floats(b) || is_out(b)) return;
    b->visiting = TRUE;
    put_out(b, TRUE);
    soon(b, FALSE, LINGER_MS);
}

static double side_depth(void) { return gtk_widget_get_width(UI("side")) + 28; }

static double from_side(double x) { return at_right() ? gtk_widget_get_width(UI("window")) - 1 - x : x; }

// `from`: how far the pointer is from the bar's edge. `depth`: how far the bar reaches when it is out.
static void approach(Bar *b, double from, double depth, gboolean closed_off) {
    if (!may_visit(b)) return;
    if (is_out(b)) {
        if (!b->visiting) return;
        if (from > depth) soon(b, FALSE, SHUT_MS);
        else stop(b);
    } else if (from <= EDGE && !closed_off) soon(b, TRUE, OPEN_MS);
    else if (b->opening) stop(b);
}

// ---------------------------------------------------------------- pulling the sidebar wider or narrower

static gboolean pulling;

static gboolean on_grip(double x) {
    double width = gtk_widget_get_width(UI("side"));
    return at_right() ? x < GRIP : x > width - GRIP;
}

static void pull_to(double x) {
    double width = from_side(x) + 1 - (floats(&side_bar) ? 8 : 0);
    // Pulled almost shut, it becomes the icon rail; pulled out again, it is itself again.
    gboolean mini = width < 130;
    if (mini != compact_rail()) { push(EV_PREF, 0, 5, mini, NULL); return; }
    if (mini) return;
    rail_width = CLAMP((int)width, NARROWEST, WIDEST);
    gtk_widget_set_size_request(UI("side"), rail_width, -1);
}

static void on_grip_press(GtkGestureClick *g, int count, double x, double y, gpointer data) {
    (void)y; (void)data;
    if (!on_grip(x)) { gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_DENIED); return; }
    gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_CLAIMED);
    pulling = count == 1;
    if (count == 2) push(EV_PREF, 0, 10, 0, NULL);
}

static void on_grip_release(GtkGesture *g, GdkEventSequence *s, gpointer data) {
    (void)g; (void)s; (void)data;
    if (pulling && !compact_rail() && rail_width) push(EV_PREF, 0, 10, rail_width, NULL);
    pulling = FALSE;
}

static void on_grip_hover(GtkEventControllerMotion *m, double x, double y, gpointer data) {
    (void)m; (void)y; (void)data;
    gtk_widget_set_cursor_from_name(UI("side"), pulling || on_grip(x) ? "col-resize" : NULL);
}

// ---------------------------------------------------------------- the pointer, anywhere in the window

static void on_pointer(GtkEventControllerMotion *motion, double x, double y, gpointer data) {
    (void)data;
    step_x = x - last_x;
    step_y = y - last_y;
    last_x = x;
    last_y = y;
    if (pulling) { pull_to(x); return; }
    // A held button is a drag, a selection or the page's scrollbar, not a visit.
    GdkModifierType state = gtk_event_controller_get_current_event_state(GTK_EVENT_CONTROLLER(motion));
    gboolean dragging = (state & (GDK_BUTTON1_MASK | GDK_BUTTON2_MASK | GDK_BUTTON3_MASK)) != 0;
    double side = from_side(x);
    approach(&side_bar, side, side_depth(), dragging);
    approach(&top_bar, y, adw_toolbar_view_get_top_bar_height(FRAME) + 12, dragging || (is_out(&side_bar) && side < side_depth()));
}

// A quick pointer can pass an edge without touching it. The bar comes out for a moment, ready for its return.
static void left_past(Bar *b, gboolean past) {
    if (is_out(b)) { if (b->visiting) soon(b, FALSE, LINGER_MS); return; }
    stop(b);
    if (!past || !may_visit(b) || in_use()) return;
    b->visiting = TRUE;
    put_out(b, TRUE);
    soon(b, FALSE, LINGER_MS);
}

static void on_pointer_left(GtkEventControllerMotion *motion, gpointer data) {
    (void)motion; (void)data;
    left_past(&side_bar, from_side(last_x + 2 * step_x) <= 0 && step_x != 0);
    left_past(&top_bar, last_y + 2 * step_y <= 0 && step_y != 0);
}

// What pages did since the last click or key press. More than one of a kind is not what the person asked for.
static guint windows_opened, files_started, apps_asked, pages_printed;
static guint popup_input_turn, popup_input_view;
static gint64 popup_input_at;

// Which of the places for pages holds a widget: the card in front of them, or one of the two. With only one page there is no doubt.
static GtkWidget *page_place(GtkWidget *w) {
    GtkWidget *one = UI("pages"), *two = UI("pages_side"), *card = UI("peek_page");
    if (gtk_widget_is_visible(card)) return card;
    if (!two_pages) return gtk_widget_get_visible(one) ? one : two;
    return w && gtk_widget_is_ancestor(w, one) ? one : w && gtk_widget_is_ancestor(w, two) ? two : NULL;
}

static void person_acted(GtkWidget *where) {
    windows_opened = files_started = apps_asked = pages_printed = 0;
    GtkWidget *place = page_place(where), *page = place ? gtk_stack_get_visible_child(GTK_STACK(place)) : NULL;
    ++popup_input_turn;
    popup_input_view = page && where && (page == where || gtk_widget_is_ancestor(where, page))
        ? ID(g_object_get_data(G_OBJECT(page), "ic-id")) : 0;
    popup_input_at = g_get_monotonic_time();
    if (page) g_object_set_data(G_OBJECT(page), "ic-acted", page);
}

// A click on the page sends away a sidebar that a key or button called. The page still gets the click.
static void on_page_press(GtkGestureClick *g, int count, double x, double y, gpointer data) {
    (void)count; (void)data;
    GtkWidget *stage = gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(g));
    GtkWidget *hit = gtk_widget_pick(stage, x, y, GTK_PICK_DEFAULT);
    person_acted(hit);
    GtkWidget *place = page_place(hit);
    if (two_pages && place && place != UI("peek_page")) push(EV_TURNED, 0, place == UI("pages_side"), 0, NULL);
    if (floats(&side_bar) && is_out(&side_bar) && !side_bar.visiting) put_out(&side_bar, FALSE);
    // The two buttons at the thumb. Some mice send them as 10 and 11.
    guint button = gtk_gesture_single_get_current_button(GTK_GESTURE_SINGLE(g));
    if (button < 8 || button > 11) return;
    gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_CLAIMED);
    push(EV_KEY, 0, button == 8 || button == 11 ? GDK_KEY_Left : GDK_KEY_Right, GDK_ALT_MASK, NULL);
}

static void relay(gpointer object, GParamSpec *spec, gpointer data) {
    (void)object; (void)spec; (void)data;
    lay_out();
}

// ---------------------------------------------------------------- whose page it is

// With no address in sight, a small sign tells the site's real name for a moment whenever another one comes up.
static guint sign_timer;

static gboolean hide_sign(gpointer data) {
    (void)data;
    sign_timer = 0;
    gtk_revealer_set_reveal_child(GTK_REVEALER(UI("site_sign")), FALSE);
    return G_SOURCE_REMOVE;
}

static void show_sign(const char *name, gboolean secure) {
    static char *last;
    gboolean same = g_strcmp0(name, last) == 0;
    g_free(last);
    last = g_strdup(name);
    if (same || !page_only() || cinema || !*name) return;
    gtk_label_set_text(GTK_LABEL(UI("site_name")), name);
    set_icon(UI("site_lock"), secure ? "lock" : "triangle-exclamation-point");
    set_class(UI("site_sign"), "caution", !secure);
    gtk_revealer_set_reveal_child(GTK_REVEALER(UI("site_sign")), TRUE);
    g_clear_handle_id(&sign_timer, g_source_remove);
    sign_timer = g_timeout_add(secure ? 1800 : 3000, hide_sign, NULL);
}

// ---------------------------------------------------------------- video on the whole screen

static WebKitWebView *whole;  // the page that fills it
static gboolean filled_before;  // the window filled the screen without it
static GWeakRef left;  // a page that still thinks it does

static void cinema_over(gpointer data) {
    (void)data;
    if (cinema) return;
    set_class(UI("peek_page"), "whole", FALSE);
    gtk_widget_set_visible(UI("peek_tools"), TRUE);
    if (two_pages) {
        gtk_widget_set_visible(UI("pages"), TRUE);
        gtk_widget_set_visible(UI("pages_side"), TRUE);
        set_class(UI("duo"), "split", TRUE);
    }
    if (!filled_before) gtk_window_unfullscreen(GTK_WINDOW(UI("window")));
    lay_out();
    g_autoptr(GObject) page = g_weak_ref_get(&left);
    if (page) webkit_web_view_evaluate_javascript(WEBKIT_WEB_VIEW(page), "document.fullscreenElement&&document.exitFullscreen()", -1, PAGE_WORLD, NULL, NULL, NULL, NULL);
}

// A page that is closed, breaks down or goes behind another one says nothing about it, and without this the bars would stay
// away for good. The rest has to wait, as this may come in the middle of a layout.
static void leave_cinema(WebKitWebView *v) {
    if (v != whole) return;
    g_signal_handlers_disconnect_by_func(v, leave_cinema, NULL);
    whole = NULL;
    cinema = FALSE;
    g_weak_ref_set(&left, v);
    g_idle_add_once(cinema_over, NULL);
}

static gboolean on_cinema(WebKitWebView *v, gpointer on) {
    if (!on && v != whole) return FALSE;
    if (whole) g_signal_handlers_disconnect_by_func(whole, leave_cinema, NULL);
    else filled_before = gtk_window_is_fullscreen(GTK_WINDOW(UI("window")));
    whole = on ? v : NULL;
    if (on) g_signal_connect(v, "unmap", G_CALLBACK(leave_cinema), NULL);
    cinema = on != NULL;
    set_class(UI("peek_page"), "whole", cinema);
    gtk_widget_set_visible(UI("peek_tools"), !cinema);
    // The page beside it makes room.
    if (two_pages) {
        gtk_widget_set_visible(gtk_widget_get_parent(GTK_WIDGET(v)) == UI("pages") ? UI("pages_side") : UI("pages"), !cinema);
        set_class(UI("duo"), "split", !cinema);
    }
    lay_out();
    return FALSE;
}

static void setup_bars(void) {
    g_signal_connect(UI("window"), "notify::current-breakpoint", G_CALLBACK(relay), NULL);
    g_signal_connect(UI("window"), "notify::fullscreened", G_CALLBACK(relay), NULL);
    const char *const controls[] = {"bar_start", "bar_end", "side_start", "side_end"};
    for (guint i = 0; i < G_N_ELEMENTS(controls); i++) g_signal_connect(UI(controls[i]), "notify::empty", G_CALLBACK(relay), NULL);
    gtk_widget_set_overflow(UI("side"), GTK_OVERFLOW_HIDDEN);
    GtkEventController *motion = gtk_event_controller_motion_new();
    gtk_event_controller_set_propagation_phase(motion, GTK_PHASE_CAPTURE);
    g_signal_connect(motion, "motion", G_CALLBACK(on_pointer), NULL);
    g_signal_connect(motion, "enter", G_CALLBACK(on_pointer), NULL);
    g_signal_connect(motion, "leave", G_CALLBACK(on_pointer_left), NULL);
    gtk_widget_add_controller(UI("window"), motion);
    GtkGesture *grip = gtk_gesture_click_new();
    gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(grip), GTK_PHASE_CAPTURE);
    g_signal_connect(grip, "pressed", G_CALLBACK(on_grip_press), NULL);
    g_signal_connect(grip, "end", G_CALLBACK(on_grip_release), NULL);
    gtk_widget_add_controller(UI("side"), GTK_EVENT_CONTROLLER(grip));
    GtkEventController *hover = gtk_event_controller_motion_new();
    g_signal_connect(hover, "motion", G_CALLBACK(on_grip_hover), NULL);
    gtk_widget_add_controller(UI("side"), hover);
    GtkGesture *press = gtk_gesture_click_new();
    gtk_gesture_single_set_button(GTK_GESTURE_SINGLE(press), 0);
    gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(press), GTK_PHASE_CAPTURE);
    g_signal_connect(press, "pressed", G_CALLBACK(on_page_press), NULL);
    gtk_widget_add_controller(UI("stage"), GTK_EVENT_CONTROLLER(press));
}
