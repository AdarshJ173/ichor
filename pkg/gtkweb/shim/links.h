// What a page may ask of its browser: another tab, an end to its own, or another program.

enum { BEHIND = 1, PEEK = 2 };  // open it without going there, or in a card over the page

// Views that pages opened and that no tab holds yet. Blood gives each its number a moment later.
static GHashTable *waiting;

static GtkWidget *on_create(WebKitWebView *opener, WebKitNavigationAction *a, gpointer id) {
    static guint last;
    if (!waiting) waiting = g_hash_table_new_full(NULL, NULL, NULL, g_object_unref);
    // One window for one click. Whatever else a page tries with the same click is a pop-up.
    if (windows_opened++) {
        if (windows_opened == 2) toast("Blocked a pop-up");
        return NULL;
    }
    GtkWidget *v = opened_view(opener);
    g_object_set_data(G_OBJECT(v), "ic-opener-id", id);
    if (webkit_navigation_action_is_user_gesture(a)) g_object_set_data(G_OBJECT(v), "ic-went", v);
    g_hash_table_insert(waiting, DATA(++last), g_object_ref_sink(v));
    push(EV_OPEN, ID(id), last, 0, webkit_uri_request_get_uri(webkit_navigation_action_get_request(a)));
    return v;
}

// Everything the engine itself can show. Other schemes belong to other programs.
static gboolean ours(const char *uri) {
    static const char *const schemes[] = {"http", "https", "about", "data", "blob", "file", "javascript", "resource", "webkit", "webkit-pdfjs-viewer"};
    g_autofree char *scheme = uri ? g_uri_parse_scheme(uri) : NULL;
    if (!scheme) return TRUE;
    for (guint i = 0; i < G_N_ELEMENTS(schemes); i++) if (!g_ascii_strcasecmp(scheme, schemes[i])) return TRUE;
    return FALSE;
}

// The engine drops whatever it can't show. People expect to get it as a file.
static gboolean on_response(WebKitWebView *v, WebKitPolicyDecision *d) {
    WebKitResponsePolicyDecision *answer = WEBKIT_RESPONSE_POLICY_DECISION(d);
    WebKitURIResponse *r = webkit_response_policy_decision_get_response(answer);
    SoupMessageHeaders *headers = webkit_uri_response_get_http_headers(r);
    g_autofree char *how = NULL;
    g_autoptr(GHashTable) rest = NULL;
    gboolean offered = headers && soup_message_headers_get_content_disposition(headers, &how, &rest) && !g_ascii_strcasecmp(how, "attachment");
    if (!offered && webkit_response_policy_decision_is_mime_type_supported(answer)) return FALSE;
    guint code = webkit_uri_response_get_status_code(r);
    if (code == 204 || code == 205) return FALSE;
    if (!webkit_response_policy_decision_is_main_frame_main_resource(answer) && !g_object_get_data(G_OBJECT(v), "ic-acted"))
        g_object_set_data(G_OBJECT(v), "ic-unasked", v);
    webkit_policy_decision_download(d);
    return TRUE;
}

static gboolean asking_again;

static void on_send_again(AdwAlertDialog *dialog, const char *answer, gpointer d) {
    (void)dialog;
    asking_again = FALSE;
    if (!strcmp(answer, "yes")) webkit_policy_decision_use(d);
    else webkit_policy_decision_ignore(d);
}

