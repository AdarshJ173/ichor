// A single click-to-record input owned by a native GtkEntry. Nothing in a web
// view can start capture. A hidden entry, edit, Escape or loss of focus cancels it.
#include <pulse/pulseaudio.h>
#include <pulse/glib-mainloop.h>

#define VOICE_BYTES (16000U * 2U * 60U)
#define RIGHT_ICON GTK_ENTRY_ICON_SECONDARY
#define LEFT_ICON GTK_ENTRY_ICON_PRIMARY
static struct {
    GtkEntry *entry;
    uint32_t id, serial;
    pa_context *context;
    pa_stream *stream;
    guint clock, failed, seconds, ticks;
    char *hint;
    guint level, peak;
    RouterRequest *record;
    GCancellable *pending;
} dictation;

static void voice_idle(GtkEntry *e) {
    gtk_entry_set_icon_from_paintable(e, LEFT_ICON, NULL);
    gtk_entry_set_icon_from_paintable(e, RIGHT_ICON, icon_named("mic"));
    gtk_entry_set_icon_tooltip_text(e, RIGHT_ICON, "Dictate with OpenRouter  ·  Ctrl+Shift+M");
    gtk_entry_set_progress_fraction(e, 0);
    gtk_widget_remove_css_class(GTK_WIDGET(e), "recording");
    gtk_widget_remove_css_class(GTK_WIDGET(e), "transcribing");
}

static void voice_disconnect(void) {
    if (dictation.stream) {
        pa_stream_set_read_callback(dictation.stream, NULL, NULL);
        pa_stream_set_state_callback(dictation.stream, NULL, NULL);
        pa_stream_disconnect(dictation.stream);
        pa_stream_unref(dictation.stream);
        dictation.stream = NULL;
    }
    if (dictation.context) {
        pa_context_set_state_callback(dictation.context, NULL, NULL);
        pa_context_disconnect(dictation.context);
        pa_context_unref(dictation.context);
        dictation.context = NULL;
    }
    g_clear_handle_id(&dictation.failed, g_source_remove);
}

void ic_voice_cancel(void) {
    if (!dictation.entry) return;
    dictation.serial++;
    voice_disconnect();
    g_clear_handle_id(&dictation.clock, g_source_remove);
    if (dictation.pending) g_cancellable_cancel(dictation.pending);
    g_clear_object(&dictation.pending);
    g_clear_pointer(&dictation.record, router_free);
    gtk_entry_set_placeholder_text(dictation.entry, dictation.hint);
    g_clear_pointer(&dictation.hint, g_free);
    voice_idle(dictation.entry);
    g_clear_object(&dictation.entry);
}

int32_t ic_voice_state(void) {
    if (!dictation.entry) return 0;
    if (dictation.pending) return 3;
    return dictation.stream && pa_stream_get_state(dictation.stream) == PA_STREAM_READY ? 2 : 1;
}

static void voice_abort(const char *why) {
    ic_voice_cancel();
    toast(why);
}

static void voice_reply(GObject *o, GAsyncResult *res, gpointer serial) {
    (void)o;
    g_autoptr(GError) error = NULL;
    g_autofree char *reply = g_task_propagate_pointer(G_TASK(res), &error);
    if (!dictation.entry || ID(serial) != dictation.serial) return;
    if (error) { voice_abort(error->message); return; }
    push(EV_SPEECH, dictation.id, dictation.serial, 0, reply);
}

// Apply the reply only to the same unchanged, visible entry. Never press Enter.
void ic_voice_insert(uint32_t serial, const uint8_t *text, size_t n) {
    if (!dictation.entry || serial != dictation.serial) return;
    g_autoptr(GtkEntry) entry = g_object_ref(dictation.entry);
    ic_voice_cancel();
    if (!n || !gtk_widget_get_mapped(GTK_WIDGET(entry))) return;
    g_autofree char *words = DUP(text, n);
    GtkEditable *edit = GTK_EDITABLE(entry);
    int at = gtk_editable_get_position(edit), end = at;
    gtk_editable_get_selection_bounds(edit, &at, &end);
    const char *old = gtk_editable_get_text(edit);
    const char *right = g_utf8_offset_to_pointer(old, end);
    gboolean before = at > 0 && !g_unichar_isspace(g_utf8_get_char(g_utf8_offset_to_pointer(old, at - 1)));
    gboolean after = *right && !g_unichar_isspace(g_utf8_get_char(right)) && !g_unichar_ispunct(g_utf8_get_char(right));
    g_autofree char *add = g_strconcat(before ? " " : "", words, after ? " " : "", NULL);
    int limit = gtk_entry_get_max_length(entry);
    if (limit && g_utf8_strlen(old, -1) - (end - at) + g_utf8_strlen(add, -1) > limit) {
        toast("Too many words for this field. Try a shorter recording.");
        return;
    }
    if (at != end) gtk_editable_delete_text(edit, at, end);
    gtk_editable_insert_text(edit, add, -1, &at);
    gtk_editable_set_position(edit, at);
}

