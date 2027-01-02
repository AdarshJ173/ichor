// Spelling. WebKit asks a library called Enchant, which finds nothing on most computers: it needs a checker and a dictionary
// installed for the whole system. So Ichor answers these eleven questions itself. The program comes before every library
// when a name is looked up, and nothing of this leaves the browser's own process.
//
// Dictionaries come from a folder beside the program, from this person, or from the system, all in Hunspell's format. The
// checker (spelling/src/lib.rs) is opened at the first word somebody writes.

#include <dlfcn.h>

typedef struct {
    char *tag, *rules, *words;
    void *checker;
    gboolean tried;
} Dictionary;

static char *asked;  // the word WebKit wanted better ones for last, which is the one its open menu is about
enum { GUESSES = 5 };

static GHashTable *dictionaries;  // tag -> Dictionary, all that were ever asked for
static GHashTable *own_words;  // what the person added, and what they ignore until Ichor ends. The value is set for the first kind.
static struct {
    void *(*open)(const char *, const char *);
    int32_t (*check)(const void *, const uint8_t *, size_t);
    char *(*suggest)(const void *, const uint8_t *, size_t);
    void (*release)(char *);
} spell;

static char *beside_program(const char *name) {
    g_autofree char *binary = g_file_read_link("/proc/self/exe", NULL), *parent = binary ? g_path_get_dirname(binary) : NULL;
    return parent ? g_build_filename(parent, name, NULL) : NULL;
}

static gboolean spell_ready(void) {
    static gboolean tried;
    if (tried) return spell.open != NULL;
    tried = TRUE;
    g_autofree char *path = beside_program("spelling/libichor-spell.so");
    struct stat exe;
    if (!path || stat("/proc/self/exe", &exe) != 0 || !trusted_path(path, exe.st_uid, FALSE)) return FALSE;
    void *lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!lib) { g_printerr("ichor: no spelling: %s\n", dlerror()); return FALSE; }
    *(void **)&spell.check = dlsym(lib, "ichor_spell_check");
    *(void **)&spell.suggest = dlsym(lib, "ichor_spell_suggest");
    *(void **)&spell.release = dlsym(lib, "ichor_spell_free");
    if (spell.check && spell.suggest && spell.release) *(void **)&spell.open = dlsym(lib, "ichor_spell_open");
    return spell.open != NULL;
}

// A folder's pair of files for a language, such as de_DE.aff and de_DE.dic.
static Dictionary *pair_in(const char *dir, const char *tag) {
    g_autofree char *rules = g_strdup_printf("%s/%s.aff", dir, tag), *words = g_strdup_printf("%s/%s.dic", dir, tag);
    if (!g_file_test(rules, G_FILE_TEST_IS_REGULAR) || !g_file_test(words, G_FILE_TEST_IS_REGULAR)) return NULL;
    Dictionary *d = g_new0(Dictionary, 1);
    d->tag = g_strdup(tag);
    d->rules = g_steal_pointer(&rules);
    d->words = g_steal_pointer(&words);
    return d;
}

static GPtrArray *word_folders(void) {
    static GPtrArray *all;
    if (all) return all;
    all = g_ptr_array_new();
    char *own = beside_program("spelling");
    if (own) g_ptr_array_add(all, own);
    g_ptr_array_add(all, g_build_filename(g_get_user_data_dir(), "hunspell", NULL));
    g_ptr_array_add(all, g_build_filename(g_get_user_config_dir(), "enchant", "hunspell", NULL));
    for (const char *const *dir = g_get_system_data_dirs(); *dir; dir++) {
        g_ptr_array_add(all, g_build_filename(*dir, "hunspell", NULL));
        g_ptr_array_add(all, g_build_filename(*dir, "myspell", "dicts", NULL));
        g_ptr_array_add(all, g_build_filename(*dir, "myspell", NULL));
    }
    return all;
}

static Dictionary *dictionary(const char *tag) {
    if (!tag || !*tag || strchr(tag, '/') || *tag == '.') return NULL;
    if (!dictionaries) dictionaries = g_hash_table_new(g_str_hash, g_str_equal);
    Dictionary *d = g_hash_table_lookup(dictionaries, tag);
    GPtrArray *all = word_folders();
    for (guint i = 0; !d && i < all->len; i++) if ((d = pair_in(all->pdata[i], tag))) g_hash_table_insert(dictionaries, d->tag, d);
    return d;
}

static void *checker(Dictionary *d) {
    if (!d->tried && spell_ready()) {
        d->checker = spell.open(d->rules, d->words);
        if (!d->checker) g_printerr("ichor: can't read the dictionary %s\n", d->words);
    }
    d->tried = TRUE;
    return d->checker;
}

static char *own_words_file(void) { return g_build_filename(data_dir, "words.txt", NULL); }

