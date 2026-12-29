// OpenRouter only. Key lookup, FLAC encoding and TLS run off the GTK thread.
// Never pass a key to Blood, a renderer, process arguments, the environment or the profile.
#include <libsecret/secret.h>
#include <curl/curl.h>
#include <FLAC/stream_encoder.h>

#define ROUTER_ORIGIN "https://openrouter.ai/api/v1"
#define ROUTER_APP "io.github.AdarshJ173.Ichor"
static const SecretSchema router_schema = {
    .name = ROUTER_APP ".OpenRouter", .flags = SECRET_SCHEMA_DONT_MATCH_NAME,
    .attributes = {{"application", SECRET_SCHEMA_ATTRIBUTE_STRING}, {"server", SECRET_SCHEMA_ATTRIBUTE_STRING}, {NULL, 0}}
};

typedef struct {
    GByteArray *samples; // mono 16 kHz S16LE, only for dictation
    char *model;
    char *json;
} RouterRequest;

static void router_free(gpointer data) {
    RouterRequest *r = data;
    if (r->samples) {
        explicit_bzero(r->samples->data, r->samples->len);
        g_byte_array_unref(r->samples);
    }
    if (r->json) { explicit_bzero(r->json, strlen(r->json)); g_free(r->json); }
    g_free(r->model);
    g_free(r);
}

static FLAC__StreamEncoderWriteStatus flac_write(const FLAC__StreamEncoder *enc, const FLAC__byte buf[], size_t n,
                                                 uint32_t frames, uint32_t frame, void *data) {
    (void)enc; (void)frames; (void)frame;
    g_byte_array_append(data, buf, n);
    return FLAC__STREAM_ENCODER_WRITE_STATUS_OK;
}

static char *speech_body(RouterRequest *r) {
    g_autoptr(GByteArray) flac = g_byte_array_new();
    FLAC__StreamEncoder *enc = FLAC__stream_encoder_new();
    if (!enc) return NULL;
    FLAC__stream_encoder_set_channels(enc, 1);
    FLAC__stream_encoder_set_bits_per_sample(enc, 16);
    FLAC__stream_encoder_set_sample_rate(enc, 16000);
    FLAC__stream_encoder_set_compression_level(enc, 2);
    FLAC__stream_encoder_set_total_samples_estimate(enc, r->samples->len / 2);
    gboolean ok = FLAC__stream_encoder_init_stream(enc, flac_write, NULL, NULL, NULL, flac) == FLAC__STREAM_ENCODER_INIT_STATUS_OK;
    for (size_t i = 0; ok && i < r->samples->len / 2; ) {
        FLAC__int32 block[4096];
        size_t n = MIN(G_N_ELEMENTS(block), r->samples->len / 2 - i);
        for (size_t j = 0; j < n; j++) {
            const guint8 *s = r->samples->data + 2 * (i+j);
            block[j] = (int16_t)(s[0] | s[1] << 8);
        }
        ok = FLAC__stream_encoder_process_interleaved(enc, block, n);
        i += n;
    }
    ok = FLAC__stream_encoder_finish(enc) && ok;
    FLAC__stream_encoder_delete(enc);
    if (!ok) return NULL;
    g_autofree char *encoded = g_base64_encode(flac->data, flac->len);
    // The model is an internal constant selected by Blood.
    return g_strdup_printf("{\"model\":\"%s\",\"input_audio\":{\"data\":\"%s\",\"format\":\"flac\"},"
                           "\"provider\":{\"sort\":\"latency\"}}", r->model, encoded);
}

static size_t router_collect(char *chunk, size_t size, size_t count, void *data) {
    GString *reply = data;
    if (size != 1 || count > 128 * 1024 - reply->len) return 0;
    g_string_append_len(reply, chunk, count);
    return count;
}

static int router_cancel(void *cancel, curl_off_t a, curl_off_t b, curl_off_t c, curl_off_t d) {
    (void)a; (void)b; (void)c; (void)d;
    return g_cancellable_is_cancelled(cancel);
}