static void voice_stop(void) {
    if (!dictation.record) return;
    voice_disconnect();
    if (dictation.record->samples->len < 8000 || dictation.peak < 80) {
        voice_abort("No speech picked up. Check the microphone and try again.");
        return;
    }
    GtkEntry *e = dictation.entry;
    gtk_entry_set_placeholder_text(e, "Transcribing…");
    gtk_widget_remove_css_class(GTK_WIDGET(e), "recording");
    gtk_widget_add_css_class(GTK_WIDGET(e), "transcribing");
    gtk_entry_set_icon_from_paintable(e, LEFT_ICON, NULL);
    gtk_entry_set_icon_from_paintable(e, RIGHT_ICON, icon_named("x"));
    gtk_entry_set_icon_tooltip_text(e, RIGHT_ICON, "Transcribing…  ·  Cancel");
    dictation.pending = g_cancellable_new();
    router_send(g_steal_pointer(&dictation.record), dictation.pending, voice_reply, DATA(dictation.serial));
}

static gboolean voice_tick(gpointer unused) {
    (void)unused;
    if (dictation.pending) gtk_entry_progress_pulse(dictation.entry);
    else if (dictation.record) {
        guint seconds = dictation.record->samples->len / 32000;
        if (seconds != dictation.seconds) {
            dictation.seconds = seconds;
            g_autofree char *hint = g_strdup_printf("Listening  %u:%02u   ·   Click ✓ to finish", seconds / 60, seconds % 60);
            gtk_entry_set_placeholder_text(dictation.entry, hint);
        }
        gtk_entry_set_progress_fraction(dictation.entry, 0.025 + 0.95 * MIN(1.0, dictation.level / 10000.0));
        dictation.level = 0;
        // Five seconds without a sound from it, or longer than a minute takes.
        if (++dictation.ticks > (dictation.record->samples->len ? 800 : 62) && seconds < 60) {
            dictation.clock = 0;
            voice_abort("Microphone stopped responding.");
            return G_SOURCE_REMOVE;
        }
        if (dictation.record->samples->len >= VOICE_BYTES && dictation.context) {
            voice_disconnect();
            gtk_entry_set_placeholder_text(dictation.entry, "One minute recorded  ·  Click ✓ to transcribe");
            toast("Recording stopped. Click ✓ to transcribe or Esc to discard.");
        }
    }
    return G_SOURCE_CONTINUE;
}

static gboolean voice_error(gpointer unused) {
    (void)unused;
    dictation.failed = 0;
    voice_abort("Microphone unavailable. Check Sound settings.");
    return G_SOURCE_REMOVE;
}

static void voice_fail(void) {
    if (!dictation.failed) dictation.failed = g_idle_add(voice_error, NULL);
}

static void voice_samples(pa_stream *s, size_t offered, void *unused) {
    (void)offered; (void)unused;
    const void *data;
    size_t n = 0;
    if (pa_stream_peek(s, &data, &n) < 0) { voice_fail(); return; }
    if (!n) return;
    if (data && dictation.record) {
        GByteArray *pcm = dictation.record->samples;
        n = MIN(n, VOICE_BYTES - pcm->len) & ~(size_t)1;
        const guint8 *bytes = data;
        for (size_t i = 0; i < n; i += 2) {
            guint amplitude = abs((int16_t)(bytes[i] | bytes[i+1] << 8));
            dictation.level = MAX(dictation.level, amplitude);
        }
        dictation.peak = MAX(dictation.peak, dictation.level);
        g_byte_array_append(pcm, data, n);
    }
    pa_stream_drop(s);
}

static void voice_stream(pa_stream *s, void *unused) {
    (void)unused;
    if (!PA_STREAM_IS_GOOD(pa_stream_get_state(s))) voice_fail();
}

static void voice_connected(pa_context *c, void *unused) {
    (void)unused;
    pa_context_state_t state = pa_context_get_state(c);
    if (!PA_CONTEXT_IS_GOOD(state)) { voice_fail(); return; }
    if (state != PA_CONTEXT_READY || dictation.stream) return;
    const pa_sample_spec fmt = { PA_SAMPLE_S16LE, 16000, 1 };
    dictation.stream = pa_stream_new(c, "Ichor dictation", &fmt, NULL);
    if (!dictation.stream) { voice_fail(); return; }
    pa_stream_set_state_callback(dictation.stream, voice_stream, NULL);
    pa_stream_set_read_callback(dictation.stream, voice_samples, NULL);
    const pa_buffer_attr attr = { UINT32_MAX, UINT32_MAX, UINT32_MAX, UINT32_MAX, 1280 };
    if (pa_stream_connect_record(dictation.stream, NULL, &attr, PA_STREAM_ADJUST_LATENCY) < 0) voice_fail();
}