static GHashTable *my_words(void) {
    if (own_words) return own_words;
    own_words = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL);
    g_autofree char *path = own_words_file(), *text = NULL;
    gsize n = 0;
    if (!g_file_get_contents(path, &text, &n, NULL) || n > 1024 * 1024 || !g_utf8_validate(text, (gssize)n, NULL)) return own_words;
    g_auto(GStrv) lines = g_strsplit(text, "\n", -1);
    for (char **w = lines; *w; w++) if (**w) g_hash_table_insert(own_words, g_utf8_casefold(*w, -1), DATA(1));
    return own_words;
}

static char *word_of(const char *word, ssize_t n) { return n < 0 ? g_strdup(word) : g_strndup(word, (gsize)n); }

// ---------------------------------------------------------------- what WebKit asks. The shapes are Enchant's.

#define ANSWER __attribute__((visibility("default"), used))

ANSWER void *enchant_broker_init(void) {
    static int one;
    return &one;
}

ANSWER int enchant_broker_dict_exists(void *broker, const char *tag) {
    (void)broker;
    return dictionary(tag) != NULL;
}

ANSWER void *enchant_broker_request_dict(void *broker, const char *tag) {
    (void)broker;
    return dictionary(tag);
}

ANSWER void enchant_broker_free_dict(void *broker, void *d) { (void)broker; (void)d; }

typedef void (*Describe)(const char *tag, const char *name, const char *description, const char *file, void *data);

ANSWER void enchant_broker_list_dicts(void *broker, Describe tell, void *data) { (void)broker; (void)tell; (void)data; }

ANSWER void enchant_dict_describe(void *d, Describe tell, void *data) { tell(((Dictionary *)d)->tag, "ichor", "Ichor", "", data); }

// 0 when the word is right.
ANSWER int enchant_dict_check(void *d, const char *word, ssize_t n) {
    g_autofree char *text = word_of(word, n), *plain = g_utf8_casefold(text, -1);
    if (g_hash_table_contains(my_words(), plain)) return 0;
    void *c = checker(d);
    return c && spell.check(c, (const uint8_t *)text, strlen(text)) == 0;
}

ANSWER char **enchant_dict_suggest(void *d, const char *word, ssize_t n, size_t *count) {
    // WebKit puts the answers of all languages in one list, and two kinds of English mostly say the same.
    static void *first;
    static GPtrArray *said;
    *count = 0;
    void *c = checker(d);
    if (!c) return NULL;
    char *text = word_of(word, n);
    if (!said) said = g_ptr_array_new_with_free_func(g_free);
    if (d == first || g_strcmp0(asked, text)) { first = d; g_ptr_array_set_size(said, 0); }
    g_free(asked);
    asked = text;
    char *all = spell.suggest(c, (const uint8_t *)text, strlen(text));
    g_auto(GStrv) list = g_strsplit(all, "\n", -1);
    spell.release(all);
    GStrvBuilder *fresh = g_strv_builder_new();
    for (char **w = list; *w && said->len < GUESSES; w++) {
        if (!**w || g_ptr_array_find_with_equal_func(said, *w, g_str_equal, NULL)) continue;
        g_ptr_array_add(said, g_strdup(*w));
        g_strv_builder_add(fresh, *w);
        (*count)++;
    }
    char **out = g_strv_builder_end(fresh);
    g_strv_builder_unref(fresh);
    return out;
}

ANSWER void enchant_dict_free_string_list(void *d, char **list) { (void)d; g_strfreev(list); }

// It would say these two when somebody chooses so in its menu, but on Linux it has lost the word by then. See mend_menu.
ANSWER void enchant_dict_add_to_session(void *d, const char *word, ssize_t n) {
    (void)d;
    g_autofree char *text = word_of(word, n);
    if (!*text) return;
    char *plain = g_utf8_casefold(text, -1);
    if (g_hash_table_contains(my_words(), plain)) g_free(plain);
    else g_hash_table_insert(own_words, plain, NULL);
}

ANSWER void enchant_dict_add(void *d, const char *word, ssize_t n) {
    (void)d;
    g_autofree char *text = word_of(word, n);
    char *plain = g_utf8_casefold(text, -1);
    if (!*text || g_hash_table_lookup(my_words(), plain) || strchr(text, '\n')) { g_free(plain); return; }
    g_hash_table_insert(own_words, plain, DATA(1));
    g_autofree char *path = own_words_file(), *line = g_strconcat(text, "\n", NULL);
    int fd = open(path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0 || write(fd, line, strlen(line)) != (ssize_t)strlen(line)) toast("Couldn’t keep that word");
    if (fd >= 0) close(fd);
}

