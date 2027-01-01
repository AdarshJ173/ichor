// A laptop often has two graphics cards, and the small one draws the screen. Every process of a browser would still
// load the big one's driver as well: 60 ms at the start, 5 MB each, and a card that wakes up and drinks the battery.
// The compositor says which card it draws with, so the other one's driver can stay out.
#include <sys/prctl.h>

// Only undo choices made here. An explicit driver override belongs to the
// user even if it happens to have the same value as one of our defaults.
static const char *const card_words[] = { "__EGL_VENDOR_LIBRARY_FILENAMES", "VK_LOADER_DRIVERS_DISABLE", "DRIRC_CONFIGDIR" };
static guint card_choices;

#ifdef GDK_WINDOWING_WAYLAND
#include <dlfcn.h>
#define EGL_NO_X11
#include <EGL/egl.h>
#include <EGL/eglext.h>
#define G_SETTINGS_ENABLE_BACKEND
#include <gio/gsettingsbackend.h>
#include <gdk/wayland/gdkwayland.h>
#include <sys/sysmacros.h>
#include <wayland-client.h>

// The three messages of linux-dmabuf we need, and the shape of those that come along. Version 4 names the card.
static const struct wl_interface *plain[3];
static const struct wl_interface card_news = { "zwp_linux_dmabuf_feedback_v1", 4,
    1, (const struct wl_message[]){ { "destroy", "", plain } },
    7, (const struct wl_message[]){ { "done", "", plain }, { "format_table", "hu", plain }, { "main_device", "a", plain },
        { "tranche_done", "", plain }, { "tranche_target_device", "a", plain }, { "tranche_formats", "a", plain }, { "tranche_flags", "u", plain } } };
static const struct wl_interface *news[] = { &card_news };
static const struct wl_interface card_desk = { "zwp_linux_dmabuf_v1", 4,
    3, (const struct wl_message[]){ { "destroy", "", plain }, { "create_params", "n", plain }, { "get_default_feedback", "4n", news } },
    2, (const struct wl_message[]){ { "format", "u", plain }, { "modifier", "3uuu", plain } } };

typedef struct { struct wl_proxy *desk; dev_t card; } Card;

static void on_global(void *card, struct wl_registry *registry, uint32_t name, const char *what, uint32_t version) {
    if (version >= 4 && !strcmp(what, card_desk.name)) ((Card *)card)->desk = wl_registry_bind(registry, name, &card_desk, 4);
}
static void on_global_gone(void *card, struct wl_registry *registry, uint32_t name) { (void)card; (void)registry; (void)name; }
static void on_news(void *card, struct wl_proxy *p) { (void)card; (void)p; }
static void on_table(void *card, struct wl_proxy *p, int fd, uint32_t size) { (void)card; (void)p; (void)size; close(fd); }
static void on_array(void *card, struct wl_proxy *p, struct wl_array *a) { (void)card; (void)p; (void)a; }
static void on_flags(void *card, struct wl_proxy *p, uint32_t flags) { (void)card; (void)p; (void)flags; }
static void on_card(void *card, struct wl_proxy *p, struct wl_array *device) {
    (void)p;
    if (device->size == sizeof(dev_t)) memcpy(&((Card *)card)->card, device->data, sizeof(dev_t));
}

static const char mesa[] = "/usr/share/glvnd/egl_vendor.d/50_mesa.json";

