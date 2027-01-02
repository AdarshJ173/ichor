// What was written on the pages the person has read, so that one comes back by any word on it. Only on this computer, only
// when they switched it on, and sealed with a key that lives in the system's keyring. There is no index: a search opens
// every page and looks. That is fast enough, finds words of every language, and what is forgotten is really gone.
// How and why: research/reading.md.
//
// The file: KEPT_HEAD, then for each page the length of what follows, a nonce, the sealed page and its tag. A later one for
// the same address replaces an earlier one. One thread owns the file and the list of what is in it, and nothing else does.
#include <openssl/evp.h>
#include <openssl/rand.h>
#include <sys/mman.h>

#define KEPT_HEAD "ichkept1"
enum { KEPT_MOST = 5000, KEPT_KEY = 32, KEPT_NONCE = 12, KEPT_TAG = 16, KEPT_PAGE = 256 * 1024, KEPT_ROOM = 64 * 1024 * 1024, KEPT_WORDS = 8, KEPT_SHOWN = 20, KEPT_NEAR = 240 };
// EV_KEPT with `id` 0 speaks of the key: `a` is one of these. With 1 it has what a search found: `a` is its number, `b` how
// many thousandths of a second it took. With 2 `a` is how many pages there are, and `b` how many bytes they take.
enum { KEPT_NO_KEY, KEPT_READY, KEPT_NO_KEYRING };

static const SecretSchema kept_schema = {
    .name = ROUTER_APP ".Kept", .flags = SECRET_SCHEMA_DONT_MATCH_NAME,
    .attributes = {{"application", SECRET_SCHEMA_ATTRIBUTE_STRING}, {"use", SECRET_SCHEMA_ATTRIBUTE_STRING}, {NULL, 0}}
};

typedef struct { char *url; gint64 when; guint64 at; guint32 n; } Kept;
typedef struct { const char *url, *title, *text; gsize url_n, title_n, text_n; gint64 when; } KeptPage;
typedef enum { KEPT_LOAD, KEPT_ADD, KEPT_FIND, KEPT_FORGET, KEPT_END } KeptWhat;
typedef struct { KeptWhat what; char *url, *title, *text; gint64 when; guint8 key[KEPT_KEY]; } KeptJob;

static GThreadPool *kept_pool;
static gint kept_run;  // The number of the last search. An earlier one ends early.
// Only for the thread:
static GArray *kept_all;
static int kept_file = -1;
static guint64 kept_size;
static guint8 kept_key[KEPT_KEY];
static EVP_CIPHER_CTX *kept_ctx;
static guint8 kept_room[KEPT_PAGE], kept_flat[KEPT_PAGE];

typedef struct { uint32_t id; int64_t a, b; char *text; } KeptWord;
static gboolean kept_said(gpointer data) {
    KeptWord *w = data;
    push(EV_KEPT, w->id, w->a, w->b, w->text);
    g_free(w->text);
    g_free(w);
    return G_SOURCE_REMOVE;
}
static void kept_say(uint32_t id, int64_t a, int64_t b, char *text) {
    KeptWord *w = g_new(KeptWord, 1);
    *w = (KeptWord){ id, a, b, text };
    g_idle_add(kept_said, w);
}

static void kept_drop(gpointer data) { g_free(((Kept *)data)->url); }

// ---------------------------------------------------------------- the file

static guint32 kept_read32(const guint8 *p) { return p[0] | p[1] << 8 | p[2] << 16 | (guint32)p[3] << 24; }
static void kept_put32(GByteArray *to, guint32 n) {
    guint8 b[4] = { n & 255, n >> 8 & 255, n >> 16 & 255, n >> 24 };
    g_byte_array_append(to, b, 4);
}

