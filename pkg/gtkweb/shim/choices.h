// What the settings page needs from the engine and the desktop.
#include <gio/gdesktopappinfo.h>

void ic_cookies(int32_t all) {
    all_cookies = all != 0;
    if (regular) cookie_rules(NULL, regular, NULL);
    if (jars) g_hash_table_foreach(jars, cookie_rules, NULL);
}

static int clearing;

static void on_cleared(GObject *o, GAsyncResult *r, gpointer said) {
    webkit_website_data_manager_clear_finish(WEBKIT_WEBSITE_DATA_MANAGER(o), r, NULL);
    if (!--clearing) toast(said);
}

// Empties one jar: its cached files, or everything else that sites left in it.
void ic_clear(int32_t jar, int32_t sites) {
    const WebKitWebsiteDataTypes files = WEBKIT_WEBSITE_DATA_MEMORY_CACHE | WEBKIT_WEBSITE_DATA_DISK_CACHE;
    g_autoptr(WebKitNetworkSession) session = open_jar(jar);
    clearing++;
    webkit_website_data_manager_clear(webkit_network_session_get_website_data_manager(session), sites ? WEBKIT_WEBSITE_DATA_ALL & ~files : files,
                                      0, NULL, on_cleared, sites ? "All cookies and site data are gone" : "The cache is empty");
}

// ---------------------------------------------------------------- folders and files

static void on_folder(GObject *o, GAsyncResult *r, gpointer id) {
    g_autoptr(GFile) f = gtk_file_dialog_select_folder_finish(GTK_FILE_DIALOG(o), r, NULL);
    g_autofree char *path = f ? g_file_get_path(f) : NULL;
    push(EV_CHOSEN, ID(id), path != NULL, 0, path);
}

static void on_place(GObject *o, GAsyncResult *r, gpointer id) {
    g_autoptr(GFile) f = gtk_file_dialog_save_finish(GTK_FILE_DIALOG(o), r, NULL);
    g_autofree char *path = f ? g_file_get_path(f) : NULL;
    push(EV_CHOSEN, ID(id), path != NULL, 0, path);
}

// Asks for a folder. `now` is where the person starts looking.
void ic_ask_folder(uint32_t id, const uint8_t *now, size_t n) {
    g_autoptr(GtkFileDialog) d = gtk_file_dialog_new();
    g_autofree char *path = DUP(now, n);
    g_autoptr(GFile) folder = g_file_new_for_path(path);
    gtk_file_dialog_set_title(d, "Save files to");
    if (g_file_query_exists(folder, NULL)) gtk_file_dialog_set_initial_folder(d, folder);
    gtk_file_dialog_select_folder(d, GTK_WINDOW(UI("window")), NULL, on_folder, DATA(id));
}

// Asks where one file goes, starting with a place and a name.
void ic_ask_place(uint32_t id, const uint8_t *path, size_t n) {
    g_autoptr(GtkFileDialog) d = gtk_file_dialog_new();
    g_autofree char *p = DUP(path, n);
    g_autoptr(GFile) file = g_file_new_for_path(p);
    gtk_file_dialog_set_title(d, "Save file");
    gtk_file_dialog_set_initial_file(d, file);
    gtk_file_dialog_save(d, GTK_WINDOW(UI("window")), NULL, on_place, DATA(id));
}

// ---------------------------------------------------------------- this computer

// Whether links in other apps open here: 1, 0, or -1 when Ichor isn't in the menu of apps. `make` changes that.
int32_t ic_default_browser(int32_t make) {
    static const char *const kinds[] = {"x-scheme-handler/http", "x-scheme-handler/https", "text/html", "application/xhtml+xml"};
    g_autoptr(GDesktopAppInfo) us = g_desktop_app_info_new("io.github.AdarshJ173.Ichor.desktop");
    if (!us) return -1;
    for (guint i = 0; make && i < G_N_ELEMENTS(kinds); i++) g_app_info_set_as_default_for_type(G_APP_INFO(us), kinds[i], NULL);
    g_autoptr(GAppInfo) now = g_app_info_get_default_for_uri_scheme("https");
    return now && g_app_info_equal(now, G_APP_INFO(us));
}

uint64_t ic_versions(uint8_t *out, size_t cap) {
    g_autofree char *s = g_strdup_printf("WebKitGTK %u.%u.%u  ·  GTK %u.%u.%u", webkit_get_major_version(), webkit_get_minor_version(),
        webkit_get_micro_version(), gtk_get_major_version(), gtk_get_minor_version(), gtk_get_micro_version());
    size_t len = MIN(strlen(s), cap);
    memcpy(out, s, len);
    return len;
}
