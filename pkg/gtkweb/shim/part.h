// A page may ask to be asked before it goes: something typed or changed isn't saved there yet. WebKit puts that question to
// the page and gives a page that hangs 50 ms. "ic-parting" is 1 while the page is being asked and 2 while its answer is on
// the way, "ic-minds" says that it wants the question, "ic-since" when it was asked.
enum { PART_GOES = 1, PART_MINDS = 2, PART_MUTE = 3 };

static void on_page_done(WebKitWebView *v, gpointer id) {
    guint parting = ID(g_object_get_data(G_OBJECT(v), "ic-parting"));
    g_object_set_data(G_OBJECT(v), "ic-parting", NULL);
    if (parting == 1) return;
    // A busy page had no time to object. What the person typed there speaks for it.
    gint64 *since = g_object_get_data(G_OBJECT(v), "ic-since");
    gboolean mute = parting && since && g_get_monotonic_time() - *since > 45000 && g_object_get_data(G_OBJECT(v), "ic-held");
    push(EV_SHUT, ID(id), !parting ? 0 : mute ? PART_MUTE : PART_GOES, 0, NULL);
}

// The page hears at once that it stays. It would hold up every other page of its process until the person has answered, and
// one that has to go after all is simply closed.
static gboolean on_script_dialog(WebKitWebView *v, WebKitScriptDialog *dialog, gpointer id) {
    if (webkit_script_dialog_get_dialog_type(dialog) != WEBKIT_SCRIPT_DIALOG_BEFORE_UNLOAD_CONFIRM || !g_object_get_data(G_OBJECT(v), "ic-parting")) return FALSE;
    g_object_set_data(G_OBJECT(v), "ic-parting", NULL);
    webkit_script_dialog_confirm_set_confirmed(dialog, FALSE);
    push(EV_SHUT, ID(id), PART_MINDS, 0, NULL);
    return TRUE;
}

// A page that broke down has nothing left to ask about.
static void part_from_crashed(WebKitWebView *v, gpointer id) {
    if (g_object_steal_data(G_OBJECT(v), "ic-parting")) push(EV_SHUT, ID(id), PART_GOES, 0, NULL);
}

// Whether a page may be closed. 1 says yes at once, as most do. Otherwise EV_SHUT brings the answer.
int32_t ic_view_part(uint32_t id) {
    WebKitWebView *v = VIEW(id);
    if (!v) return 1;
    if (g_object_get_data(G_OBJECT(v), "ic-parting")) return 0;
    gint64 *since = g_new(gint64, 1);
    *since = g_get_monotonic_time();
    g_object_set_data_full(G_OBJECT(v), "ic-since", since, g_free);
    g_object_set_data(G_OBJECT(v), "ic-parting", DATA(1));
    webkit_web_view_try_close(v);
    if (!g_object_get_data(G_OBJECT(v), "ic-parting")) return 1;
    g_object_set_data(G_OBJECT(v), "ic-parting", DATA(2));
    return 0;
}
