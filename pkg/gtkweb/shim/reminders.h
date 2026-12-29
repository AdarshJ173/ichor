// The task page uses local calendar days. The helper waits for an absolute
// instant, so a suspend or a clock change doesn't turn a ten-minute wait into hours.
int64_t ic_local_minutes(int64_t stamp) {
    g_autoptr(GDateTime) time = g_date_time_new_from_unix_local(stamp);
    if (!time) return 0;
    return (stamp + g_date_time_get_utc_offset(time) / G_USEC_PER_SEC) / 60;
}

int64_t ic_at_time(int64_t day, int64_t minute) {
    if (day < 1 || day > 2900000 || minute < 0 || minute > 1439) return 0;
    g_autoptr(GDateTime) date = g_date_time_new_from_unix_utc(day * 86400);
    if (!date) return 0;
    g_autoptr(GDateTime) time = g_date_time_new_local(g_date_time_get_year(date), g_date_time_get_month(date),
        g_date_time_get_day_of_month(date), minute / 60, minute % 60, 0);
    if (!time || g_date_time_get_hour(time) * 60 + g_date_time_get_minute(time) != minute) return 0;
    return g_date_time_to_unix(time);
}

int64_t ic_ticket(void) {
    static gint64 previous;
    gint64 now = g_get_real_time();
    previous = MAX(previous + 1, now);
    return previous;
}

static void receipts_changed(GFileMonitor *monitor, GFile *file, GFile *other, GFileMonitorEvent event, gpointer data) {
    (void)monitor; (void)event; (void)data;
    g_autofree char *name = g_file_get_basename(file);
    g_autofree char *to = other ? g_file_get_basename(other) : NULL;
    if (g_strcmp0(name, "reminders.json") == 0 || g_strcmp0(to, "reminders.json") == 0) push(EV_RECEIPTS, 0, 0, 0, NULL);
}

void ic_watch_reminders(void) {
    static GFileMonitor *watch;
    if (watch) return;
    g_autoptr(GFile) dir = g_file_new_for_path(data_dir);
    watch = g_file_monitor_directory(dir, G_FILE_MONITOR_WATCH_MOVES, NULL, NULL);
    if (watch) g_signal_connect(watch, "changed", G_CALLBACK(receipts_changed), NULL);
}

typedef struct {
    uint32_t task;
    GtkPopover *box;
    GtkCalendar *day;
    GtkSpinButton *hour, *minute;
    GtkDropDown *period;
    GtkLabel *warning;
} ReminderPicker;

enum { IN_TEN = 240, IN_HOUR, TOMORROW, REMOVE_TIME, SAVE_TIME, PICK_HOUR, PICK_MINUTE, PICK_PERIOD };
static GtkPopover *open_picker;

static void picker_closed(GtkPopover *p, gpointer data) {
    (void)data;
    if (open_picker != p) return;
    open_picker = NULL;
    for (guint n = IN_TEN; n <= PICK_PERIOD; n++) g_hash_table_remove(g_objects, DATA(n));
}

static void picker_answer(GtkButton *button, gpointer data) {
    ReminderPicker *r = data;
    guint choice = ID(g_object_get_data(G_OBJECT(button), "choice"));
    gint64 now = ic_now(), stamp = 0;
    if (choice == IN_TEN || choice == IN_HOUR) stamp = now + (choice == IN_TEN ? 600 : 3600);
    else if (choice == TOMORROW) stamp = ic_at_time(ic_today() + 1, 540);
    else if (choice == SAVE_TIME) {
        gtk_spin_button_update(r->hour);
        gtk_spin_button_update(r->minute);
        guint h = gtk_spin_button_get_value_as_int(r->hour) % 12 + 12 * gtk_drop_down_get_selected(r->period);
        guint m = gtk_spin_button_get_value_as_int(r->minute);
        g_autoptr(GDateTime) d = gtk_calendar_get_date(r->day);
        gint64 day = ic_local_minutes(g_date_time_to_unix(d)) / 1440;
        stamp = ic_at_time(day, h * 60 + m);
    }
    if (choice != REMOVE_TIME && stamp <= now) {
        gtk_label_set_text(r->warning, stamp ? "Choose a time in the future." : "That local time does not exist.");
        gtk_widget_set_visible(GTK_WIDGET(r->warning), TRUE);
        return;
    }
    push(EV_REMIND, r->task, stamp, 0, NULL);
    gtk_popover_popdown(r->box);
}

static GtkWidget *picker_button(ReminderPicker *r, GtkWidget *row, guint id, const char *title) {
    GtkWidget *button = gtk_button_new_with_label(title);
    gtk_widget_set_hexpand(button, TRUE);
    gtk_box_append(GTK_BOX(row), button);
    g_object_set_data(G_OBJECT(button), "choice", DATA(id));
    g_signal_connect(button, "clicked", G_CALLBACK(picker_answer), r);
    put(id, button);
    return button;
}