// The page answered a form. Loading it anew would send that form once more, and with it an order or a payment. On the way
// back WebKit may still have the page and send nothing, but it doesn't say.
static gboolean sends_again(WebKitWebView *v, WebKitPolicyDecision *d, WebKitNavigationAction *a) {
    WebKitNavigationType how = webkit_navigation_action_get_navigation_type(a);
    if (how != WEBKIT_NAVIGATION_TYPE_RELOAD && how != WEBKIT_NAVIGATION_TYPE_FORM_RESUBMITTED && how != WEBKIT_NAVIGATION_TYPE_BACK_FORWARD) return FALSE;
    if (g_strcmp0(webkit_uri_request_get_http_method(webkit_navigation_action_get_request(a)), "POST")) return FALSE;
    // A tab that was closed or slept comes back by its address alone, as after a restart.
    if (g_object_get_data(G_OBJECT(v), "ic-resumed")) {
        g_autofree char *uri = g_strdup(webkit_uri_request_get_uri(webkit_navigation_action_get_request(a)));
        g_object_set_data(G_OBJECT(v), "ic-sends", NULL);
        webkit_policy_decision_ignore(d);
        webkit_web_view_load_uri(v, uri);
        return TRUE;
    }
    // One question at a time, and none from a tab nobody sees.
    if (asking_again || !gtk_widget_get_mapped(GTK_WIDGET(v))) { webkit_policy_decision_ignore(d); return TRUE; }
    asking_again = TRUE;
    AdwAlertDialog *dialog = ADW_ALERT_DIALOG(adw_alert_dialog_new("Send the form again?",
        "This page is the answer to a form you sent. Loading it again can repeat what you did, for example an order."));
    adw_alert_dialog_add_responses(dialog, "no", "Cancel", "yes", "Send again", NULL);
    adw_alert_dialog_set_default_response(dialog, "no");
    adw_alert_dialog_set_close_response(dialog, "no");
    g_signal_connect_data(dialog, "response", G_CALLBACK(on_send_again), g_object_ref(d), (GClosureNotify)(void (*)(void))g_object_unref, 0);
    adw_dialog_present(ADW_DIALOG(dialog), UI("window"));
    return TRUE;
}

// A page that didn't come is tried again. Its sorry often sits in the process of the site before it, and a reload that has
// to change the process counts as a new visit: every try would be one more step in the way back. A page that replaces
// itself is none.
static gboolean tries_again(WebKitWebView *v, WebKitPolicyDecision *d, WebKitNavigationAction *a, const char *uri) {
    if (webkit_navigation_action_get_navigation_type(a) != WEBKIT_NAVIGATION_TYPE_RELOAD || g_object_get_data(G_OBJECT(v), "ic-trouble") != DATA(1) ||
        !uri || g_strcmp0(uri, webkit_web_view_get_uri(v)) || !g_strcmp0(webkit_uri_request_get_http_method(webkit_navigation_action_get_request(a)), "POST")) return FALSE;
    webkit_policy_decision_ignore(d);
    webkit_web_view_call_async_javascript_function(v, "location.replace(to)", -1, g_variant_new_parsed("{'to': <%s>}", uri), PAGE_WORLD, NULL, NULL, NULL, NULL);
    return TRUE;
}

// An address that is one video, so that whoever opens it wants to see it.
static gboolean is_video(const char *uri) {
    static const char *const pages[] = {"youtube.com/watch?", "youtube.com/shorts/", "youtube.com/live/", "youtu.be/", "vimeo.com/", "twitch.tv/", "dailymotion.com/video/"};
    const char *at = uri ? strstr(uri, "://") : NULL;
    if (!at || !g_str_has_prefix(uri, "http")) return FALSE;
    at += 3;
    if (g_str_has_prefix(at, "www.")) at += 4; else if (g_str_has_prefix(at, "m.")) at += 2;
    for (guint i = 0; i < G_N_ELEMENTS(pages); i++) if (g_str_has_prefix(at, pages[i]) && at[strlen(pages[i])]) return TRUE;
    return FALSE;
}

// The engine starts a film with sound only after a click on its own page. A click on the link to it counts here as well,
// and so does its address. Not behind other tabs, and not in a tab that only came back, as after a restart.
static gboolean may_play(WebKitWebView *v, WebKitPolicyDecision *d, WebKitNavigationAction *a, WebKitPolicyDecisionType type, const char *uri) {
    if (type != WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION) return FALSE;
    WebKitNavigationType how = webkit_navigation_action_get_navigation_type(a);
    gboolean woken = g_object_steal_data(G_OBJECT(v), "ic-woken") != NULL, went = g_object_steal_data(G_OBJECT(v), "ic-went") != NULL;
    // A short address that leads on to the video is meant as much as the video itself.
    if (!webkit_navigation_action_is_redirect(a))
        g_object_set_data(G_OBJECT(v), "ic-meant", DATA(!woken && (went || webkit_navigation_action_is_user_gesture(a) ||
            how == WEBKIT_NAVIGATION_TYPE_RELOAD || how == WEBKIT_NAVIGATION_TYPE_BACK_FORWARD)));
    if (!g_object_get_data(G_OBJECT(v), "ic-meant") || !is_video(uri) || !gtk_widget_get_mapped(GTK_WIDGET(v))) return FALSE;
    g_autoptr(WebKitWebsitePolicies) loud = webkit_website_policies_new_with_policies("autoplay", WEBKIT_AUTOPLAY_ALLOW, NULL);
    webkit_policy_decision_use_with_policies(d, loud);
    return TRUE;
}

