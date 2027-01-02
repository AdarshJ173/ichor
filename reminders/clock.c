// User-session reminder clock. No GTK, web processes, network requests or
// periodic polling. One absolute timer, one file monitor and one writer per file.
#include <gio/gio.h>
#include <glib-unix.h>
#include <json-glib/json-glib.h>
#include <sys/timerfd.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
#include <errno.h>
#include <stdint.h>
#include <fcntl.h>

#define NOTIFY "org.freedesktop.Notifications"
#define NOTIFY_PATH "/org/freedesktop/Notifications"
#define DESKTOP "io.github.AdarshJ173.Ichor"
#define MAX_FILE (8 * 1024 * 1024)

typedef struct {
    gint64 ticket, shown, until, done;
    gboolean present;
} Receipt;
typedef struct {
    gint64 ticket, time;
    char *text;
} Alarm;

static GDBusConnection *bus;
static GSettings *notifications;
static GHashTable *receipts;
static GSubprocess *popup;
static int clock_fd;
static guint system_id, system_timeout, refresh;
static char *tasks_file, *state_file, *settings_file, *island;
static Alarm showing;
static gboolean locked;
static int style;

static void scan(void);
static gint64 now(void) { return g_get_real_time() / G_USEC_PER_SEC; }

static void arm(gint64 seconds) {
    struct itimerspec when = { .it_value.tv_sec = seconds };
    if (timerfd_settime(clock_fd, TFD_TIMER_ABSTIME | TFD_TIMER_CANCEL_ON_SET, &when, NULL) < 0)
        g_error("Could not schedule the next reminder: %s", g_strerror(errno));
}

static gboolean wake(gint fd, GIOCondition condition, gpointer data) {
    (void)condition; (void)data;
    uint64_t count;
    ssize_t n = read(fd, &count, sizeof count);
    if (n > 0 || (n < 0 && errno == ECANCELED)) scan();
    return G_SOURCE_CONTINUE;
}

static JsonNode *load(const char *name) {
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return NULL;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0 || st.st_size > MAX_FILE) { close(fd); return NULL; }
    g_autofree char *bytes = g_malloc(st.st_size);
    ssize_t pos = 0;
    while (pos < st.st_size) {
        ssize_t n = read(fd, bytes + pos, st.st_size - pos);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        pos += n;
    }
    close(fd);
    if (pos != st.st_size) return NULL;
    g_autoptr(JsonParser) p = json_parser_new();
    if (!json_parser_load_from_data(p, bytes, pos, NULL)) return NULL;
    return json_parser_steal_root(p);
}

static gint64 number(JsonObject *o, const char *key) {
    JsonNode *v = json_object_get_member(o, key);
    return v && JSON_NODE_HOLDS_VALUE(v) && json_node_get_value_type(v) == G_TYPE_INT64 ? json_node_get_int(v) : 0;
}

static Receipt *receipt(gint64 ticket) {
    Receipt *r = g_hash_table_lookup(receipts, &ticket);
    if (!r) {
        r = g_new0(Receipt, 1);
        r->ticket = ticket;
        g_hash_table_insert(receipts, &r->ticket, r);
    }
    return r;
}

static void restore(void) {
    g_autoptr(JsonNode) root = load(state_file);
    if (!root || !JSON_NODE_HOLDS_ARRAY(root)) return;
    JsonArray *items = json_node_get_array(root);
    for (guint i = 0; i < json_array_get_length(items) && i < 5000; i++) {
        JsonNode *node = json_array_get_element(items, i);
        if (!JSON_NODE_HOLDS_OBJECT(node)) continue;
        JsonObject *o = json_node_get_object(node);
        gint64 ticket = number(o, "ticket");
        if (ticket <= 0) continue;
        Receipt *r = receipt(ticket);
        r->shown = number(o, "shown");
        r->until = number(o, "until");
        r->done = number(o, "done");
    }
}

static gboolean save(void) {
    g_autoptr(GString) text = g_string_new("[");
    GHashTableIter iter;
    gpointer ptr;
    g_hash_table_iter_init(&iter, receipts);
    while (g_hash_table_iter_next(&iter, NULL, &ptr)) {
        Receipt *r = ptr;
        if (!r->shown && !r->until && !r->done) continue;
        if (text->len > 1) g_string_append_c(text, ',');
        g_string_append_printf(text, "{\"ticket\":%" G_GINT64_FORMAT ",\"shown\":%" G_GINT64_FORMAT
            ",\"until\":%" G_GINT64_FORMAT ",\"done\":%" G_GINT64_FORMAT "}", r->ticket, r->shown, r->until, r->done);
    }
    g_string_append_c(text, ']');
    gboolean ok = g_file_set_contents_full(state_file, text->str, text->len,
        G_FILE_SET_CONTENTS_CONSISTENT | G_FILE_SET_CONTENTS_DURABLE, 0600, NULL);
    if (!ok) g_warning("Could not save reminder actions");
    return ok;
}

