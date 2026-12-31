// The rules of the partitioned cookies by themselves, without an engine around them. Runs in a blink:
// c++ -std=c++20 tests/engine/jars.cpp $(pkg-config --cflags --libs libsoup-3.0) -o build/jars && build/jars
#include "../../engine/partitions.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <string>

static int checks;

#define CHECK(what) (++checks, (what) ? void() : (std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #what), std::exit(1)))

static GUri* at(const std::string& address)
{
    return g_uri_parse(address.c_str(), static_cast<GUriFlags>(SOUP_HTTP_URI_FLAGS), nullptr);
}

// What a request from `top` to `target` would carry.
static std::string sent(SoupCookieJar* owner, GUri* top, GUri* target)
{
    auto* jar = IchorCookies::partition(owner, top, target, false);
    g_autofree char* line = jar ? soup_cookie_jar_get_cookies(jar, target, true) : nullptr;
    return line ? line : "";
}

static const char* const opted = "; Secure; SameSite=None; Partitioned; Path=/";

int main()
{
    auto* claude = at("https://claude.example/chat");
    auto* news = at("https://news.example/");
    auto* frame = at("https://one.viewer.example/deep/page");

    for (bool script : { false, true }) {
        auto* owner = soup_cookie_jar_new();
        auto keep = [&](const char* line) { IchorCookies::store(owner, claude, frame, line, script); };
        // Only a complete opt-in counts, and only for the site that asks.
        for (auto* line : { "__Host-no=bad; Secure; SameSite=None; Partitioned",
                 "__host-wrong=bad; Secure; SameSite=None; Partitioned; Path=/; Domain=viewer.example",
                 "__Host-other=bad; Secure; SameSite=None; Partitioned; Path=/deep",
                 "bad name=no; Secure; SameSite=None; Partitioned", "=bad; Secure; SameSite=None; Partitioned; Path=/",
                 "g=oops; Secure; SameSite=None; Partitioned; Domain=claude.example",
                 "u=oops; Secure; SameSite=None; Partitioned; Domain=example",
                 "d=bad; Secure; SameSite=None; Partitioned; SameSite=broken", "plain=bad; Path=/",
                 "third=bad; Secure; SameSite=None; Path=/", "a2=bad; Secure=x; SameSite=None; Partitioned; Path=/",
                 "a3=bad; Secure; SameSite=None; Partitioned=oops; Path=/", "a5=bad; SameSite=None; Partitioned; Path=/",
                 "a6=Partitioned; Secure; SameSite=None; Path=/", "a7=x\r\nSet-Cookie: b=c; Secure; SameSite=None; Partitioned" })
            keep(line);
        CHECK(sent(owner, claude, frame).empty());
        keep("__Host-good=yes; Secure; SameSite=None; Partitioned; Path=/");
        keep("wide=ok; Secure; SameSite = none; Partitioned; Path=/; Domain=viewer.example");
        CHECK(sent(owner, claude, frame) == "__Host-good=yes; wide=ok" || sent(owner, claude, frame) == "wide=ok; __Host-good=yes");
        // Another site that shows the same frame knows nothing of it, nor does the site by itself or without TLS.
        CHECK(sent(owner, news, frame).empty());
        CHECK(sent(owner, at("https://viewer.example/"), frame).empty());
        CHECK(sent(owner, at("http://claude.example/"), frame).empty());
        CHECK(sent(owner, claude, at("http://one.viewer.example/")).empty());
        CHECK(sent(owner, claude, at("https://two.viewer.example/")) == "wide=ok");
        // The ordinary jar never sees one.
        CHECK(!soup_cookie_jar_all_cookies(owner));
        g_object_unref(owner);
    }

    // A script can't read, replace or end what only the network may touch.
    auto* owner = soup_cookie_jar_new();
    IchorCookies::store(owner, claude, frame, "ticket=real; HttpOnly; Secure; SameSite=None; Partitioned; Path=/", false);
    for (auto* line : { "ticket=forged; Secure; SameSite=None; Partitioned; Path=/", "ticket=; Max-Age=0; Secure; SameSite=None; Partitioned; Path=/",
             "mine=x; HttpOnly; Secure; SameSite=None; Partitioned; Path=/", "__Http-x=1; Secure; SameSite=None; Partitioned; Path=/" })
        IchorCookies::store(owner, claude, frame, line, true);
    CHECK(sent(owner, claude, frame) == "ticket=real");

    // Artifact after artifact, each on an address of its own: the one in use and the newest always keep their ticket.
    std::string wide = std::string("=1; HttpOnly") + opted;
    for (int i = 0; i < 900; i++) {
        auto* next = at("https://a" + std::to_string(i) + ".viewer.example/");
        for (auto* name : { "__Host-ticket", "seen" })
            IchorCookies::store(owner, claude, next, (name + wide).c_str(), false);
        IchorCookies::touch(IchorCookies::partition(owner, claude, frame, false), "one.viewer.example");
        CHECK(sent(owner, claude, next).find("__Host-ticket=1") != std::string::npos);
        g_uri_unref(next);
    }
    CHECK(sent(owner, claude, frame) == "ticket=real");
    auto* all = soup_cookie_jar_all_cookies(IchorCookies::partition(owner, claude, frame, false));
    CHECK(g_slist_length(all) <= IchorCookies::mostCookies + 2 && g_slist_length(all) > IchorCookies::mostCookies / 2);
    soup_cookies_free(all);

    // One embedded site can't push out the others by itself.
    auto* greedy = at("https://greedy.example/");
    for (int i = 0; i < 400; i++)
        IchorCookies::store(owner, claude, greedy, ("c" + std::to_string(i) + "=1" + opted).c_str(), false);
    CHECK(sent(owner, claude, frame) == "ticket=real");
    std::string many = sent(owner, claude, greedy);
    CHECK(std::count(many.begin(), many.end(), '=') == IchorCookies::mostPerHost);

    // Weeks of browsing: hundreds of sites with an embedded cookie. The one still in use stays signed in.
    for (int i = 0; i < 400; i++) {
        auto* top = at("https://site" + std::to_string(i) + ".test/");
        IchorCookies::store(owner, top, frame, (std::string("s=1") + opted).c_str(), false);
        CHECK(sent(owner, top, frame) == "s=1");
        CHECK(sent(owner, claude, frame) == "ticket=real");
        g_uri_unref(top);
    }
    auto* jars = static_cast<GHashTable*>(g_object_get_data(G_OBJECT(owner), IchorCookies::partitionsKey));
    CHECK(g_hash_table_size(jars) == IchorCookies::mostPartitions);
    CHECK(sent(owner, at("https://site0.test/"), frame).empty());

    // Clearing a site clears it as the embedded one, and all it embeds.
    IchorCookies::clearHost(owner, "one.viewer.example", true);
    CHECK(sent(owner, claude, frame).empty() && !sent(owner, claude, greedy).empty());
    IchorCookies::clearHost(owner, "claude.example", true);
    CHECK(sent(owner, claude, greedy).empty());
    IchorCookies::clear(owner);
    CHECK(!g_object_get_data(G_OBJECT(owner), IchorCookies::partitionsKey));

    // "Never" means never.
    soup_cookie_jar_set_accept_policy(owner, SOUP_COOKIE_JAR_ACCEPT_NEVER);
    IchorCookies::store(owner, claude, frame, (std::string("no=1") + opted).c_str(), false);
    CHECK(sent(owner, claude, frame).empty());
    g_object_unref(owner);
    std::printf("%d checks of the partitioned cookies passed\n", checks);
}