static gboolean on_policy(WebKitWebView *v, WebKitPolicyDecision *d, WebKitPolicyDecisionType type, gpointer id) {
    if (type == WEBKIT_POLICY_DECISION_TYPE_RESPONSE) return on_response(v, d);
    WebKitNavigationAction *a = webkit_navigation_policy_decision_get_navigation_action(WEBKIT_NAVIGATION_POLICY_DECISION(d));
    const char *uri = webkit_uri_request_get_uri(webkit_navigation_action_get_request(a));
    if (reported_site(uri)) {
        webkit_policy_decision_ignore(d);
        toast("Blocked a suspected phishing site");
        return TRUE;
    }
    if (!ours(uri)) {
        // Only something a person did may lead out of the browser, and only once.
        if (webkit_navigation_action_is_user_gesture(a) && !apps_asked++) push(EV_OUTSIDE, ID(id), 0, 0, uri);
        webkit_policy_decision_ignore(d);
        return TRUE;
    }
    if (type == WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION) {
        if (tries_again(v, d, a, uri)) return TRUE;
        note_form(v, a);
        if (sends_again(v, d, a)) return TRUE;
        // A named popup can load a new page without a new create signal.
        // Arm only a hidden popup and wait for its top-level load to start.
        if (!windows_opened && popup_input_view && popup_input_view == whereabouts.id &&
            ID(g_object_get_data(G_OBJECT(v), "ic-opener-id")) == popup_input_view && !gtk_widget_get_mapped(GTK_WIDGET(v)) &&
            webkit_navigation_action_is_user_gesture(a) && !webkit_navigation_action_is_redirect(a) &&
            !(webkit_navigation_action_get_modifiers(a) & (GDK_CONTROL_MASK | GDK_ALT_MASK | GDK_SHIFT_MASK)) &&
            webkit_navigation_action_get_mouse_button(a) != GDK_BUTTON_MIDDLE &&
            uri && (g_str_has_prefix(uri, "https://") || g_str_has_prefix(uri, "http://")))
            g_object_set_data(G_OBJECT(v), "ic-reuse-turn", DATA(popup_input_turn));
    }
    if (webkit_navigation_action_get_navigation_type(a) != WEBKIT_NAVIGATION_TYPE_LINK_CLICKED) return may_play(v, d, a, type, uri);
    guint button = webkit_navigation_action_get_mouse_button(a), mods = webkit_navigation_action_get_modifiers(a);
    if (button == GDK_BUTTON_PRIMARY && (mods & (GDK_ALT_MASK | GDK_CONTROL_MASK | GDK_SHIFT_MASK)) == GDK_ALT_MASK) {
        push(EV_OPEN, ID(id), 0, PEEK, uri);
        webkit_policy_decision_ignore(d);
        return TRUE;
    }
    gboolean behind = button == GDK_BUTTON_MIDDLE || (mods & GDK_CONTROL_MASK);
    if (!behind && !(button && mods & GDK_SHIFT_MASK)) return may_play(v, d, a, type, uri);
    push(EV_OPEN, ID(id), 0, behind && !(mods & GDK_SHIFT_MASK) ? BEHIND : 0, uri);
    webkit_policy_decision_ignore(d);
    return TRUE;
}

// Forgets a view that no tab wants.
void ic_refuse(uint32_t token) { if (waiting) g_hash_table_remove(waiting, DATA(token)); }

// The program this computer uses for an address, by name. 0 when there is none.
uint64_t ic_program(const uint8_t *url, size_t n, uint8_t *out, size_t cap) {
    g_autofree char *uri = DUP(url, n), *scheme = g_uri_parse_scheme(uri);
    g_autoptr(GAppInfo) app = scheme ? g_app_info_get_default_for_uri_scheme(scheme) : NULL;
    const char *name = app ? g_app_info_get_display_name(app) : NULL;
    size_t len = name ? MIN(strlen(name), cap) : 0;
    if (len) memcpy(out, name, len);
    return len;
}

static void launched(GObject *o, GAsyncResult *r, gpointer data) {
    (void)o; (void)data;
    small_pages(TRUE);
    if (!g_app_info_launch_default_for_uri_finish(r, NULL)) toast("That app didn’t start");
}

