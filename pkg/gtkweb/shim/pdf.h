// PDF files. The engine shows them with a viewer of its own, in a frame that belongs to neither the page nor Ichor. It
// draws only the pages near the one on screen, so the engine finds no words on the others and would print one picture
// of the window. The viewer itself knows every word, and the printer gets the file as it is.

static gboolean is_pdf(WebKitWebView *v) {
    WebKitWebResource *file = webkit_web_view_get_main_resource(v);
    WebKitURIResponse *r = file ? webkit_web_resource_get_response(file) : NULL;
    return page_module && r && !g_strcmp0(webkit_uri_response_get_mime_type(r), "application/pdf");
}

// The viewer answers with EV_FOUND, see blocker/extension.c.
static gboolean find_in_pdf(WebKitWebView *v, const char *words, int step) {
    if (!is_pdf(v)) return FALSE;
    webkit_web_view_send_message_to_page(v, webkit_user_message_new("ichor-find", g_variant_new("(si)", words, step)), NULL, NULL, NULL);
    return TRUE;
}

typedef struct { GtkPrintDialog *dialog; GtkPrintSetup *how; GBytes *file; } Paper;

static void free_paper(Paper *p) {
    g_clear_object(&p->dialog);
    g_clear_pointer(&p->how, gtk_print_setup_unref);
    g_clear_pointer(&p->file, g_bytes_unref);
    g_free(p);
}

static void not_printed(GError *why, Paper *p) {
    g_autofree char *text = g_strdup_printf("Couldn’t print: %s", why ? why->message : "the file is gone");
    if (!g_error_matches(why, GTK_DIALOG_ERROR, GTK_DIALOG_ERROR_DISMISSED)) toast(text);
    g_clear_error(&why);
    free_paper(p);
}

static void on_printed(GObject *out, GAsyncResult *r, gpointer paper) {
    GError *why = NULL;
    if (g_output_stream_close_finish(G_OUTPUT_STREAM(out), r, &why)) free_paper(paper); else not_printed(why, paper);
}

static void on_sent(GObject *out, GAsyncResult *r, gpointer paper) {
    GError *why = NULL;
    if (!g_output_stream_write_all_finish(G_OUTPUT_STREAM(out), r, NULL, &why)) not_printed(why, paper);
    else g_output_stream_close_async(G_OUTPUT_STREAM(out), G_PRIORITY_DEFAULT, NULL, on_printed, paper);
}

static void on_tray(GObject *dialog, GAsyncResult *r, gpointer paper) {
    Paper *p = paper;
    GError *why = NULL;
    g_autoptr(GOutputStream) out = gtk_print_dialog_print_finish(GTK_PRINT_DIALOG(dialog), r, &why);
    gsize n;
    const void *bytes = g_bytes_get_data(p->file, &n);
    if (!out) not_printed(why, p); else g_output_stream_write_all_async(out, bytes, n, G_PRIORITY_DEFAULT, NULL, on_sent, p);
}

static void on_pdf_bytes(GObject *file, GAsyncResult *r, gpointer paper) {
    Paper *p = paper;
    GError *why = NULL;
    gsize n = 0;
    guchar *bytes = webkit_web_resource_get_data_finish(WEBKIT_WEB_RESOURCE(file), r, &n, &why);
    if (!bytes || !n) { g_free(bytes); not_printed(why, p); return; }
    p->file = g_bytes_new_take(bytes, n);
    gtk_print_dialog_print(p->dialog, GTK_WINDOW(UI("window")), p->how, NULL, on_tray, p);
}

static void print_pdf(WebKitWebView *v, GtkPrintDialog *dialog, GtkPrintSetup *how) {
    Paper *p = g_new0(Paper, 1);
    p->dialog = g_object_ref(dialog);
    p->how = gtk_print_setup_ref(how);
    webkit_web_resource_get_data(webkit_web_view_get_main_resource(v), NULL, on_pdf_bytes, p);
}