static void clear_alert(void) {
    g_clear_handle_id(&system_timeout, g_source_remove);
    if (popup) { g_subprocess_force_exit(popup); g_clear_object(&popup); }
    if (bus && system_id) g_dbus_connection_call(bus, NOTIFY, NOTIFY_PATH, NOTIFY, "CloseNotification",
        g_variant_new("(u)", system_id), NULL, G_DBUS_CALL_FLAGS_NONE, 1500, NULL, NULL, NULL);
    system_id = 0;
    g_clear_pointer(&showing.text, g_free);
    showing.ticket = 0;
}

static void answered(const char *action) {
    Receipt *r = receipt(showing.ticket);
    r->shown = showing.time;
    if (!strcmp(action, "snooze")) r->until = now() + 600;
    else if (!strcmp(action, "done")) r->done = now();
    save();
    clear_alert();
    scan();
}

static gboolean expire_notification(gpointer data) {
    (void)data;
    system_timeout = 0;
    answered("dismiss");
    return G_SOURCE_REMOVE;
}

static void notification_signal(GDBusConnection *c, const gchar *sender, const gchar *path, const gchar *iface,
                                const gchar *name, GVariant *params, gpointer data) {
    (void)c; (void)sender; (void)path; (void)iface; (void)data;
    guint id;
    if (!system_id) return;
    if (!strcmp(name, "ActionInvoked") && g_variant_is_of_type(params, G_VARIANT_TYPE("(us)"))) {
        const char *action;
        g_variant_get(params, "(u&s)", &id, &action);
        if (id == system_id) answered(action);
    } else if (!strcmp(name, "NotificationClosed") && g_variant_is_of_type(params, G_VARIANT_TYPE("(uu)"))) {
        g_variant_get_child(params, 0, "u", &id);
        if (id == system_id) { system_id = 0; answered("dismiss"); }
    }
}

static char *caption(gint64 stamp) {
    g_autoptr(GDateTime) date = g_date_time_new_from_unix_local(stamp);
    g_autoptr(GDateTime) here = g_date_time_new_now_local();
    if (!date) return g_strdup("Ichor");
    gboolean today = g_date_time_get_year(date) == g_date_time_get_year(here) &&
                     g_date_time_get_day_of_year(date) == g_date_time_get_day_of_year(here);
    return g_date_time_format(date, today ? "Ichor   ·   %-I:%M %p" : "Ichor   ·   %-d %b, %-I:%M %p");
}

static void system_banner(void) {
    if (bus) {
        g_autofree char *time = caption(showing.time);
        g_autofree char *body = g_markup_escape_text(time, -1);
        const char *actions[] = {"snooze", "Snooze 10 min", "done", "Done", NULL};
        GVariantBuilder hints;
        g_variant_builder_init(&hints, G_VARIANT_TYPE("a{sv}"));
        g_variant_builder_add(&hints, "{sv}", "desktop-entry", g_variant_new_string(DESKTOP));
        g_variant_builder_add(&hints, "{sv}", "transient", g_variant_new_boolean(TRUE));
        g_variant_builder_add(&hints, "{sv}", "category", g_variant_new_string("x-gnome.calendar"));
        g_autoptr(GVariant) res = g_dbus_connection_call_sync(bus, NOTIFY, NOTIFY_PATH, NOTIFY, "Notify",
            g_variant_new("(susss^asa{sv}i)", "Ichor", 0u, DESKTOP, showing.text, body, actions, &hints, 18000),
            G_VARIANT_TYPE("(u)"), G_DBUS_CALL_FLAGS_NONE, 3000, NULL, NULL);
        if (res) {
            g_variant_get(res, "(u)", &system_id);
            if (system_id) { system_timeout = g_timeout_add_seconds(30, expire_notification, NULL); return; }
        }
    }
    clear_alert();
    arm(now() + 30);
}

static void popup_done(GObject *o, GAsyncResult *res, gpointer data) {
    (void)data;
    g_autofree char *answer = NULL;
    gboolean ok = g_subprocess_communicate_utf8_finish(G_SUBPROCESS(o), res, &answer, NULL, NULL);
    if (G_SUBPROCESS(o) != popup) return;
    g_clear_object(&popup);
    if (ok && answer && *answer && g_subprocess_get_successful(G_SUBPROCESS(o))) answered(g_strchomp(answer));
    else system_banner();
}