static gboolean kept_open(const guint8 *at, guint32 n, KeptPage *page) {
    int done = 0, more = 0;
    if (n < KEPT_NONCE + KEPT_TAG + 16 || n - KEPT_NONCE - KEPT_TAG > sizeof kept_room) return FALSE;
    int size = (int)(n - KEPT_NONCE - KEPT_TAG);
    if (EVP_DecryptInit_ex(kept_ctx, EVP_aes_256_gcm(), NULL, kept_key, at) != 1
        || EVP_DecryptUpdate(kept_ctx, kept_room, &done, at + KEPT_NONCE, size) != 1
        || EVP_CIPHER_CTX_ctrl(kept_ctx, EVP_CTRL_GCM_SET_TAG, KEPT_TAG, (void *)(at + n - KEPT_TAG)) != 1
        || EVP_DecryptFinal_ex(kept_ctx, kept_room + done, &more) != 1) return FALSE;
    guint64 url = kept_read32(kept_room + 8), title = kept_read32(kept_room + 12);
    if (16 + url + title > (guint64)size) return FALSE;
    const char *text = (const char *)kept_room + 16;
    *page = (KeptPage){ .url = text, .title = text + url, .text = text + url + title, .url_n = url, .title_n = title,
                        .text_n = (gsize)size - 16 - url - title,
                        .when = (gint64)((guint64)kept_read32(kept_room) | (guint64)kept_read32(kept_room + 4) << 32) };
    return TRUE;
}

static GByteArray *kept_sealed(const KeptJob *job) {
    gsize url = strlen(job->url), title = strlen(job->title), text = strlen(job->text);
    if (16 + url + title + text > KEPT_PAGE) return NULL;
    g_autoptr(GByteArray) plain = g_byte_array_new();
    kept_put32(plain, (guint32)((guint64)job->when & 0xffffffff));
    kept_put32(plain, (guint32)((guint64)job->when >> 32));
    kept_put32(plain, (guint32)url);
    kept_put32(plain, (guint32)title);
    g_byte_array_append(plain, (const guint8 *)job->url, (guint)url);
    g_byte_array_append(plain, (const guint8 *)job->title, (guint)title);
    g_byte_array_append(plain, (const guint8 *)job->text, (guint)text);
    guint8 nonce[KEPT_NONCE];
    if (RAND_bytes(nonce, sizeof nonce) != 1) return NULL;
    GByteArray *out = g_byte_array_new();
    kept_put32(out, KEPT_NONCE + plain->len + KEPT_TAG);
    g_byte_array_append(out, nonce, sizeof nonce);
    guint at = out->len;
    g_byte_array_set_size(out, at + plain->len + KEPT_TAG);
    int done = 0, more = 0;
    if (EVP_EncryptInit_ex(kept_ctx, EVP_aes_256_gcm(), NULL, kept_key, nonce) == 1
        && EVP_EncryptUpdate(kept_ctx, out->data + at, &done, plain->data, (int)plain->len) == 1
        && EVP_EncryptFinal_ex(kept_ctx, out->data + at + done, &more) == 1
        && EVP_CIPHER_CTX_ctrl(kept_ctx, EVP_CTRL_GCM_GET_TAG, KEPT_TAG, out->data + at + plain->len) == 1) return out;
    g_byte_array_unref(out);
    return NULL;
}

static gboolean kept_write(int file, const guint8 *data, gsize n) {
    while (n) {
        gssize went = write(file, data, n);
        if (went < 0 && errno == EINTR) continue;
        if (went <= 0) return FALSE;
        data += went;
        n -= (gsize)went;
    }
    return TRUE;
}

static char *kept_path(const char *end) { return g_strconcat(data_dir, "/reading", end, NULL); }

// The file as it is now, to read in.
static const guint8 *kept_map(void) {
    if (kept_file < 0 || kept_size <= strlen(KEPT_HEAD)) return NULL;
    void *all = mmap(NULL, kept_size, PROT_READ, MAP_SHARED, kept_file, 0);
    if (all == MAP_FAILED) return NULL;
    madvise(all, kept_size, MADV_SEQUENTIAL);
    return all;
}

static guint64 kept_alive(void) {
    guint64 n = strlen(KEPT_HEAD);
    for (guint i = 0; i < kept_all->len; i++) n += 4 + g_array_index(kept_all, Kept, i).n;
    return n;
}

static void kept_count(void) { kept_say(2, kept_all->len, (int64_t)kept_size, NULL); }