void ic_launch(const uint8_t *url, size_t n) {
    g_autofree char *uri = DUP(url, n);
    if (ours(uri)) return;
    g_autoptr(GAppLaunchContext) app = other_app();
    g_app_info_launch_default_for_uri_async(uri, app, NULL, launched, NULL);
}

// The other browsers of this computer, each as its desktop file, a tab and its name. The one that opens links comes first.
// Some have two desktop files, and some programs take web addresses without being a browser.
uint64_t ic_browsers(uint8_t *out, size_t cap) {
    g_autoptr(GString) all = g_string_new(NULL);
    g_autoptr(GHashTable) seen = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL);
    GList *apps = g_app_info_get_all_for_type("x-scheme-handler/https");
    GAppInfo *first = g_app_info_get_default_for_uri_scheme("https");
    if (first) apps = g_list_prepend(apps, first);
    for (GList *l = apps; l; l = l->next) {
        const char *id = g_app_info_get_id(l->data), *name = g_app_info_get_display_name(l->data);
        const char *kinds = G_IS_DESKTOP_APP_INFO(l->data) ? g_desktop_app_info_get_categories(l->data) : NULL;
        if (!id || !name || !kinds || !strstr(kinds, "WebBrowser") || g_str_has_prefix(id, "io.github.AdarshJ173.Ichor") || strpbrk(name, "\t\n") || strpbrk(id, "\t\n") ||
            !g_hash_table_add(seen, g_strdup(name))) continue;
        g_string_append_printf(all, "%s%s\t%s", all->len ? "\n" : "", id, name);
    }
    g_list_free_full(apps, g_object_unref);
    size_t len = all->len <= cap ? all->len : 0;
    memcpy(out, all->str, len);
    return len;
}

static void launched_there(GObject *o, GAsyncResult *r, gpointer data) {
    (void)data;
    small_pages(TRUE);
    if (!g_app_info_launch_uris_finish(G_APP_INFO(o), r, NULL)) toast("That browser didn’t start");
}

// Opens a page of the web in one of them.
void ic_launch_in(const uint8_t *id, size_t id_n, const uint8_t *url, size_t n) {
    g_autofree char *name = DUP(id, id_n), *uri = DUP(url, n);
    g_autoptr(GDesktopAppInfo) there = g_desktop_app_info_new(name);
    if (!there || !(g_str_has_prefix(uri, "https://") || g_str_has_prefix(uri, "http://"))) return;
    g_autoptr(GAppLaunchContext) app = other_app();
    GList one = { uri, NULL, NULL };
    g_app_info_launch_uris_async(G_APP_INFO(there), &one, app, NULL, launched_there, NULL);
}

// ---------------------------------------------------------------- where a link leads

static void on_target(WebKitWebView *v, WebKitHitTestResult *hit, guint mods, gpointer data) {
    (void)mods; (void)data;
    const char *uri = webkit_hit_test_result_context_is_link(hit) ? webkit_hit_test_result_get_link_uri(hit) : NULL;
    GtkWidget *sign = UI("target");
    if (uri && g_str_has_prefix(uri, "javascript:")) uri = NULL;
    if (uri) {
        g_autofree char *text = webkit_uri_for_display(uri);
        gtk_label_set_text(GTK_LABEL(UI("target_name")), text ? text : uri);
        // It keeps out of the pointer's way.
        graphene_point_t at;
        gboolean under = gtk_widget_compute_point(UI("window"), GTK_WIDGET(v), &GRAPHENE_POINT_INIT((float)last_x, (float)last_y), &at) &&
                         at.y > gtk_widget_get_height(GTK_WIDGET(v)) - 60 && at.x < gtk_widget_get_width(GTK_WIDGET(v)) / 2;
        gtk_widget_set_halign(sign, under ? GTK_ALIGN_END : GTK_ALIGN_START);
    }
    gtk_revealer_set_reveal_child(GTK_REVEALER(sign), uri != NULL);
}

// ---------------------------------------------------------------- what a page is made of

// The engine's developer tools, below the page or in a window of their own. No page pays for them before they are wanted
// for the first time. From then on the engine offers them on whatever is right-clicked as well.
static void inspect(WebKitWebView *v) {
    WebKitWebInspector *tools = webkit_web_view_get_inspector(v);
    if (webkit_web_inspector_get_web_view(tools)) { webkit_web_inspector_close(tools); return; }
    webkit_settings_set_enable_developer_extras(webkit_web_view_get_settings(v), TRUE);
    webkit_web_inspector_show(tools);
}