static void present(void) {
    if (style == 0 && g_getenv("DISPLAY")) {
        popup = g_subprocess_new(G_SUBPROCESS_FLAGS_STDIN_PIPE | G_SUBPROCESS_FLAGS_STDOUT_PIPE, NULL, island, NULL);
        if (popup) {
            g_autofree char *time = caption(showing.time);
            g_autofree char *input = g_strdup_printf("%s\n%s\n", time, showing.text);
            g_subprocess_communicate_utf8_async(popup, input, NULL, popup_done, NULL);
            return;
        }
    }
    system_banner();
}

// A task that comes back: its latest time nobody was told about, or else its next one. Days missed are not told one by one.
static gint64 occurrence(gint64 first, gint64 every, gint64 shown) {
    g_autoptr(GDateTime) base = g_date_time_new_from_unix_local(first);
    gint64 here = now(), last = 0;
    if (!base) return 0;
    int from = CLAMP((shown - first) / 86400 - 1, 0, 100000);
    for (int i = from; i < from + 800; i++) {
        g_autoptr(GDateTime) day = g_date_time_add_days(base, i);
        if (!day) break;
        // GLib counts from Monday, 1, to Sunday, 7.
        if (!(every >> g_date_time_get_day_of_week(day) % 7 & 1)) continue;
        gint64 stamp = g_date_time_to_unix(day);
        if (stamp <= shown) continue;
        if (stamp > here) return last ? last : stamp;
        last = stamp;
    }
    return last;
}

static gboolean quiet(void) {
    return locked || style == 2 || (notifications && !g_settings_get_boolean(notifications, "show-banners"));
}

static void scan(void) {
    g_autoptr(JsonNode) prefs = load(settings_file);
    style = prefs && JSON_NODE_HOLDS_OBJECT(prefs) ? number(json_node_get_object(prefs), "notices") : 0;
    arm(0);
    if (quiet()) { clear_alert(); return; }
    g_autoptr(JsonNode) root = load(tasks_file);
    if (!root || !JSON_NODE_HOLDS_OBJECT(root)) { clear_alert(); return; }
    JsonNode *list = json_object_get_member(json_node_get_object(root), "tasks");
    if (!list || !JSON_NODE_HOLDS_ARRAY(list)) { clear_alert(); return; }
    JsonArray *tasks = json_node_get_array(list);
    GHashTableIter it;
    gpointer value;
    g_hash_table_iter_init(&it, receipts);
    while (g_hash_table_iter_next(&it, NULL, &value)) ((Receipt *)value)->present = FALSE;
    gint64 next = 0, id = 0;
    const char *text = NULL;
    gboolean valid = FALSE;
    for (guint i = 0; i < json_array_get_length(tasks) && i < 5000; i++) {
        JsonNode *node = json_array_get_element(tasks, i);
        if (!JSON_NODE_HOLDS_OBJECT(node)) continue;
        JsonObject *t = json_node_get_object(node);
        gint64 stamp = number(t, "alarm"), ticket = number(t, "ticket"), every = number(t, "every");
        // What Ichor does by itself is no alarm. What came of it is told, when its window was not in front.
        gboolean own = json_object_get_boolean_member_with_default(t, "ichor", FALSE);
        if (own) stamp = number(t, "told");
        if (number(t, "stage") == 2 || stamp <= 0 || stamp >= 253402300800LL || ticket < 1) continue;
        const char *title = json_object_get_string_member_with_default(t, own ? "said" : "text", NULL);
        if (!title || !*title) continue;
        Receipt *r = receipt(ticket);
        r->present = TRUE;
        if (r->done && !every) continue;
        if (every && !own) stamp = r->until > r->shown ? r->until : occurrence(stamp, every & 127, r->shown);
        else stamp = MAX(stamp, r->until);
        if (stamp <= r->shown || stamp >= 253402300800LL) continue;
        if (ticket == showing.ticket && stamp == showing.time && !strncmp(title, showing.text, strlen(showing.text))) valid = TRUE;
        if (next == 0 || stamp < next) { next = stamp; id = ticket; text = title; }
    }
    gboolean changed = FALSE;
    g_hash_table_iter_init(&it, receipts);
    while (g_hash_table_iter_next(&it, NULL, &value)) {
        Receipt *r = value;
        if (r->present) continue;
        if (r->shown || r->done || r->until) changed = TRUE;
        g_hash_table_iter_remove(&it);
    }
    if (changed) save();
    if (valid) return;
    clear_alert();
    if (!next) return;
    if (next > now()) { arm(next); return; }
    showing.ticket = id;
    showing.time = next;
    showing.text = g_utf8_substring(text, 0, MIN(180, g_utf8_strlen(text, -1)));
    g_strdelimit(showing.text, "\r\n\t", ' ');
    present();
}