// Writes only what is still in the list to a new file. The old one goes.
static gboolean kept_rewrite(void) {
    g_autofree char *path = kept_path(""), *fresh = kept_path(".new");
    const guint8 *old = kept_map();
    int file = open(fresh, O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    gboolean fine = file >= 0 && kept_write(file, (const guint8 *)KEPT_HEAD, strlen(KEPT_HEAD)) && (old || !kept_all->len);
    for (guint i = 0; fine && i < kept_all->len; i++) {
        const Kept *k = &g_array_index(kept_all, Kept, i);
        fine = kept_write(file, old + k->at - 4, 4 + (gsize)k->n);
    }
    if (old) munmap((void *)old, kept_size);
    fine = fine && fdatasync(file) == 0 && rename(fresh, path) == 0;
    if (!fine) { if (file >= 0) close(file); unlink(fresh); return FALSE; }
    if (kept_file >= 0) close(kept_file);
    kept_file = file;
    kept_size = strlen(KEPT_HEAD);
    for (guint i = 0; i < kept_all->len; i++) {
        Kept *k = &g_array_index(kept_all, Kept, i);
        k->at = kept_size + 4;
        kept_size = k->at + k->n;
    }
    return TRUE;
}

static void kept_tidy(void) {
    guint64 alive = kept_alive();
    if (kept_all->len <= KEPT_MOST && alive <= KEPT_ROOM && kept_size <= alive * 2 + 4 * 1024 * 1024) return;
    guint extra = 0;
    while (kept_all->len - extra > KEPT_MOST - 200 || (alive > KEPT_ROOM / 8 * 7 && extra < kept_all->len)) alive -= 4 + g_array_index(kept_all, Kept, extra++).n;
    if (extra) g_array_remove_range(kept_all, 0, extra);
    kept_rewrite();
}

static void kept_shut(void) {
    if (kept_file >= 0) close(kept_file);
    kept_file = -1;
    kept_size = 0;
    if (kept_all) g_array_set_size(kept_all, 0);
}

static void kept_load(const KeptJob *job) {
    if (kept_file >= 0) { kept_count(); return; }
    memcpy(kept_key, job->key, KEPT_KEY);
    if (!kept_all) { kept_all = g_array_new(FALSE, FALSE, sizeof(Kept)); g_array_set_clear_func(kept_all, kept_drop); }
    if (!kept_ctx) kept_ctx = EVP_CIPHER_CTX_new();
    g_autofree char *path = kept_path("");
    kept_file = open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    struct stat is;
    if (kept_file < 0 || fstat(kept_file, &is)) { kept_shut(); return; }
    kept_size = (guint64)is.st_size;
    gsize head = strlen(KEPT_HEAD);
    const guint8 *all = kept_map();
    guint64 at = head, bad = 0;
    if (all && !memcmp(all, KEPT_HEAD, head)) {
        g_autoptr(GHashTable) there = g_hash_table_new(g_str_hash, g_str_equal);
        while (at + 4 <= kept_size) {
            guint32 n = kept_read32(all + at);
            if (n > KEPT_PAGE + 64 || at + 4 + n > kept_size) break;
            KeptPage page;
            if (kept_open(all + at + 4, n, &page)) {
                Kept k = { g_strndup(page.url, page.url_n), page.when, at + 4, n };
                gpointer old = g_hash_table_lookup(there, k.url);
                // The one before it stays in the list for now, without an address.
                if (old) g_array_index(kept_all, Kept, GPOINTER_TO_UINT(old) - 1).n = 0;
                g_array_append_val(kept_all, k);
                g_hash_table_replace(there, k.url, GUINT_TO_POINTER(kept_all->len));
            } else bad++;
            at += 4 + (guint64)n;
        }
    }
    if (all) munmap((void *)all, kept_size);
    for (guint i = kept_all->len; i--;) if (!g_array_index(kept_all, Kept, i).n) g_array_remove_index(kept_all, i);
    // An end that was cut off, pages for another key, or no file yet: what can be read is written anew.
    if (at != kept_size || bad || !all) { if (!kept_rewrite()) { kept_shut(); return; } }
    kept_tidy();
    kept_count();
}

static int kept_place(const char *url) {
    for (guint i = kept_all->len; i--;) if (!strcmp(g_array_index(kept_all, Kept, i).url, url)) return (int)i;
    return -1;
}

static void kept_add(const KeptJob *job) {
    if (kept_file < 0) return;
    g_autoptr(GByteArray) sealed = kept_sealed(job);
    if (!sealed) return;
    if (lseek(kept_file, (off_t)kept_size, SEEK_SET) < 0 || !kept_write(kept_file, sealed->data, sealed->len)) {
        if (ftruncate(kept_file, (off_t)kept_size)) kept_shut();
        return;
    }
    int old = kept_place(job->url);
    if (old >= 0) g_array_remove_index(kept_all, (guint)old);
    Kept k = { g_strdup(job->url), job->when, kept_size + 4, sealed->len - 4 };
    g_array_append_val(kept_all, k);
    kept_size += sealed->len;
    kept_tidy();
    kept_count();
}

// Everything since a moment, one page, or with an address that ends in "/*" a whole site.
static void kept_forget(const KeptJob *job) {
    if (kept_file < 0) return;
    gsize n = strlen(job->url);
    gboolean site = g_str_has_suffix(job->url, "/*");
    guint before = kept_all->len;
    for (guint i = kept_all->len; i--;) {
        const Kept *k = &g_array_index(kept_all, Kept, i);
        if (!n ? k->when >= job->when : site ? !strncmp(k->url, job->url, n - 1) : !strcmp(k->url, job->url)) g_array_remove_index(kept_all, i);
    }
    if (kept_all->len != before) kept_rewrite();
    kept_count();
}

// ---------------------------------------------------------------- looking

// Small letters without accents, and plain quotes: what people type finds what is written. Up to three bytes for a letter.
typedef struct { guint8 n, to[3]; } KeptLetter;
enum { KEPT_LETTERS = 0x2100 };
static KeptLetter kept_letters[KEPT_LETTERS];

static void kept_learn_letters(void) {
    if (kept_letters['a'].n) return;
    for (gunichar c = 0; c < KEPT_LETTERS; c++) {
        gunichar parts[4], to = c < 32 || c == 0x7f || c == 0xa0 ? ' ' : c;
        gsize n = c < 128 ? 1 : g_unichar_fully_decompose(c, FALSE, parts, 4);
        gboolean accents = n > 1;
        for (gsize i = 1; i < n && i < 4; i++) accents = accents && parts[i] >= 0x300 && parts[i] < 0x370;
        if (accents) to = parts[0];
        to = g_unichar_tolower(to);
        if (c >= 0x2018 && c <= 0x201b) to = '\'';
        if (c >= 0x201c && c <= 0x201f) to = '"';
        if (c >= 0x2010 && c <= 0x2015) to = '-';
        char as[6];
        int size = g_unichar_to_utf8(to, as);
        // Never longer than it was.
        if (size > (c < 0x80 ? 1 : c < 0x800 ? 2 : 3)) size = g_unichar_to_utf8(c, as);
        if ((c >= 0x300 && c < 0x370) || c == 0xad || c == 0x200b) size = 0;
        kept_letters[c].n = (guint8)size;
        memcpy(kept_letters[c].to, as, (gsize)size);
    }
    kept_letters['a'].n = 1;
}

// Writes `in` that way to `out` and says how long it is. With a `stop` it says instead where in `in` that place is.
static gsize kept_plain(const guint8 *in, gsize n, guint8 *out, gsize stop) {
    gsize i = 0, o = 0;
    while (i < n && o < stop) {
        guint8 c = in[i];
        if (c < 0x80) { if (out) out[o] = kept_letters[c].to[0]; o++; i++; continue; }
        gsize size = c < 0xe0 ? 2 : c < 0xf0 ? 3 : 4;
        if (i + size > n) break;
        gunichar u = size == 2 ? (gunichar)(c & 31) << 6 | (in[i + 1] & 63) : size == 3 ? (gunichar)(c & 15) << 12 | (gunichar)(in[i + 1] & 63) << 6 | (in[i + 2] & 63) : KEPT_LETTERS;
        const guint8 *from = u < KEPT_LETTERS ? kept_letters[u].to : in + i;
        gsize long_ = u < KEPT_LETTERS ? kept_letters[u].n : size;
        if (out) memcpy(out + o, from, long_);
        o += long_;
        i += size;
    }
    return stop == G_MAXSIZE ? o : i;
}

typedef struct { const guint8 *at; gsize n; } KeptTerm;

static gboolean kept_letter(guint8 c) { return c >= 0x80 || g_ascii_isalnum(c); }

// The next place where a word starts with `t`. Where words aren't written apart, as in Chinese, any place will do.
static gssize kept_next(const guint8 *in, gsize n, gsize from, KeptTerm t) {
    while (from + t.n <= n) {
        const guint8 *hit = memmem(in + from, n - from, t.at, t.n);
        if (!hit) return -1;
        gsize at = (gsize)(hit - in);
        if (at == 0 || t.at[0] >= 0xe0 || !kept_letter(t.at[0]) || !kept_letter(in[at - 1])) return (gssize)at;
        from = at + 1;
    }
    return -1;
}

typedef struct { guint32 page; int score; gsize at; } KeptHit;
static int kept_better(gconstpointer a, gconstpointer b) {
    const KeptHit *x = a, *y = b;
    return x->score != y->score ? y->score - x->score : (int)y->page - (int)x->page;
}

// How well a page fits, or 0. `at` is the place in its text that has most of the words close together.
static int kept_weigh(const KeptPage *p, const KeptTerm *terms, guint count, KeptTerm whole, gsize *at) {
    gsize head = kept_plain((const guint8 *)p->url, p->url_n + p->title_n, kept_flat, G_MAXSIZE);
    gsize title = head - MIN(head, kept_plain((const guint8 *)p->title, p->title_n, NULL, G_MAXSIZE));
    guint8 *text = kept_flat + head;
    gsize n = kept_plain((const guint8 *)p->text, p->text_n, text, G_MAXSIZE);
    guint named = 0, here = 0;
    gssize next[KEPT_WORDS];
    for (guint i = 0; i < count; i++) {
        next[i] = kept_next(text, n, 0, terms[i]);
        gboolean in_head = kept_next(kept_flat, head, 0, terms[i]) >= 0;
        if (next[i] < 0 && !in_head) return 0;
        here += next[i] >= 0;
        named += kept_next(kept_flat + title, head - title, 0, terms[i]) >= 0;
    }
    if (!here) return 0;
    gssize phrase = count > 1 ? kept_next(text, n, 0, whole) : -1;
    guint best = 0, places = 0;
    if (phrase >= 0) { *at = (gsize)phrase; best = here; }
    // Goes through all places from the first on, and counts which words come soon after each.
    for (; places < 400; places++) {
        gssize first = -1;
        guint which = 0, near = 0;
        for (guint i = 0; i < count; i++) if (next[i] >= 0 && (first < 0 || next[i] < first)) { first = next[i]; which = i; }
        if (first < 0) break;
        for (guint i = 0; i < count; i++) near += next[i] >= 0 && next[i] < first + KEPT_NEAR;
        if (near > best) { best = near; *at = (gsize)first; }
        next[which] = kept_next(text, n, (gsize)first + 1, terms[which]);
    }
    return 1 + (int)(best * 100 / count) + (phrase >= 0 ? 60 : 0) + (int)(named * 40 / count) + (int)MIN(places, 20);
}

// The words around a place, in one line, with \2 and \3 around what was looked for.
static char *kept_around(const KeptPage *p, gsize place, const KeptTerm *terms, guint count) {
    gsize at = kept_plain((const guint8 *)p->text, p->text_n, NULL, place), from = at, to = at;
    const char *t = p->text;
    while (from > 0 && at - from < 50 && t[from - 1] != '\n') from--;
    if (from > 0 && t[from - 1] != '\n') while (from < at && t[from - 1] != ' ') from++;
    while (from < at && ((guint8)t[from] & 0xc0) == 0x80) from++;
    while (to < p->text_n && to - from < 220) to++;
    if (to < p->text_n) { gsize end = to; while (end > at && t[end] != ' ' && t[end] != '\n') end--; if (end > at + 20) to = end; }
    while (to < p->text_n && ((guint8)t[to] & 0xc0) == 0x80) to++;
    guint8 flat[512];
    gsize n = to - from, flat_n = kept_plain((const guint8 *)t + from, n, flat, G_MAXSIZE);
    g_autofree guint8 *starts = g_new0(guint8, n + 1), *ends = g_new0(guint8, n + 1);
    for (guint i = 0; i < count; i++)
        for (gssize hit = kept_next(flat, flat_n, 0, terms[i]); hit >= 0; hit = kept_next(flat, flat_n, (gsize)hit + 1, terms[i])) {
            starts[kept_plain((const guint8 *)t + from, n, NULL, (gsize)hit)]++;
            ends[kept_plain((const guint8 *)t + from, n, NULL, (gsize)hit + terms[i].n)]++;
        }
    GString *out = g_string_new(from > 0 && t[from - 1] != '\n' ? "…" : NULL);
    for (gsize i = 0, deep = 0; i <= n; i++) {
        if (ends[i]) { deep -= ends[i]; if (!deep) g_string_append_c(out, 3); }
        if (starts[i]) { if (!deep) g_string_append_c(out, 2); deep += starts[i]; }
        if (i < n) g_string_append_c(out, (guint8)t[from + i] < 32 ? ' ' : t[from + i]);
    }
    if (to < p->text_n) g_string_append(out, "…");
    return g_string_free(out, FALSE);
}

// The address with the words at that place behind it, so the page opens there. Sites never see that part.
static char *kept_spot(const KeptPage *p, gsize place) {
    gsize at = kept_plain((const guint8 *)p->text, p->text_n, NULL, place), to = at;
    for (guint words = 0; to < p->text_n && p->text[to] != '\n' && to - at < 80; to++) if (p->text[to] == ' ' && ++words == 5) break;
    while (to < p->text_n && ((guint8)p->text[to] & 0xc0) == 0x80) to++;
    if (to < p->text_n && to - at >= 80) { gsize end = to; while (end > at && p->text[end] != ' ') end--; if (end > at) to = end; }
    g_autofree char *url = g_strndup(p->url, p->url_n), *words = g_strndup(p->text + at, to - at), *safe = g_uri_escape_string(words, NULL, FALSE);
    g_autoptr(GString) spot = g_string_new(safe);
    g_string_replace(spot, "-", "%2D", 0);
    return g_strconcat(url, strchr(url, '#') ? "" : "#", ":~:text=", spot->str, NULL);
}

static void kept_line(GString *out, const char *text, gsize n) { for (gsize i = 0; i < n; i++) g_string_append_c(out, (guint8)text[i] < 32 && text[i] != 2 && text[i] != 3 ? ' ' : text[i]); }

static void kept_find(const KeptJob *job) {
    gint64 begun = g_get_monotonic_time();
    gint run = (gint)job->when;
    GString *out = g_string_new(NULL);
    kept_learn_letters();
    guint8 asked[512];
    gsize n = strlen(job->text), count = 0;
    n = n > sizeof asked ? 0 : kept_plain((const guint8 *)job->text, n, asked, G_MAXSIZE);
    KeptTerm terms[KEPT_WORDS], whole = { asked, n };
    for (gsize i = 0; i < n && count < KEPT_WORDS;) {
        while (i < n && asked[i] == ' ') i++;
        gsize from = i;
        while (i < n && asked[i] != ' ') i++;
        if (i > from) terms[count++] = (KeptTerm){ asked + from, i - from };
    }
    const guint8 *all = count && kept_all ? kept_map() : NULL;
    if (all) {
        g_autoptr(GArray) hits = g_array_new(FALSE, FALSE, sizeof(KeptHit));
        KeptPage page;
        for (guint i = kept_all->len; i-- && g_atomic_int_get(&kept_run) == run;) {
            const Kept *k = &g_array_index(kept_all, Kept, i);
            KeptHit hit = { i, 0, 0 };
            if (!kept_open(all + k->at, k->n, &page) || !(hit.score = kept_weigh(&page, terms, (guint)count, whole, &hit.at))) continue;
            gint64 days = (g_get_real_time() / G_USEC_PER_SEC - k->when) / 86400;
            hit.score += days < 1 ? 30 : days < 7 ? 24 : days < 31 ? 16 : days < 120 ? 8 : 0;
            g_array_append_val(hits, hit);
        }
        g_array_sort(hits, kept_better);
        for (guint i = 0; i < hits->len && i < KEPT_SHOWN; i++) {
            const KeptHit *hit = &g_array_index(hits, KeptHit, i);
            const Kept *k = &g_array_index(kept_all, Kept, hit->page);
            if (!kept_open(all + k->at, k->n, &page)) continue;
            g_autofree char *around = kept_around(&page, hit->at, terms, (guint)count), *spot = kept_spot(&page, hit->at);
            g_string_append_printf(out, "%" G_GINT64_FORMAT "\t%s\t%s\t", k->when, k->url, spot);
            kept_line(out, page.title, page.title_n);
            g_string_append_c(out, '\t');
            kept_line(out, around, strlen(around));
            g_string_append_c(out, '\n');
        }
        munmap((void *)all, kept_size);
    }
    explicit_bzero(kept_room, sizeof kept_room);
    explicit_bzero(kept_flat, sizeof kept_flat);
    if (g_atomic_int_get(&kept_run) != run) { g_string_free(out, TRUE); return; }
    kept_say(1, run, (g_get_monotonic_time() - begun) / 1000, g_string_free(out, FALSE));
}

static void kept_work(gpointer data, gpointer unused) {
    (void)unused;
    KeptJob *job = data;
    switch (job->what) {
        case KEPT_LOAD: kept_load(job); break;
        case KEPT_ADD: kept_add(job); break;
        case KEPT_FIND: kept_find(job); break;
        case KEPT_FORGET: kept_forget(job); break;
        case KEPT_END: {
            g_autofree char *path = kept_path("");
            kept_shut();
            unlink(path);
            explicit_bzero(kept_key, sizeof kept_key);
            kept_say(2, 0, 0, NULL);
        }
    }
    g_free(job->url);
    g_free(job->title);
    g_free(job->text);
    explicit_bzero(job, sizeof *job);
    g_free(job);
}

static void kept_hand(KeptJob job) {
    if (!kept_pool) kept_pool = g_thread_pool_new(kept_work, NULL, 1, FALSE, NULL);
    g_thread_pool_push(kept_pool, g_memdup2(&job, sizeof job), NULL);
}

// ---------------------------------------------------------------- the key

static void kept_use(const guint8 key[KEPT_KEY]) {
    KeptJob job = { .what = KEPT_LOAD };
    memcpy(job.key, key, KEPT_KEY);
    kept_hand(job);
    explicit_bzero(&job, sizeof job);
    push(EV_KEPT, 0, KEPT_READY, 0, NULL);
}

// Only a key that the keyring has taken is used. With another one everything would be lost at the next start.
static void kept_stored(GObject *o, GAsyncResult *res, gpointer data) {
    (void)o;
    guint8 *key = data;
    if (secret_password_store_finish(res, NULL)) kept_use(key); else push(EV_KEPT, 0, KEPT_NO_KEYRING, 0, NULL);
    explicit_bzero(key, KEPT_KEY);
    g_free(key);
}

static void kept_looked(GObject *o, GAsyncResult *res, gpointer make) {
    (void)o;
    g_autoptr(GError) error = NULL;
    char *word = secret_password_lookup_finish(res, &error);
    gsize n = 0;
    guint8 *key = word ? g_base64_decode(word, &n) : NULL;
    secret_password_free(word);
    if (key && n == KEPT_KEY) kept_use(key);
    else if (error) push(EV_KEPT, 0, KEPT_NO_KEYRING, 0, NULL);
    else if (!make) push(EV_KEPT, 0, KEPT_NO_KEY, 0, NULL);
    else {
        guint8 *fresh = g_malloc(KEPT_KEY);
        if (RAND_bytes(fresh, KEPT_KEY) != 1) { g_free(fresh); push(EV_KEPT, 0, KEPT_NO_KEYRING, 0, NULL); return; }
        char *text = g_base64_encode(fresh, KEPT_KEY);
        secret_password_store(&kept_schema, SECRET_COLLECTION_DEFAULT, "Ichor: the pages you have read", text, NULL, kept_stored, fresh,
                              "application", ROUTER_APP, "use", "reading", NULL);
        wipe(text);
    }
    if (key) { explicit_bzero(key, n); g_free(key); }
}

// Gets the key from the keyring, or with `make` a new one when there is none. The answer comes as EV_KEPT.
void ic_kept_open(int32_t make) { secret_password_lookup(&kept_schema, NULL, kept_looked, DATA(make ? 1 : 0), "application", ROUTER_APP, "use", "reading", NULL); }

static void kept_cleared(GObject *o, GAsyncResult *res, gpointer data) { (void)o; (void)data; secret_password_clear_finish(res, NULL); }

// The pages and the key go.
void ic_kept_end(void) {
    g_atomic_int_inc(&kept_run);
    kept_hand((KeptJob){ .what = KEPT_END });
    secret_password_clear(&kept_schema, NULL, kept_cleared, NULL, "application", ROUTER_APP, "use", "reading", NULL);
}

// ---------------------------------------------------------------- what Blood asks for

typedef struct { char *uri, *page; } KeptLook;

static void kept_taken(GObject *o, GAsyncResult *r, gpointer data) {
    KeptLook *look = data;
    WebKitWebView *v = WEBKIT_WEB_VIEW(o);
    g_autoptr(JSCValue) said = webkit_web_view_call_async_javascript_function_finish(v, r, NULL);
    g_autofree char *text = said && jsc_value_is_string(said) ? jsc_value_to_string(said) : NULL;
    const char *title = webkit_web_view_get_title(v);
    // By now it may be another page.
    if (text && *text && !g_strcmp0(webkit_web_view_get_uri(v), look->uri))
        kept_hand((KeptJob){ .what = KEPT_ADD, .url = g_steal_pointer(&look->page), .title = g_strdup(title ? title : ""), .text = g_steal_pointer(&text), .when = g_get_real_time() / G_USEC_PER_SEC });
    g_free(look->uri);
    g_free(look->page);
    g_free(look);
}

// Keeps what is written on the page of a view under the address `page`, if it is something to read. See ui/keep.js.
void ic_kept_take(uint32_t id, const uint8_t *page, size_t n) {
    static const char script[] = {
#embed "ui/keep.js" suffix(,)
        0
    };
    WebKitWebView *v = VIEW(id);
    if (!v) return;
    WebKitWebResource *main = webkit_web_view_get_main_resource(v);
    WebKitURIResponse *answer = main ? webkit_web_resource_get_response(main) : NULL;
    SoupMessageHeaders *head = answer ? webkit_uri_response_get_http_headers(answer) : NULL;
    const char *stores = head ? soup_message_headers_get_list(head, "Cache-Control") : NULL;
    g_autofree char *says = g_ascii_strdown(stores ? stores : "", -1);
    KeptLook *look = g_new(KeptLook, 1);
    *look = (KeptLook){ g_strdup(webkit_web_view_get_uri(v)), DUP(page, n) };
    webkit_web_view_call_async_javascript_function(v, script, -1, g_variant_new_parsed("{'strict': <%i>}", strstr(says, "no-store") ? 1 : 0), PAGE_WORLD, NULL, NULL, kept_taken, look);
}

// Looks for words. The answer has the number `run`, and a line for each page: when, its address, its address at the right
// place, its name, and the words around.
void ic_kept_find(int32_t run, const uint8_t *words, size_t n) {
    g_atomic_int_set(&kept_run, run);
    kept_hand((KeptJob){ .what = KEPT_FIND, .text = DUP(words, n), .when = run });
}

void ic_kept_forget(int64_t moment, const uint8_t *page, size_t n) { kept_hand((KeptJob){ .what = KEPT_FORGET, .url = DUP(page, n), .when = moment }); }
