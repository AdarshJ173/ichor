// The bar above a page continues the colour of the page's upper edge, which ui/top.js reports. What is written on the bar
// is always dark enough or light enough to read, whatever colour a page chooses.
static gboolean dye_on = TRUE;

static double channel(double v) { return v <= .04045 ? v / 12.92 : pow((v + .055) / 1.055, 2.4); }

static double light_of(const double c[3]) { return .2126 * channel(c[0]) + .7152 * channel(c[1]) + .0722 * channel(c[2]); }

static double contrast(const double a[3], const double b[3]) {
    double x = light_of(a), y = light_of(b);
    return (MAX(x, y) + .05) / (MIN(x, y) + .05);
}

static void dye(void) {
    static GtkCssProvider *sheet;
    static guint now;  // the colour plus one, or 0 for none
    WebKitWebView *v = VIEW(whereabouts.id);
    guint want = dye_on && v && !two_pages ? ID(g_object_get_data(G_OBJECT(v), "ic-top")) : 0;
    set_class(UI("bar"), "dyed", want != 0);
    if (!want || want == now) return;
    now = want;
    guint rgb = want - 1;
    double page[3] = { (rgb >> 16 & 255) / 255., (rgb >> 8 & 255) / 255., (rgb & 255) / 255. };
    double black[3] = { .09, .09, .09 }, white[3] = { 1, 1, 1 }, pure[3] = { 0, 0, 0 }, dim[3];
    double *ink = contrast(page, white) >= contrast(page, black) ? white : black;
    if (contrast(page, ink) < 4.5) ink = contrast(page, white) >= contrast(page, pure) ? white : pure;
    for (double part = .36;; part -= .06) {
        part = MAX(part, 0);
        for (int i = 0; i < 3; i++) dim[i] = ink[i] + (page[i] - ink[i]) * part;
        if (part <= 0 || contrast(page, dim) >= 4.5) break;
    }
    #define HEX(c) (int)(c[0] * 255 + .5), (int)(c[1] * 255 + .5), (int)(c[2] * 255 + .5)
    g_autofree char *css = g_strdup_printf("window.ichor .bar.dyed:not(.float) { --bar: #%02x%02x%02x; --bar-ink: #%02x%02x%02x; --bar-dim: #%02x%02x%02x; }",
                                           HEX(page), HEX(ink), HEX(dim));
    #undef HEX
    if (!sheet) {
        sheet = gtk_css_provider_new();
        gtk_style_context_add_provider_for_display(gdk_display_get_default(), GTK_STYLE_PROVIDER(sheet), GTK_STYLE_PROVIDER_PRIORITY_APPLICATION + 1);
    }
    gtk_css_provider_load_from_string(sheet, css);
}

static void on_top(WebKitUserContentManager *content, JSCValue *said, gpointer id) {
    (void)content;
    WebKitWebView *v = VIEW(ID(id));
    double rgb = jsc_value_is_number(said) ? jsc_value_to_double(said) : -1;
    if (!v) return;
    g_object_set_data(G_OBJECT(v), "ic-top", GUINT_TO_POINTER(rgb >= 0 && rgb <= 0xFFFFFF ? (guint)rgb + 1 : 0));
    if (whereabouts.id == ID(id)) dye();
}

void ic_dye(int32_t on) {
    dye_on = on != 0;
    dye();
}
