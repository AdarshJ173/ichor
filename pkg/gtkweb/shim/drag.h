// Picking something up with the pointer and putting it down somewhere else in the window. Both ends say which kind of
// thing they mean, so a task never lands between tabs. Where it would land is shown with a style class, which moves nothing.
static guint held, held_kind;    // what is in the hand
static GtkWidget *near_child;    // the neighbor that shows where it would go
static const char *near_side;
static double grip_x, grip_y;

// A type of our own: no page and no other program understands it.
static GType held_type(void) {
    static GType type;
    if (!type) type = g_pointer_type_register_static("IcHeld");
    return type;
}

static void unmark(void) {
    if (near_child) { gtk_widget_remove_css_class(near_child, near_side); g_object_unref(near_child); }
    near_child = NULL;
}

static void mark_near(GtkWidget *w, const char *side) {
    if (near_child == w && near_side == side) return;
    unmark();
    near_child = g_object_ref(w);
    near_side = side;
    gtk_widget_add_css_class(w, side);
}

static GdkContentProvider *on_grab(GtkDragSource *s, double x, double y, gpointer id) {
    (void)s;
    grip_x = x;
    grip_y = y;
    return gdk_content_provider_new_typed(held_type(), id);
}

static void on_lifted(GtkDragSource *s, GdkDrag *drag, gpointer id) {
    (void)drag;
    GtkWidget *w = gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(s));
    held = ID(id);
    held_kind = ID(g_object_get_data(G_OBJECT(s), "ic-kind"));
    // The picture is taken before the original fades.
    g_autoptr(GdkPaintable) live = gtk_widget_paintable_new(w);
    g_autoptr(GdkPaintable) picture = gdk_paintable_get_current_image(live);
    gtk_drag_source_set_icon(s, picture, (int)grip_x, (int)grip_y);
    gtk_widget_add_css_class(w, "held");
    push(EV_DRAG, held, 1, 0, NULL);
}

static void on_landed(GtkDragSource *s, GdkDrag *drag, gboolean moved, gpointer id) {
    (void)drag; (void)moved;
    gtk_widget_remove_css_class(gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(s)), "held");
    unmark();
    held = held_kind = 0;
    push(EV_DRAG, ID(id), 0, 0, NULL);
}

// Lets a widget be picked up.
void ic_drag(uint32_t id, uint32_t kind) {
    GtkWidget *w = WIDGET(id);
    if (!w) return;
    GtkDragSource *s = gtk_drag_source_new();
    gtk_drag_source_set_actions(s, GDK_ACTION_MOVE);
    // Before the buttons inside it, which would take the press for a click.
    gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(s), GTK_PHASE_CAPTURE);
    g_object_set_data(G_OBJECT(s), "ic-kind", DATA(kind));
    g_signal_connect(s, "prepare", G_CALLBACK(on_grab), DATA(id));
    g_signal_connect(s, "drag-begin", G_CALLBACK(on_lifted), DATA(id));
    g_signal_connect(s, "drag-end", G_CALLBACK(on_landed), DATA(id));
    gtk_widget_add_controller(w, GTK_EVENT_CONTROLLER(s));
}

// A file, for other programs and for pages that take one. It is offered as a copy, so nobody moves it away.
static GdkContentProvider *on_grab_file(GtkDragSource *s, double x, double y, gpointer unused) {
    (void)unused;
    grip_x = x;
    grip_y = y;
    const char *path = g_object_get_data(G_OBJECT(gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(s))), "ic-file");
    if (!path || !g_file_test(path, G_FILE_TEST_IS_REGULAR)) return NULL;
    g_autoptr(GFile) file = g_file_new_for_path(path);
    GSList one = { file, NULL };
    return gdk_content_provider_new_typed(GDK_TYPE_FILE_LIST, &one);
}

static gboolean shut_list_once(gpointer list) {
    gtk_popover_popdown(GTK_POPOVER(list));
    return G_SOURCE_REMOVE;
}