static gboolean changed(gpointer data) {
    (void)data;
    refresh = 0;
    scan();
    return G_SOURCE_REMOVE;
}

static void edited(GFileMonitor *monitor, GFile *file, GFile *other, GFileMonitorEvent event, gpointer data) {
    (void)monitor; (void)data; (void)event;
    g_autofree char *name = g_file_get_basename(file);
    g_autofree char *to = other ? g_file_get_basename(other) : NULL;
    if (!refresh && (!g_strcmp0(name, "todo.json") || !g_strcmp0(name, "preferences.json") ||
                     !g_strcmp0(to, "todo.json") || !g_strcmp0(to, "preferences.json")))
        refresh = g_timeout_add(35, changed, NULL);
}

static void screen(GDBusConnection *c, const gchar *sender, const gchar *path, const gchar *iface,
                   const gchar *name, GVariant *params, gpointer data) {
    (void)c; (void)sender; (void)path; (void)iface; (void)name; (void)data;
    if (!g_variant_is_of_type(params, G_VARIANT_TYPE("(b)"))) return;
    g_variant_get(params, "(b)", &locked);
    scan();
}

static void banner_setting(GSettings *settings, const char *key, gpointer data) {
    (void)settings; (void)key; (void)data;
    scan();
}

int main(void) {
    umask(077);
    g_autofree char *base = g_build_filename(g_get_user_data_dir(), "ichor", NULL);
    if (g_mkdir_with_parents(base, 0700)) return 1;
    g_autofree char *lock = g_build_filename(base, ".reminders.lock", NULL);
    int fd = open(lock, O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return 1;
    if (flock(fd, LOCK_EX | LOCK_NB)) return errno == EWOULDBLOCK ? 0 : 1;
    g_autofree char *self = g_file_read_link("/proc/self/exe", NULL);
    if (!self) return 1;
    g_autofree char *bin = g_path_get_dirname(self);
    island = g_build_filename(bin, "ichor-island", NULL);
    tasks_file = g_build_filename(base, "todo.json", NULL);
    settings_file = g_build_filename(base, "preferences.json", NULL);
    state_file = g_build_filename(base, "reminders.json", NULL);
    receipts = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, g_free);
    clock_fd = timerfd_create(CLOCK_REALTIME, TFD_CLOEXEC | TFD_NONBLOCK);
    if (clock_fd < 0) return 1;
    g_unix_fd_add(clock_fd, G_IO_IN | G_IO_ERR, wake, NULL);
    g_autoptr(GFile) dir = g_file_new_for_path(base);
    g_autoptr(GFileMonitor) monitor = g_file_monitor_directory(dir, G_FILE_MONITOR_WATCH_MOVES, NULL, NULL);
    if (!monitor) return 1;
    g_signal_connect(monitor, "changed", G_CALLBACK(edited), NULL);
    bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, NULL);
    if (bus) {
        g_dbus_connection_signal_subscribe(bus, NOTIFY, NOTIFY, NULL, NOTIFY_PATH, NULL, 0, notification_signal, NULL, NULL);
        const char *service = "org.gnome.ScreenSaver";
        g_dbus_connection_signal_subscribe(bus, service, service, "ActiveChanged", "/org/gnome/ScreenSaver", NULL, 0, screen, NULL, NULL);
        g_autoptr(GVariant) reply = g_dbus_connection_call_sync(bus, service, "/org/gnome/ScreenSaver", service, "GetActive",
            NULL, G_VARIANT_TYPE("(b)"), G_DBUS_CALL_FLAGS_NO_AUTO_START, 1500, NULL, NULL);
        if (reply) g_variant_get(reply, "(b)", &locked);
    }
    GSettingsSchemaSource *schemas = g_settings_schema_source_get_default();
    g_autoptr(GSettingsSchema) schema = schemas ? g_settings_schema_source_lookup(schemas, "org.gnome.desktop.notifications", TRUE) : NULL;
    if (schema) {
        notifications = g_settings_new_full(schema, NULL, NULL);
        g_signal_connect(notifications, "changed::show-banners", G_CALLBACK(banner_setting), NULL);
    }
    restore();
    scan();
    g_main_loop_run(g_main_loop_new(NULL, FALSE));
    return 0;
}