static void leave_other_card_asleep(void) {
    // Whoever picked a card by hand keeps it.
    static const char *const picked[] = { "__EGL_VENDOR_LIBRARY_FILENAMES", "__EGL_VENDOR_LIBRARY_DIRS", "__NV_PRIME_RENDER_OFFLOAD",
                                          "DRI_PRIME", "VK_DRIVER_FILES", "VK_ICD_FILENAMES", "VK_LOADER_DRIVERS_DISABLE" };
    for (guint i = 0; i < G_N_ELEMENTS(picked); i++) if (g_getenv(picked[i])) return;
    GdkDisplay *display = gdk_display_get_default();
    if (!GDK_IS_WAYLAND_DISPLAY(display) || !g_file_test(mesa, G_FILE_TEST_EXISTS)) return;
    struct wl_display *screen = gdk_wayland_display_get_wl_display(display);
    struct wl_event_queue *queue = wl_display_create_queue(screen);
    struct wl_display *ours = wl_proxy_create_wrapper(screen);
    wl_proxy_set_queue((struct wl_proxy *)ours, queue);
    struct wl_registry *registry = wl_display_get_registry(ours);
    static const struct wl_registry_listener hear = { on_global, on_global_gone };
    static void (*const say[])(void) = { (void (*)(void))on_news, (void (*)(void))on_table, (void (*)(void))on_card, (void (*)(void))on_news,
                                         (void (*)(void))on_array, (void (*)(void))on_array, (void (*)(void))on_flags };
    Card card = { 0 };
    wl_registry_add_listener(registry, &hear, &card);
    wl_display_roundtrip_queue(screen, queue);
    if (card.desk) {
        struct wl_proxy *asked = wl_proxy_marshal_flags(card.desk, 2, &card_news, 4, 0, NULL);
        wl_proxy_add_listener(asked, (void (**)(void))say, &card);
        wl_display_roundtrip_queue(screen, queue);
        wl_proxy_marshal_flags(asked, 0, NULL, 4, WL_MARSHAL_FLAG_DESTROY);
        wl_proxy_marshal_flags(card.desk, 0, NULL, 4, WL_MARSHAL_FLAG_DESTROY);
    }
    wl_registry_destroy(registry);
    wl_proxy_wrapper_destroy(ours);
    wl_event_queue_destroy(queue);
    g_autofree char *path = g_strdup_printf("/sys/dev/char/%u:%u/device/driver", major(card.card), minor(card.card));
    g_autofree char *link = card.card ? g_file_read_link(path, NULL) : NULL;
    g_autofree char *driver = link ? g_path_get_basename(link) : NULL;
    if (!driver || !strcmp(driver, "nvidia")) return;
    g_setenv(card_words[0], mesa, TRUE);
    g_setenv(card_words[1], "*nvidia*", TRUE);
    card_choices = 2;
    // Every process would also read some 30 files with workarounds for games, twice: 5 ms. They go by the name of the
    // program and none names a browser's processes. Only panfrost has a line for everyone.
    if (!g_getenv(card_words[2]) && strcmp(driver, "panfrost") && !g_file_test("/etc/drirc", G_FILE_TEST_EXISTS)
        && g_setenv(card_words[2], "/none", FALSE)) card_choices++;
}

static gpointer start_driver(gpointer screen) {
    void *egl = dlopen("libEGL.so.1", RTLD_LAZY | RTLD_LOCAL);
    PFNEGLGETPLATFORMDISPLAYPROC find = egl ? (PFNEGLGETPLATFORMDISPLAYPROC)dlsym(egl, "eglGetPlatformDisplay") : NULL;
    PFNEGLINITIALIZEPROC start = egl ? (PFNEGLINITIALIZEPROC)dlsym(egl, "eglInitialize") : NULL;
    if (find && start) start(find(EGL_PLATFORM_WAYLAND_KHR, screen, NULL), NULL, NULL);
    return NULL;
}

// Loading and starting the driver takes 30 ms, and another core can do that while this one builds the window. While it
// loads nobody else can open a library or look up a symbol in one, so the two things the window needs of that kind come
// first. The window then finds the same screen started already.
static void start_driver_meanwhile(void) {
    if (!card_choices || !GDK_IS_WAYLAND_DISPLAY(gdk_display_get_default())) return;
    g_object_unref(g_settings_backend_get_default());
    gtk_test_register_all_types();
    g_thread_unref(g_thread_new("driver", start_driver, gdk_wayland_display_get_wl_display(gdk_display_get_default())));
}
#else
static void leave_other_card_asleep(void) { }
static void start_driver_meanwhile(void) { }
#endif

// With big memory pages on for everything, the kernel hands out 2 MB at a first touch, and the engine's many small heaps
// leave most of that empty: 42 MB with one tab. Whoever asks for a big page still gets it. Children inherit this.
static void small_pages(gboolean on) {
#ifdef PR_THP_DISABLE_EXCEPT_ADVISED
    prctl(PR_SET_THP_DISABLE, on, on ? PR_THP_DISABLE_EXCEPT_ADVISED : 0, 0, 0);
#else
    (void)on;  // Older kernel headers: leave the system's page policy intact.
#endif
}

// Another app starts as if Ichor had never said anything about cards and memory: a game may want the big one of both.
// Whoever launches it calls small_pages(TRUE) once it runs.
static GAppLaunchContext *other_app(void) {
    small_pages(FALSE);
    GAppLaunchContext *app = G_APP_LAUNCH_CONTEXT(gdk_display_get_app_launch_context(gdk_display_get_default()));
    for (guint i = 0; i < card_choices; i++) g_app_launch_context_unsetenv(app, card_words[i]);
    g_app_launch_context_unsetenv(app, "WEBKIT_GST_ENABLE_HLS_SUPPORT");
    const char *local = g_getenv("ICHOR_ENGINE_DIR");
    if (local && !g_strcmp0(local, g_getenv("LD_LIBRARY_PATH"))) {
        g_app_launch_context_unsetenv(app, "LD_LIBRARY_PATH");
        g_app_launch_context_unsetenv(app, "ICHOR_ENGINE_DIR");
    }
    return app;
}