static void router_worker(GTask *task, gpointer sender, gpointer data, GCancellable *cancel) {
    (void)sender;
    RouterRequest *r = data;
    char *key = secret_password_lookup_sync(&router_schema, cancel, NULL,
            "application", ROUTER_APP, "server", ROUTER_ORIGIN, NULL);
    if (!key || !*key || strpbrk(key, "\r\n")) {
        secret_password_free(key);
        g_task_return_new_error(task, G_IO_ERROR, G_IO_ERROR_PERMISSION_DENIED, "OpenRouter key unavailable. Check your keyring in Settings.");
        return;
    }
    char *auth = g_strdup_printf("Authorization: Bearer %s", key);
    secret_password_free(key);
    struct curl_slist *headers = curl_slist_append(NULL, auth);
    explicit_bzero(auth, strlen(auth));
    g_free(auth);
    headers = curl_slist_append(headers, "Content-Type: application/json");
    headers = curl_slist_append(headers, "X-Title: Ichor");
    headers = curl_slist_append(headers, "Expect:");
    g_autoptr(GString) response = g_string_new(NULL);
    if (r->samples) r->json = speech_body(r);
    long status = 0;
    CURLcode result = CURLE_FAILED_INIT;
    CURL *easy = curl_easy_init();
    if (easy && r->json && !g_cancellable_is_cancelled(cancel)) {
        curl_easy_setopt(easy, CURLOPT_URL, r->samples ? ROUTER_ORIGIN "/audio/transcriptions" : ROUTER_ORIGIN "/chat/completions");
        curl_easy_setopt(easy, CURLOPT_PROTOCOLS_STR, "https");
        curl_easy_setopt(easy, CURLOPT_FOLLOWLOCATION, 0L);
        curl_easy_setopt(easy, CURLOPT_NOSIGNAL, 1L);
        curl_easy_setopt(easy, CURLOPT_CONNECTTIMEOUT, 6L);
        curl_easy_setopt(easy, CURLOPT_TIMEOUT, r->samples ? 25L : 40L);
        curl_easy_setopt(easy, CURLOPT_HTTPHEADER, headers);
        curl_easy_setopt(easy, CURLOPT_POSTFIELDS, r->json);
        curl_easy_setopt(easy, CURLOPT_WRITEFUNCTION, router_collect);
        curl_easy_setopt(easy, CURLOPT_WRITEDATA, response);
        curl_easy_setopt(easy, CURLOPT_NOPROGRESS, 0L);
        curl_easy_setopt(easy, CURLOPT_XFERINFOFUNCTION, router_cancel);
        curl_easy_setopt(easy, CURLOPT_XFERINFODATA, cancel);
        result = curl_easy_perform(easy);
        curl_easy_getinfo(easy, CURLINFO_RESPONSE_CODE, &status);
    }
    if (easy) curl_easy_cleanup(easy);
    if (headers) explicit_bzero(headers->data, strlen(headers->data));
    curl_slist_free_all(headers);
    if (g_task_return_error_if_cancelled(task)) return;
    if (result == CURLE_OK && status == 200 && g_utf8_validate(response->str, response->len, NULL)) {
        g_task_return_pointer(task, g_string_free(g_steal_pointer(&response), FALSE), g_free);
        return;
    }
    const char *message = result != CURLE_OK ? "Couldn’t reach OpenRouter. Check your connection." :
        status == 401 || status == 403 ? "OpenRouter declined access. Check your key and privacy settings." :
        status == 402 ? "OpenRouter needs credits for this model." :
        status == 429 ? "OpenRouter is busy. Try again in a moment." :
        "OpenRouter couldn’t finish. Try another model in Settings.";
    g_task_return_new_error(task, G_IO_ERROR, G_IO_ERROR_FAILED, "%s", message);
}

static void router_send(RouterRequest *request, GCancellable *cancel, GAsyncReadyCallback done, gpointer data) {
    g_autoptr(GTask) task = g_task_new(NULL, cancel, done, data);
    g_task_set_task_data(task, request, router_free);
    g_task_run_in_thread(task, router_worker);
}
