// A regular window can check lists in a low-priority process. Nothing runs at login.
static guint refresh_timer;
static gboolean checking_lists, show_check;
static const char *list_problem;

static char *installed_helper(const char *file) {
    g_autofree char *exe = g_file_read_link("/proc/self/exe", NULL);
    struct stat st;
    if (!exe || stat(exe, &st)) return NULL;
    g_autofree char *base = g_path_get_dirname(exe);
    g_autofree char *path = g_build_filename(base, file, NULL);
    if (!trusted_path(base, st.st_uid, TRUE) || !trusted_path(path, st.st_uid, FALSE) || access(path, X_OK)) return NULL;
    return g_steal_pointer(&path);
}

static void lists_done(GObject *obj, GAsyncResult *result, gpointer unused) {
    (void)unused;
    GSubprocess *proc = G_SUBPROCESS(obj);
    checking_lists = FALSE;
    gboolean exited = g_subprocess_wait_finish(proc, result, NULL) && g_subprocess_get_if_exited(proc);
    int status = exited ? g_subprocess_get_exit_status(proc) : 1;
    if (!status || status == 2) {
        read_reports(published);
        if (page_module) webkit_web_context_send_message_to_all_extensions(webkit_web_context_get_default(),
            webkit_user_message_new("ichor-refresh", NULL));
    }
    list_problem = !status ? NULL : status == 2 ? "Some lists couldn’t update. Previous rules are still active."
                                               : "Couldn’t update. Previous rules are still active.";
    if (show_check) toast(list_problem ? list_problem : "Protection is up to date");
    show_check = FALSE;
    push(EV_REFRESHED, 0, status, 0, NULL);
}

static void check_lists(gboolean manual) {
    if (manual) show_check = TRUE;
    if (checking_lists) return;
    g_autofree char *helper = installed_helper("protection.py");
    if (!manual) {
        g_autofree char *stamp = g_build_filename(cache_dir, "protection-v1", "checked", NULL);
        struct stat st;
        gint64 now = g_get_real_time() / G_USEC_PER_SEC;
        if (stat(stamp, &st) == 0 && now >= st.st_mtime && now - st.st_mtime < 4 * 3600) return;
        if (g_network_monitor_get_network_metered(g_network_monitor_get_default())) return;
    }
    g_autoptr(GSubprocess) proc = helper && published ? g_subprocess_new(G_SUBPROCESS_FLAGS_NONE, NULL,
        helper, manual ? "--refresh" : NULL, NULL) : NULL;
    if (!proc) {
        list_problem = "Install the protection updater to check for new lists.";
        if (manual) toast(list_problem);
        show_check = FALSE;
        return;
    }
    list_problem = NULL;
    checking_lists = TRUE;
    g_subprocess_wait_async(proc, NULL, lists_done, NULL);
}

static gboolean next_check(gpointer data) {
    (void)data;
    check_lists(FALSE);
    refresh_timer = g_timeout_add_seconds(3600, next_check, NULL);
    return G_SOURCE_REMOVE;
}

void ic_list_updates(int32_t on) {
    if (on && !refresh_timer) refresh_timer = g_timeout_add_seconds(25, next_check, NULL);
    if (!on) g_clear_handle_id(&refresh_timer, g_source_remove);
}

void ic_check_lists(void) { check_lists(TRUE); }

uint64_t ic_list_status(uint8_t *out, size_t cap) {
    g_autofree char *stamp = g_build_filename(cache_dir, "protection-v1", "checked", NULL);
    struct stat st;
    g_autofree char *message = NULL;
    if (!checking_lists && !list_problem && !stat(stamp, &st)) {
        g_autoptr(GDateTime) time = g_date_time_new_from_unix_local(st.st_mtime);
        if (time) message = g_date_time_format(time, "Last checked %e %b at %H:%M");
    }
    const char *status = checking_lists ? "Checking for new lists…" : list_problem ? list_problem :
        message ? message : "Using the lists included with Ichor. Check for the latest protection.";
    size_t n = MIN(strlen(status), cap);
    memcpy(out, status, n);
    return n;
}
