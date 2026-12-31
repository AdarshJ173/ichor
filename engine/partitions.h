// Session-only partitioned cookies for WebKitGTK's Soup network process.
// The normal jar stays disabled for blocked requests. Nothing from it is
// read here, and the partitions die with the session, including private ones.
#pragma once
#include <libsoup/soup.h>
#include <string_view>

namespace IchorCookies {

constexpr auto partitionsKey = "ichor-top-site-jars";
constexpr auto usedKey = "ichor-used";
constexpr auto hostsKey = "ichor-hosts";

// Limits on what sites can pile up in one run of the browser. Whoever was away the longest makes room for the next,
// so nothing stops working in a browser that stays open for weeks.
constexpr unsigned mostPartitions = 256, mostCookies = 1024, mostPerHost = 180;

inline gpointer tick()
{
    static size_t now;
    return GSIZE_TO_POINTER(++now);
}

// The key with the smallest number. `spare` is never it.
template<typename Number> inline char* oldest(GHashTable* all, const char* spare, Number number)
{
    GHashTableIter it;
    gpointer key, value;
    const char* found = nullptr;
    size_t least = 0;
    g_hash_table_iter_init(&it, all);
    while (g_hash_table_iter_next(&it, &key, &value)) {
        size_t used = GPOINTER_TO_SIZE(number(value));
        if ((!found || used < least) && g_strcmp0(static_cast<const char*>(key), spare)) {
            found = static_cast<const char*>(key);
            least = used;
        }
    }
    return g_strdup(found);
}

inline void clear(SoupCookieJar* owner)
{
    g_object_set_data(G_OBJECT(owner), partitionsKey, nullptr);
}

inline bool secure(GUri* uri)
{
    return uri && !g_strcmp0(g_uri_get_scheme(uri), "https") && g_uri_get_host(uri) && *g_uri_get_host(uri);
}

// Keep the schemeful site boundary. Both ends have to be HTTPS. An IP
// address, a public suffix, or a single-label name is its own site.
inline const char* site(GUri* uri)
{
    const char* host = g_uri_get_host(uri);
    const char* base = soup_tld_get_base_domain(host, nullptr);
    return base ? base : host;
}

inline void clearHost(SoupCookieJar* owner, const char* host, bool includeHttpOnly)
{
    auto* jars = static_cast<GHashTable*>(g_object_get_data(G_OBJECT(owner), partitionsKey));
    if (!jars || !host || !*host)
        return;
    if (*host == '.')
        ++host;
    const char* base = soup_tld_get_base_domain(host, nullptr);
    GHashTableIter it;
    gpointer key, value;
    g_hash_table_iter_init(&it, jars);
    while (g_hash_table_iter_next(&it, &key, &value)) {
        bool top = !g_ascii_strcasecmp(static_cast<const char*>(key), base ? base : host);
        auto* jar = static_cast<SoupCookieJar*>(value);
        auto* all = soup_cookie_jar_all_cookies(jar);
        bool empty = true;
        for (auto* entry = all; entry; entry = entry->next) {
            auto* cookie = static_cast<SoupCookie*>(entry->data);
            if ((top || soup_cookie_domain_matches(cookie, host)) && (includeHttpOnly || !soup_cookie_get_http_only(cookie)))
                soup_cookie_jar_delete_cookie(jar, cookie);
            else
                empty = false;
        }
        soup_cookies_free(all);
        if (empty)
            g_hash_table_iter_remove(&it);
    }
}

inline SoupCookieJar* partition(SoupCookieJar* owner, GUri* top, GUri* target, bool create)
{
    if (!owner || soup_cookie_jar_get_accept_policy(owner) == SOUP_COOKIE_JAR_ACCEPT_NEVER
        || !secure(top) || !secure(target))
        return nullptr;

    const char* key = site(top);
    if (!g_ascii_strcasecmp(key, site(target)))
        return nullptr;
    auto* jars = static_cast<GHashTable*>(g_object_get_data(G_OBJECT(owner), partitionsKey));
    if (!jars) {
        if (!create)
            return nullptr;
        jars = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_object_unref);
        g_object_set_data_full(G_OBJECT(owner), partitionsKey, jars,
            [](gpointer p) { g_hash_table_unref(static_cast<GHashTable*>(p)); });
    }
    auto* jar = static_cast<SoupCookieJar*>(g_hash_table_lookup(jars, key));
    if (!jar && create) {
        if (g_hash_table_size(jars) >= mostPartitions) {
            g_autofree char* gone = oldest(jars, nullptr, [](gpointer one) { return g_object_get_data(G_OBJECT(one), usedKey); });
            g_hash_table_remove(jars, gone);
        }
        jar = soup_cookie_jar_new();
        g_hash_table_insert(jars, g_strdup(key), jar);
    }
    if (jar)
        g_object_set_data(G_OBJECT(jar), usedKey, tick());
    return jar;
}