static void on_file_lifted(GtkDragSource *s, GdkDrag *drag, gpointer unused) {
    (void)drag; (void)unused;
    GtkWidget *w = gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(s)), *list = gtk_widget_get_ancestor(w, GTK_TYPE_POPOVER);
    g_autoptr(GdkPaintable) live = gtk_widget_paintable_new(w);
    g_autoptr(GdkPaintable) picture = gdk_paintable_get_current_image(live);
    gtk_drag_source_set_icon(s, picture, (int)grip_x, (int)grip_y);
    // An open list keeps the pointer to itself, so the page would never hear of the file. It is also in the way.
    if (list) g_idle_add_full(G_PRIORITY_DEFAULT, G_SOURCE_FUNC(shut_list_once), g_object_ref(list), g_object_unref);
}

// Lets that file be dragged out by this widget, or with no path nothing.
void ic_drag_file(uint32_t id, const uint8_t *path, size_t n) {
    GtkWidget *w = WIDGET(id);
    if (!w) return;
    if (n && !g_object_get_data(G_OBJECT(w), "ic-file")) {
        GtkDragSource *s = gtk_drag_source_new();
        gtk_drag_source_set_actions(s, GDK_ACTION_COPY);
        gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(s), GTK_PHASE_CAPTURE);
        g_signal_connect(s, "prepare", G_CALLBACK(on_grab_file), NULL);
        g_signal_connect(s, "drag-begin", G_CALLBACK(on_file_lifted), NULL);
        gtk_widget_add_controller(w, GTK_EVENT_CONTROLLER(s));
    }
    // An empty one stays, because the widget can be picked up already.
    if (n || g_object_get_data(G_OBJECT(w), "ic-file")) g_object_set_data_full(G_OBJECT(w), "ic-file", DUP(path, n), g_free);
}

// The same for tiles in rows, which are read like words.
static int32_t place_in_grid(GtkWidget *grid, double x, double y, gboolean show) {
    GtkWidget *moving = WIDGET(held), *next = NULL, *last = NULL;
    graphene_rect_t near = {0}, end = {0};
    int32_t n = 0;
    for (GtkWidget *c = gtk_widget_get_first_child(grid); c; c = gtk_widget_get_next_sibling(c)) {
        graphene_rect_t r;
        if (c == moving || !gtk_widget_get_visible(c) || !gtk_widget_compute_bounds(c, grid, &r)) continue;
        gboolean before = r.origin.y + r.size.height < y || (r.origin.y <= y && r.origin.x + r.size.width / 2 < x);
        // Children come in the order they were added, not in the one they are shown in.
        #define FIRST(a, b) ((a).origin.y < (b).origin.y || ((a).origin.y == (b).origin.y && (a).origin.x < (b).origin.x))
        if (before) { n++; if (!last || FIRST(end, r)) { last = c; end = r; } }
        else if (!next || FIRST(r, near)) { next = c; near = r; }
        #undef FIRST
    }
    if (show) mark_near(next ? next : last ? last : grid, next ? "drop-before" : last ? "drop-after" : "drop-here");
    return n;
}

// Between which children of a box a point lies. The one in the hand doesn't count. Anything else is one place, -1.
static int32_t place_at(GtkWidget *box, double x, double y, gboolean show) {
    if (GTK_IS_GRID(box)) return place_in_grid(box, x, y, show);
    if (!GTK_IS_BOX(box)) { if (show) mark_near(box, "drop-here"); return -1; }
    GtkWidget *moving = WIDGET(held), *last = NULL;
    gboolean across = gtk_orientable_get_orientation(GTK_ORIENTABLE(box)) == GTK_ORIENTATION_HORIZONTAL;
    int32_t n = 0;
    for (GtkWidget *c = gtk_widget_get_first_child(box); c; c = gtk_widget_get_next_sibling(c)) {
        graphene_rect_t r;
        if (c == moving || !gtk_widget_get_visible(c) || !gtk_widget_compute_bounds(c, box, &r)) continue;
        if (across ? x < r.origin.x + r.size.width / 2 : y < r.origin.y + r.size.height / 2) {
            if (show) mark_near(c, "drop-before");
            return n;
        }
        last = c;
        n++;
    }
    if (show && last) mark_near(last, "drop-after");
    if (show && !last) mark_near(box, "drop-here");
    return n;
}