// The line under a word stays until somebody writes there again, so the word takes its own place.
static const char write_again[] =
    "const s = getSelection(); if (!s.isCollapsed) return false;"
    " s.modify('move', 'forward', 'character'); s.modify('move', 'backward', 'word'); s.modify('extend', 'forward', 'word');"
    " return s.toString() === word;";

static void on_selected(GObject *o, GAsyncResult *r, gpointer word) {
    g_autofree char *text = word;
    g_autoptr(JSCValue) found = webkit_web_view_call_async_javascript_function_finish(WEBKIT_WEB_VIEW(o), r, NULL);
    if (found && jsc_value_to_boolean(found)) webkit_web_view_execute_editing_command_with_argument(WEBKIT_WEB_VIEW(o), "InsertText", text);
}

static void on_own_word(GSimpleAction *action, GVariant *word, gpointer view) {
    const char *text = g_variant_get_string(word, NULL);
    if (!strcmp(g_action_get_name(G_ACTION(action)), "ichor-learn")) enchant_dict_add(NULL, text, -1);
    else enchant_dict_add_to_session(NULL, text, -1);
    webkit_web_view_call_async_javascript_function(view, write_again, -1, g_variant_new_parsed("{'word': <%s>}", text), PAGE_WORLD,
                                                   NULL, NULL, on_selected, g_strdup(text));
}

// What a right click on a wrong word offers besides better ones.
static void mend_menu(WebKitWebView *v, WebKitContextMenu *menu) {
    for (guint at = 0; asked && at < webkit_context_menu_get_n_items(menu); at++) {
        WebKitContextMenuItem *item = webkit_context_menu_get_item_at_position(menu, (gint)at);
        WebKitContextMenuAction what = webkit_context_menu_item_get_stock_action(item);
        gboolean learn = what == WEBKIT_CONTEXT_MENU_ACTION_LEARN_SPELLING;
        if (!learn && what != WEBKIT_CONTEXT_MENU_ACTION_IGNORE_SPELLING) continue;
        g_autoptr(GSimpleAction) action = g_simple_action_new(learn ? "ichor-learn" : "ichor-ignore", G_VARIANT_TYPE_STRING);
        g_signal_connect_object(action, "activate", G_CALLBACK(on_own_word), v, 0);
        webkit_context_menu_remove(menu, item);
        webkit_context_menu_insert(menu, webkit_context_menu_item_new_from_gaction(G_ACTION(action), learn ? "Add to your words" : "Ignore for now", g_variant_new_string(asked)), (gint)at);
    }
}

// ---------------------------------------------------------------- languages

static void want_language(GPtrArray *tags, const char *tag) {
    if (dictionary(tag) && !g_ptr_array_find_with_equal_func(tags, tag, g_str_equal, NULL)) g_ptr_array_add(tags, g_strdup(tag));
}

// The languages of this computer that there is a dictionary for. English people outside America write both "colour" and, often
// enough, "color", so neither is wrong there. Who writes another language writes English words too, but without a dictionary
// for their own, every word of it would be underlined, so then nothing is.
static GPtrArray *languages_here(void) {
    GPtrArray *tags = g_ptr_array_new_with_free_func(g_free);
    for (const char *const *name = g_get_language_names_with_category("LC_MESSAGES"); *name; name++) {
        if (strpbrk(*name, ".@") || !strcmp(*name, "C") || !strcmp(*name, "POSIX")) continue;
        if (!strncmp(*name, "en", 2) && ((*name)[2] == '_' || !(*name)[2])) {
            if (strcmp(*name, "en_US")) want_language(tags, "en_GB");
            want_language(tags, "en_US");
            continue;
        }
        want_language(tags, *name);
        if (strchr(*name, '_')) continue;
        // Austria's German is in most dictionaries called Germany's.
        g_autofree char *upper = g_ascii_strup(*name, -1), *home = g_strdup_printf("%s_%s", *name, upper);
        want_language(tags, home);
    }
    // A computer that was never told a language.
    if (!strcmp(g_get_language_names_with_category("LC_MESSAGES")[0], "C")) want_language(tags, "en_US");
    if (tags->len) { want_language(tags, "en_GB"); want_language(tags, "en_US"); }
    g_ptr_array_add(tags, NULL);
    return tags;
}

static gboolean spelling_wanted, views_prepared;

static void check_spelling(void) {
    WebKitWebContext *context = pages();
    g_autoptr(GPtrArray) tags = spelling_wanted ? languages_here() : NULL;
    gboolean works = tags && tags->len > 1;
    if (works) webkit_web_context_set_spell_checking_languages(context, (const gchar *const *)tags->pdata);
    webkit_web_context_set_spell_checking_enabled(context, works);
}

// A window without a page needs no engine yet.
void ic_spelling(int32_t on) {
    spelling_wanted = on != 0;
    if (views_prepared) check_spelling();
}