static void on_inspect(GSimpleAction *a, GVariant *text, gpointer v) { (void)a; (void)text; inspect(v); }

// ---------------------------------------------------------------- a right click on the page

enum { ON_LINK = 1, ON_IMAGE = 2, ON_MEDIA = 4, ON_SELECTION = 8 };

typedef struct { guint when, number; char *label; } PageItem;
static GArray *page_items;

// Adds something of Ichor's to the menu of a page: what it is offered on, its number, its words.
void ic_page_item(uint32_t when, uint32_t number, const uint8_t *s, size_t n) {
    if (!page_items) page_items = g_array_new(FALSE, FALSE, sizeof(PageItem));
    PageItem item = { when, number, DUP(s, n) };
    g_array_append_val(page_items, item);
}

static void on_page_item(GSimpleAction *a, GVariant *text, gpointer id) {
    push(EV_MENU, ID(id), ID(g_object_get_data(G_OBJECT(a), "number")), 0, g_variant_get_string(text, NULL));
}

// WebKit's own entries stay, in the same voice as ours, except those that ours replace.
static const struct { WebKitContextMenuAction action; const char *label; } voice[] = {
    { WEBKIT_CONTEXT_MENU_ACTION_OPEN_LINK, NULL },
    { WEBKIT_CONTEXT_MENU_ACTION_OPEN_LINK_IN_NEW_WINDOW, NULL },
    { WEBKIT_CONTEXT_MENU_ACTION_COPY_LINK_TO_CLIPBOARD, NULL },
    { WEBKIT_CONTEXT_MENU_ACTION_OPEN_IMAGE_IN_NEW_WINDOW, NULL },
    { WEBKIT_CONTEXT_MENU_ACTION_OPEN_FRAME_IN_NEW_WINDOW, NULL },
    { WEBKIT_CONTEXT_MENU_ACTION_OPEN_VIDEO_IN_NEW_WINDOW, NULL },
    { WEBKIT_CONTEXT_MENU_ACTION_OPEN_AUDIO_IN_NEW_WINDOW, NULL },
    { WEBKIT_CONTEXT_MENU_ACTION_DOWNLOAD_LINK_TO_DISK, "Download linked file" },
    { WEBKIT_CONTEXT_MENU_ACTION_DOWNLOAD_IMAGE_TO_DISK, "Download image" },
    { WEBKIT_CONTEXT_MENU_ACTION_DOWNLOAD_VIDEO_TO_DISK, "Download video" },
    { WEBKIT_CONTEXT_MENU_ACTION_DOWNLOAD_AUDIO_TO_DISK, "Download audio" },
    { WEBKIT_CONTEXT_MENU_ACTION_COPY_IMAGE_TO_CLIPBOARD, "Copy image" },
    { WEBKIT_CONTEXT_MENU_ACTION_COPY_IMAGE_URL_TO_CLIPBOARD, "Copy image address" },
    { WEBKIT_CONTEXT_MENU_ACTION_COPY_VIDEO_LINK_TO_CLIPBOARD, "Copy video address" },
    { WEBKIT_CONTEXT_MENU_ACTION_COPY_AUDIO_LINK_TO_CLIPBOARD, "Copy audio address" },
    { WEBKIT_CONTEXT_MENU_ACTION_GO_BACK, "Back" },
    { WEBKIT_CONTEXT_MENU_ACTION_GO_FORWARD, "Forward" },
    { WEBKIT_CONTEXT_MENU_ACTION_RELOAD, "Reload" },
    { WEBKIT_CONTEXT_MENU_ACTION_STOP, "Stop" },
    { WEBKIT_CONTEXT_MENU_ACTION_SELECT_ALL, "Select all" },
    { WEBKIT_CONTEXT_MENU_ACTION_PASTE_AS_PLAIN_TEXT, "Paste as plain text" },
    { WEBKIT_CONTEXT_MENU_ACTION_INSERT_EMOJI, "Insert emoji" },
    { WEBKIT_CONTEXT_MENU_ACTION_INSPECT_ELEMENT, "Inspect" },
    { WEBKIT_CONTEXT_MENU_ACTION_NO_GUESSES_FOUND, NULL },
    { WEBKIT_CONTEXT_MENU_ACTION_UNICODE, NULL },
};

