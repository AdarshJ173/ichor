// Two pages side by side. A page lives in one of two stacks, and usually only the stack with the page in front is there.
#define GAP 8  // the handle between them, as wide in frame.css

static int first_share;  // what the left page should get, while the window has no size yet

static void house(GtkWidget *page, GtkWidget *stack) {
    if (gtk_widget_get_parent(page) != stack) {
        g_object_ref(page);
        leave(page);
        gtk_stack_add_child(GTK_STACK(stack), page);
        g_object_unref(page);
    }
    gtk_stack_set_visible_child(GTK_STACK(stack), page);
}

// One more page may lie over them, in a card. 0 takes the card away.
void ic_peek(uint32_t page) {
    GtkWidget *w = WIDGET(page);
    if (w) house(w, UI("peek_page"));
    gtk_widget_set_visible(UI("peek"), w != NULL);
    // The pointer has left the link it was on.
    gtk_revealer_set_reveal_child(GTK_REVEALER(UI("target")), FALSE);
}

// Shows one page, or two beside each other. One that is alone again stays where it is and only grows.
void ic_lay(uint32_t left, uint32_t right) {
    GtkWidget *a = WIDGET(left), *b = WIDGET(right), *one = UI("pages"), *two = UI("pages_side");
    if (!a) return;
    gboolean stays = !b && gtk_widget_get_parent(a) == two;
    house(a, stays ? two : one);
    if (b) house(b, two);
    two_pages = b != NULL;
    gtk_widget_set_visible(one, !stays);
    gtk_widget_set_visible(two, stays || b);
    set_class(UI("duo"), "split", two_pages);
    // Only cards have round corners to cut.
    gtk_widget_set_overflow(one, two_pages ? GTK_OVERFLOW_HIDDEN : GTK_OVERFLOW_VISIBLE);
    gtk_widget_set_overflow(two, two_pages ? GTK_OVERFLOW_HIDDEN : GTK_OVERFLOW_VISIBLE);
}

// What the two pages had together when they were last laid out.
static int shared_room(void) {
    int most = 0;
    g_object_get(UI("duo"), "max-position", &most, NULL);
    return most == G_MAXINT ? 0 : most;
}

// How much of it the left one has, in thousandths.
int32_t ic_shared(void) {
    int room = shared_room();
    return room ? (gtk_paned_get_position(GTK_PANED(UI("duo"))) * 1000 + room / 2) / room : 500;
}

void ic_share(int32_t part) {
    int room = shared_room();
    // The first time there is only the size of the page that was alone, without the margins two of them get.
    if (!room) room = gtk_widget_get_width(UI("duo")) - 3 * GAP;
    first_share = room > 0 ? 0 : part;
    if (room > 0 && part != ic_shared()) gtk_paned_set_position(GTK_PANED(UI("duo")), (room * part + 500) / 1000);
}

static gboolean share_now(GtkWidget *duo, GdkFrameClock *clock, gpointer data) {
    (void)clock; (void)data;
    if (first_share) gtk_paned_set_position(GTK_PANED(duo), (shared_room() * first_share + 500) / 1000);
    first_share = 0;
    return G_SOURCE_REMOVE;
}

// This comes in the middle of a layout, which would forget what is changed now.
static void on_room(GtkWidget *duo, GParamSpec *spec, gpointer data) {
    (void)spec; (void)data;
    if (first_share && shared_room()) gtk_widget_add_tick_callback(duo, share_now, NULL, NULL);
}

// Neither page can be pushed out of the window.
static void on_share(GtkPaned *duo, GParamSpec *spec, gpointer data) {
    (void)spec; (void)data;
    int room = shared_room(), now = gtk_paned_get_position(duo), fair = CLAMP(now, room / 5, room - room / 5);
    if (two_pages && room && now != fair) gtk_paned_set_position(duo, fair);
}

// The keyboard went into one of two pages. Clicks are seen in bars.h.
static void on_page_focus(GtkEventControllerFocus *f, gpointer right) {
    (void)f;
    if (two_pages) push(EV_TURNED, 0, right != NULL, 0, NULL);
}

// The line between the pages would take F6, F8 and others from them, and with them the keyboard.
static void drop_shortcuts(GtkWidget *w) {
    g_autoptr(GListModel) all = gtk_widget_observe_controllers(w);
    for (guint i = g_list_model_get_n_items(all); i > 0; i--) {
        g_autoptr(GtkEventController) c = g_list_model_get_item(all, i - 1);
        if (GTK_IS_SHORTCUT_CONTROLLER(c)) gtk_widget_remove_controller(w, c);
    }
}

static void setup_split(void) {
    drop_shortcuts(UI("duo"));
    g_signal_connect(UI("duo"), "notify::max-position", G_CALLBACK(on_room), NULL);
    g_signal_connect(UI("duo"), "notify::position", G_CALLBACK(on_share), NULL);
    const char *const sides[] = { "pages", "pages_side" };
    for (gsize i = 0; i < G_N_ELEMENTS(sides); i++) {
        GtkEventController *focus = gtk_event_controller_focus_new();
        g_signal_connect(focus, "enter", G_CALLBACK(on_page_focus), GSIZE_TO_POINTER(i));
        gtk_widget_add_controller(UI(sides[i]), focus);
    }
}