static gboolean two_digits(GtkSpinButton *spin, gpointer data) {
    (void)data;
    char text[8];
    g_snprintf(text, sizeof text, "%02d", gtk_spin_button_get_value_as_int(spin));
    if (strcmp(gtk_editable_get_text(GTK_EDITABLE(spin)), text)) gtk_editable_set_text(GTK_EDITABLE(spin), text);
    return TRUE;
}

static GtkSpinButton *picker_spin(GtkWidget *row, guint id, int lo, int hi, int value, const char *name) {
    GtkWidget *spin = gtk_spin_button_new_with_range(lo, hi, 1);
    gtk_spin_button_set_wrap(GTK_SPIN_BUTTON(spin), TRUE);
    gtk_editable_set_width_chars(GTK_EDITABLE(spin), 2);
    gtk_editable_set_max_width_chars(GTK_EDITABLE(spin), 2);
    gtk_widget_set_tooltip_text(spin, name);
    if (id == PICK_MINUTE) g_signal_connect(spin, "output", G_CALLBACK(two_digits), NULL);
    gtk_spin_button_set_value(GTK_SPIN_BUTTON(spin), value);
    gtk_box_append(GTK_BOX(row), spin);
    put(id, spin);
    return GTK_SPIN_BUTTON(spin);
}

void ic_remind(uint32_t anchor, uint32_t task, int64_t previous, int64_t due) {
    if (!WIDGET(anchor) || !gtk_widget_get_mapped(WIDGET(anchor)) || open_picker) return;
    gint64 now = ic_now();
    gint64 start = previous > now ? previous : due > ic_today() ? ic_at_time(due, 540) : ((now + 1199) / 300) * 300;
    g_autoptr(GDateTime) current = g_date_time_new_from_unix_local(start);
    if (!current) return;
    ReminderPicker *r = g_new0(ReminderPicker, 1);
    r->task = task;
    r->box = GTK_POPOVER(gtk_popover_new());
    open_picker = r->box;
    gtk_widget_add_css_class(GTK_WIDGET(r->box), "reminder");
    g_object_set_data_full(G_OBJECT(r->box), "picker", r, g_free);
    g_signal_connect(r->box, "closed", G_CALLBACK(picker_closed), NULL);
    GtkWidget *body = gtk_box_new(GTK_ORIENTATION_VERTICAL, 10);
    gtk_popover_set_child(r->box, body);
    GtkWidget *title = gtk_label_new("Remind me");
    gtk_label_set_xalign(GTK_LABEL(title), 0);
    gtk_widget_add_css_class(title, "heading");
    gtk_box_append(GTK_BOX(body), title);
    GtkWidget *quick = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 5);
    gtk_box_append(GTK_BOX(body), quick);
    picker_button(r, quick, IN_TEN, "In 10 min");
    picker_button(r, quick, IN_HOUR, "In 1 hour");
    picker_button(r, quick, TOMORROW, "Tomorrow 9 am");
    r->day = GTK_CALENDAR(gtk_calendar_new());
    gtk_calendar_set_date(r->day, current);
    gtk_box_append(GTK_BOX(body), GTK_WIDGET(r->day));
    GtkWidget *row = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 6);
    gtk_widget_set_halign(row, GTK_ALIGN_CENTER);
    gtk_box_append(GTK_BOX(body), row);
    int h = g_date_time_get_hour(current);
    r->hour = picker_spin(row, PICK_HOUR, 1, 12, (h + 11) % 12 + 1, "Hours");
    gtk_box_append(GTK_BOX(row), gtk_label_new(":"));
    r->minute = picker_spin(row, PICK_MINUTE, 0, 59, g_date_time_get_minute(current), "Minutes");
    const char *periods[] = {"AM", "PM", NULL};
    r->period = GTK_DROP_DOWN(gtk_drop_down_new_from_strings(periods));
    gtk_drop_down_set_selected(r->period, h / 12);
    gtk_box_append(GTK_BOX(row), GTK_WIDGET(r->period));
    put(PICK_PERIOD, r->period);
    r->warning = GTK_LABEL(gtk_label_new(NULL));
    gtk_widget_add_css_class(GTK_WIDGET(r->warning), "error");
    gtk_widget_set_visible(GTK_WIDGET(r->warning), FALSE);
    gtk_box_append(GTK_BOX(body), GTK_WIDGET(r->warning));
    GtkWidget *actions = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 8);
    gtk_box_append(GTK_BOX(body), actions);
    if (previous) picker_button(r, actions, REMOVE_TIME, "Remove");
    gtk_widget_add_css_class(picker_button(r, actions, SAVE_TIME, "Set reminder"), "suggested-action");
    pop_at(r->box, anchor, -1, -1, 0);
}