static gboolean useless(WebKitWebView *v, WebKitContextMenuAction action) {
    return (action == WEBKIT_CONTEXT_MENU_ACTION_GO_BACK && !webkit_web_view_can_go_back(v)) ||
           (action == WEBKIT_CONTEXT_MENU_ACTION_GO_FORWARD && !webkit_web_view_can_go_forward(v)) ||
           (action == WEBKIT_CONTEXT_MENU_ACTION_STOP && !webkit_web_view_is_loading(v));
}

static void respeak(WebKitWebView *v, WebKitContextMenu *menu) {
    for (int at = (int)webkit_context_menu_get_n_items(menu) - 1; at >= 0; at--) {
        WebKitContextMenuItem *item = webkit_context_menu_get_item_at_position(menu, at);
        WebKitContextMenuAction action = webkit_context_menu_item_get_stock_action(item);
        for (guint i = 0; i < G_N_ELEMENTS(voice); i++) {
            if (voice[i].action != action) continue;
            webkit_context_menu_remove(menu, item);
            if (voice[i].label && !useless(v, action)) webkit_context_menu_insert(menu, webkit_context_menu_item_new_from_stock_action_with_label(action, voice[i].label), at);
            break;
        }
    }
    // What was taken out may leave two lines in a row, or one at an end.
    gboolean line = TRUE;
    for (guint at = 0; at < webkit_context_menu_get_n_items(menu);) {
        WebKitContextMenuItem *item = webkit_context_menu_get_item_at_position(menu, at);
        gboolean is_line = webkit_context_menu_item_is_separator(item);
        if (is_line && line) { webkit_context_menu_remove(menu, item); continue; }
        line = is_line;
        at++;
    }
}

static void mend_menu(WebKitWebView *v, WebKitContextMenu *menu);  // see spelling.h

static gboolean on_page_menu(WebKitWebView *v, WebKitContextMenu *menu, WebKitHitTestResult *hit, gpointer id) {
    mend_menu(v, menu);
    respeak(v, menu);
    guint on = (webkit_hit_test_result_context_is_link(hit) ? ON_LINK : 0) | (webkit_hit_test_result_context_is_image(hit) ? ON_IMAGE : 0) |
               (webkit_hit_test_result_context_is_media(hit) ? ON_MEDIA : 0) | (webkit_hit_test_result_context_is_selection(hit) ? ON_SELECTION : 0);
    int at = 0;
    guint group = 0;
    for (guint i = 0; page_items && i < page_items->len; i++) {
        PageItem *item = &g_array_index(page_items, PageItem, i);
        if (!(item->when & on)) continue;
        const char *text = item->when == ON_LINK ? webkit_hit_test_result_get_link_uri(hit) :
                           item->when == ON_IMAGE ? webkit_hit_test_result_get_image_uri(hit) :
                           item->when == ON_MEDIA ? webkit_hit_test_result_get_media_uri(hit) : "";
        g_autofree char *name = g_strdup_printf("ichor-%u", item->number);
        g_autoptr(GSimpleAction) action = g_simple_action_new(name, G_VARIANT_TYPE_STRING);
        g_object_set_data(G_OBJECT(action), "number", DATA(item->number));
        g_signal_connect(action, "activate", G_CALLBACK(on_page_item), id);
        if (group && group != item->when) webkit_context_menu_insert(menu, webkit_context_menu_item_new_separator(), at++);
        group = item->when;
        webkit_context_menu_insert(menu, webkit_context_menu_item_new_from_gaction(G_ACTION(action), item->label, g_variant_new_string(text ? text : "")), at++);
    }
    if (at && webkit_context_menu_get_n_items(menu) > (guint)at) webkit_context_menu_insert(menu, webkit_context_menu_item_new_separator(), at);
    if (!webkit_settings_get_enable_developer_extras(webkit_web_view_get_settings(v))) {
        g_autoptr(GSimpleAction) action = g_simple_action_new("ichor-inspect", NULL);
        g_signal_connect_object(action, "activate", G_CALLBACK(on_inspect), v, 0);
        if (webkit_context_menu_get_n_items(menu)) webkit_context_menu_append(menu, webkit_context_menu_item_new_separator());
        webkit_context_menu_append(menu, webkit_context_menu_item_new_from_gaction(G_ACTION(action), "Inspect", NULL));
    }
    return FALSE;
}