void ic_voice_begin(uint32_t id, const uint8_t *model, size_t n) {
    GtkWidget *w = WIDGET(id);
    if (!GTK_IS_ENTRY(w) || !gtk_widget_get_mapped(w) || !g_object_get_data(G_OBJECT(w), "dictation")) return;
    ic_voice_cancel();
    static pa_glib_mainloop *loop;
    if (!loop) loop = pa_glib_mainloop_new(NULL);
    if (!loop) { toast("Microphone unavailable"); return; }
    GtkEntry *e = GTK_ENTRY(w);
    gtk_entry_grab_focus_without_selecting(e);
    dictation.entry = g_object_ref(e);
    dictation.id = id;
    dictation.serial++;
    dictation.peak = dictation.level = dictation.ticks = 0;
    dictation.seconds = G_MAXUINT;
    dictation.hint = g_strdup(gtk_entry_get_placeholder_text(e));
    dictation.record = g_new0(RouterRequest, 1);
    dictation.record->samples = g_byte_array_sized_new(64000);
    dictation.record->model = DUP(model, n);
    gtk_widget_add_css_class(w, "recording");
    gtk_entry_set_icon_from_paintable(e, LEFT_ICON, icon_named("x"));
    gtk_entry_set_icon_tooltip_text(e, LEFT_ICON, "Discard recording  ·  Esc");
    gtk_entry_set_icon_from_paintable(e, RIGHT_ICON, icon_named("circle-check"));
    gtk_entry_set_icon_tooltip_text(e, RIGHT_ICON, "Finish and transcribe");
    dictation.clock = g_timeout_add(80, voice_tick, NULL);
    dictation.context = pa_context_new(pa_glib_mainloop_get_api(loop), "Ichor");
    if (!dictation.context) { voice_fail(); return; }
    pa_context_set_state_callback(dictation.context, voice_connected, NULL);
    if (pa_context_connect(dictation.context, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL) < 0) voice_fail();
}

static void voice_press(GtkEntry *e, GtkEntryIconPosition pos, gpointer id) {
    if (!g_object_get_data(G_OBJECT(e), "dictation")) return;
    if (e == dictation.entry && pos == RIGHT_ICON && dictation.record) { voice_stop(); return; }
    if (dictation.entry) { ic_voice_cancel(); return; }
    if (pos == RIGHT_ICON) push(EV_MIC, ID(id), 0, 0, NULL);
}

static void voice_changed(GtkEntry *e, gpointer id) {
    (void)id;
    if (e == dictation.entry) ic_voice_cancel();
}

void ic_voice_bind(uint32_t id, int32_t on) {
    GtkWidget *w = WIDGET(id);
    if (!GTK_IS_ENTRY(w)) return;
    GtkEntry *e = GTK_ENTRY(w);
    if (dictation.entry == e) ic_voice_cancel();
    if (on && !g_object_get_data(G_OBJECT(e), "dictation-bound")) {
        g_object_set_data(G_OBJECT(e), "dictation-bound", DATA(1));
        g_signal_connect(e, "icon-press", G_CALLBACK(voice_press), DATA(id));
        g_signal_connect(e, "changed", G_CALLBACK(voice_changed), DATA(id));
        g_signal_connect(e, "unmap", G_CALLBACK(voice_changed), DATA(id));
    }
    g_object_set_data(G_OBJECT(e), "dictation", on ? DATA(id) : NULL);
    if (on) voice_idle(e);
    else gtk_entry_set_icon_from_paintable(e, RIGHT_ICON, NULL);
}

static gboolean voice_key(GtkWidget *w, guint key, GdkModifierType mods) {
    if (dictation.entry && key == GDK_KEY_Escape) { ic_voice_cancel(); return TRUE; }
    if (key != GDK_KEY_m || mods != (GDK_CONTROL_MASK | GDK_SHIFT_MASK)) return FALSE;
    GtkRoot *root = gtk_widget_get_root(w);
    GtkWidget *focus = root ? gtk_root_get_focus(root) : NULL;
    GtkWidget *field = focus ? gtk_widget_get_ancestor(focus, GTK_TYPE_ENTRY) : NULL;
    gpointer id = field ? g_object_get_data(G_OBJECT(field), "dictation") : NULL;
    if (id) voice_press(GTK_ENTRY(field), RIGHT_ICON, id);
    return id != NULL;
}