// What doesn't belong here passes on to what is around it.
static gboolean on_offer(GtkDropTarget *t, GdkDrop *drop, gpointer kind) {
    (void)t; (void)drop;
    return held && held_kind == ID(kind);
}

static GdkDragAction on_hover(GtkDropTarget *t, double x, double y, gpointer unused) {
    (void)unused;
    place_at(gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(t)), x, y, TRUE);
    return GDK_ACTION_MOVE;
}

static void on_hover_end(GtkDropTarget *t, gpointer unused) {
    (void)t; (void)unused;
    unmark();
}

static gboolean on_drop(GtkDropTarget *t, const GValue *value, double x, double y, gpointer id) {
    (void)value;
    GtkWidget *box = gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(t));
    if (!held) return FALSE;
    push(EV_DROP, ID(id), held, place_at(box, x, y, FALSE), NULL);
    unmark();
    return TRUE;
}

// Lets things of that kind land in a box or a grid, or on anything else. EV_DROP says what came and between which children.
void ic_landing(uint32_t id, uint32_t kind) {
    GtkWidget *w = WIDGET(id);
    if (!w) return;
    GtkDropTarget *t = gtk_drop_target_new(held_type(), GDK_ACTION_MOVE);
    g_signal_connect(t, "accept", G_CALLBACK(on_offer), DATA(kind));
    g_signal_connect(t, "enter", G_CALLBACK(on_hover), NULL);
    g_signal_connect(t, "motion", G_CALLBACK(on_hover), NULL);
    g_signal_connect(t, "leave", G_CALLBACK(on_hover_end), NULL);
    g_signal_connect(t, "drop", G_CALLBACK(on_drop), DATA(id));
    gtk_widget_add_controller(w, GTK_EVENT_CONTROLLER(t));
}

// Makes these the children of a box, in this order. One that is somewhere else moves here, any other leaves.
void ic_arrange(uint32_t id, const uint32_t *ids, size_t n) {
    GtkWidget *box = WIDGET(id), *before = NULL;
    if (!box || !GTK_IS_BOX(box)) return;
    for (size_t i = 0; i < n; i++) {
        GtkWidget *c = WIDGET(ids[i]);
        if (!c || c == before) continue;
        if (gtk_widget_get_parent(c) != box) {
            leave(c);
            if (gtk_widget_get_parent(c)) continue;
            gtk_box_insert_child_after(GTK_BOX(box), c, before);
        } else if (gtk_widget_get_prev_sibling(c) != before) gtk_box_reorder_child_after(GTK_BOX(box), c, before);
        before = c;
    }
    for (GtkWidget *c = before ? gtk_widget_get_next_sibling(before) : gtk_widget_get_first_child(box), *next; c; c = next) {
        next = gtk_widget_get_next_sibling(c);
        leave(c);
    }
}

// Sets one property that is a number, a switch or a choice. Anything else, or a wrong name, does nothing.
void ic_set(uint32_t id, const uint8_t *name, size_t n, int32_t value) {
    GtkWidget *w = WIDGET(id);
    g_autofree char *property = DUP(name, n);
    GParamSpec *p = w ? g_object_class_find_property(G_OBJECT_GET_CLASS(w), property) : NULL;
    if (p && (p->flags & G_PARAM_WRITABLE) && (G_IS_PARAM_SPEC_INT(p) || G_IS_PARAM_SPEC_UINT(p) || G_IS_PARAM_SPEC_BOOLEAN(p) || G_IS_PARAM_SPEC_ENUM(p)))
        g_object_set(w, property, value, NULL);
}

// The day it is here, counted from 1 January 1970.
int64_t ic_today(void) {
    g_autoptr(GDateTime) now = g_date_time_new_now_local();
    return (g_date_time_to_unix(now) + g_date_time_get_utc_offset(now) / G_USEC_PER_SEC) / 86400;
}
