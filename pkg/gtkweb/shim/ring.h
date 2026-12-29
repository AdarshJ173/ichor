// A thin ring that fills up clockwise, in the color of the text around it. While nobody knows how far it is, a short
// piece of it goes round and round; the style sheet turns it.
typedef struct { GtkWidget widget; float part; } IcRing;
typedef struct { GtkWidgetClass widget; } IcRingClass;
static GType ic_ring_get_type(void);
G_DEFINE_FINAL_TYPE(IcRing, ic_ring, GTK_TYPE_WIDGET)

static void ic_ring_snapshot(GtkWidget *w, GtkSnapshot *s) {
    float part = ((IcRing *)w)->part, side = (float)MIN(gtk_widget_get_width(w), gtk_widget_get_height(w)), r = side / 2 - 1;
    graphene_point_t middle = GRAPHENE_POINT_INIT((float)gtk_widget_get_width(w) / 2, (float)gtk_widget_get_height(w) / 2);
    if (r <= 0) return;
    GdkRGBA color;
    gtk_widget_get_color(w, &color);
    g_autoptr(GskStroke) stroke = gsk_stroke_new(2);
    gsk_stroke_set_line_cap(stroke, GSK_LINE_CAP_ROUND);
    g_autoptr(GskPathBuilder) round = gsk_path_builder_new();
    gsk_path_builder_add_circle(round, &middle, r);
    g_autoptr(GskPath) track = gsk_path_builder_to_path(round);
    GdkRGBA faint = color;
    faint.alpha *= .2f;
    gtk_snapshot_append_stroke(s, track, stroke, &faint);
    float reach = part < 0 ? .22f : MIN(part, 1);
    if (reach <= 0) return;
    if (reach >= .999f) { gtk_snapshot_append_stroke(s, track, stroke, &color); return; }
    double angle = 2 * G_PI * reach;
    g_autoptr(GskPathBuilder) arc = gsk_path_builder_new();
    gsk_path_builder_move_to(arc, middle.x, middle.y - r);
    gsk_path_builder_svg_arc_to(arc, r, r, 0, reach > .5f, TRUE, middle.x + r * (float)sin(angle), middle.y - r * (float)cos(angle));
    g_autoptr(GskPath) path = gsk_path_builder_to_path(arc);
    gtk_snapshot_append_stroke(s, path, stroke, &color);
}

static void ic_ring_class_init(IcRingClass *c) { GTK_WIDGET_CLASS(c)->snapshot = ic_ring_snapshot; }
static void ic_ring_init(IcRing *r) { (void)r; }

// How far, in thousandths. Less than 0 means nobody knows.
void ic_ring(uint32_t id, int32_t thousandths) {
    GtkWidget *w = WIDGET(id);
    if (!w || !G_TYPE_CHECK_INSTANCE_TYPE(w, ic_ring_get_type())) return;
    float part = thousandths < 0 ? -1 : (float)thousandths / 1000;
    IcRing *ring = (IcRing *)w;
    if (ring->part == part) return;
    if (part < 0) gtk_widget_add_css_class(w, "lost");
    else gtk_widget_remove_css_class(w, "lost");
    ring->part = part;
    gtk_widget_queue_draw(w);
}