// Before a cookie comes in: frees a full partition of the embedded site that was away the longest.
inline void makeRoom(SoupCookieJar* jar, const char* host, unsigned count)
{
    auto* hosts = static_cast<GHashTable*>(g_object_get_data(G_OBJECT(jar), hostsKey));
    if (!hosts) {
        hosts = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, nullptr);
        g_object_set_data_full(G_OBJECT(jar), hostsKey, hosts,
            [](gpointer p) { g_hash_table_unref(static_cast<GHashTable*>(p)); });
    }
    g_hash_table_insert(hosts, g_strdup(host), tick());
    if (count < mostCookies)
        return;
    g_autofree char* gone = oldest(hosts, host, [](gpointer used) { return used; });
    if (!gone)
        return;
    auto* all = soup_cookie_jar_all_cookies(jar);
    for (auto* entry = all; entry; entry = entry->next) {
        auto* cookie = static_cast<SoupCookie*>(entry->data);
        if (!g_strcmp0(soup_cookie_get_domain(cookie), gone))
            soup_cookie_jar_delete_cookie(jar, cookie);
    }
    soup_cookies_free(all);
    g_hash_table_remove(hosts, gone);
}

// An embedded site that is in use was not away.
inline void touch(SoupCookieJar* jar, const char* host)
{
    auto* hosts = static_cast<GHashTable*>(g_object_get_data(G_OBJECT(jar), hostsKey));
    if (hosts && g_hash_table_contains(hosts, host))
        g_hash_table_insert(hosts, g_strdup(host), tick());
}

inline std::string_view trim(std::string_view s)
{
    auto first = s.find_first_not_of(" \t");
    if (first == s.npos)
        return { };
    return s.substr(first, s.find_last_not_of(" \t") + 1 - first);
}

inline bool equal(std::string_view a, std::string_view b)
{
    return a.size() == b.size() && !g_ascii_strncasecmp(a.data(), b.data(), b.size());
}

// Check the raw attributes before Soup discards unknown ones. A cookie
// name, value or arbitrary extension containing "Partitioned" is not an
// opt-in. Delegate domain, expiry and path matching to the regular parser.
inline bool optedIn(std::string_view line)
{
    if (line.size() > 4096 || line.find_first_of("\r\n") != line.npos || line.find('=') >= line.find(';'))
        return false;
    auto name = trim(line.substr(0, line.find('=')));
    if (name.empty())
        return false;
    for (unsigned char c : name) {
        if (c < 33 || c > 126 || std::string_view("()<>@,;:\\\"/[]?={}").find(c) != name.npos)
            return false;
    }
    bool partitioned = false, none = false, secureFlag = false, domain = false, rootPath = false;
    for (auto pos = line.find(';'); pos != line.npos; pos = line.find(';')) {
        line.remove_prefix(pos + 1);
        auto item = trim(line.substr(0, line.find(';')));
        auto separator = item.find('=');
        auto attr = trim(item.substr(0, separator));
        auto value = separator == item.npos ? std::string_view() : trim(item.substr(separator + 1));
        if (equal(attr, "SameSite")) {
            if (!equal(value, "None"))
                return false;
            none = true;
        } else if (equal(attr, "Path"))
            rootPath = value == "/";
        else if (equal(attr, "Domain"))
            domain = true;
        else if (equal(item, "Partitioned"))
            partitioned = true;
        else if (equal(item, "Secure"))
            secureFlag = true;
    }
    return partitioned && none && secureFlag && (!equal(name.substr(0, 7), "__Host-") || (!domain && rootPath));
}

inline void store(SoupCookieJar* owner, GUri* top, GUri* uri, const char* line, bool fromScript)
{
    if (!line || !optedIn(line) || !secure(uri))
        return;
    g_autoptr(SoupCookie) cookie = soup_cookie_parse(line, uri);
    if (!cookie || !soup_cookie_get_secure(cookie) || soup_cookie_get_same_site_policy(cookie) != SOUP_SAME_SITE_POLICY_NONE
        || (fromScript && soup_cookie_get_http_only(cookie)))
        return;
    std::string_view name(soup_cookie_get_name(cookie));
    if (!soup_cookie_get_http_only(cookie) && (equal(name.substr(0, 7), "__Http-") || equal(name.substr(0, 12), "__Host-Http-")))
        return;
    auto* jar = partition(owner, top, uri, true);
    if (!jar)
        return;
    // Count all paths, including ones not visible from the current URL.
    // A script cannot replace or expire an HttpOnly cookie on another path.
    auto* all = soup_cookie_jar_all_cookies(jar);
    bool replaces = false, blocked = false;
    unsigned count = 0, same = 0;
    for (auto* entry = all; entry; entry = entry->next) {
        auto* old = static_cast<SoupCookie*>(entry->data);
        ++count;
        bool here = !g_strcmp0(soup_cookie_get_domain(old), soup_cookie_get_domain(cookie));
        same += here;
        if (g_strcmp0(soup_cookie_get_name(old), soup_cookie_get_name(cookie))
            || g_strcmp0(soup_cookie_get_path(old), soup_cookie_get_path(cookie)))
            continue;
        replaces |= here;
        if (fromScript && soup_cookie_get_http_only(old) && soup_cookie_domain_matches(old, g_uri_get_host(uri)))
            blocked = true;
    }
    soup_cookies_free(all);
    if (blocked || (!replaces && same >= mostPerHost))
        return;
    makeRoom(jar, soup_cookie_get_domain(cookie), replaces ? 0 : count);
    soup_cookie_jar_add_cookie_full(jar, static_cast<SoupCookie*>(g_steal_pointer(&cookie)), uri, top);
}

inline void received(SoupMessage* message, SoupCookieJar* owner)
{
    SoupMessageHeadersIter it;
    const char* name;
    const char* value;
    soup_message_headers_iter_init(&it, soup_message_get_response_headers(message));
    while (soup_message_headers_iter_next(&it, &name, &value)) {
        if (!g_ascii_strcasecmp(name, "Set-Cookie"))
            store(owner, soup_message_get_first_party(message), soup_message_get_uri(message), value, false);
    }
}

inline void prepare(SoupMessage* message, SoupCookieJar* owner)
{
    auto* top = soup_message_get_first_party(message);
    auto* uri = soup_message_get_uri(message);
    if (!secure(top) || !secure(uri) || soup_message_get_is_top_level_navigation(message))
        return;
    g_signal_connect_object(message, "got-headers", G_CALLBACK(received), owner, G_CONNECT_DEFAULT);
    if (auto* jar = partition(owner, top, uri, false)) {
        touch(jar, g_uri_get_host(uri));
        g_autofree char* value = soup_cookie_jar_get_cookies(jar, uri, true);
        if (value && *value)
            soup_message_headers_replace(soup_message_get_request_headers(message), "Cookie", value);
    }
}

} // namespace IchorCookies
