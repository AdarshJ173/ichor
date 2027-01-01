// Which sites were connected to a moment ago. One early connection is enough for the page that comes next, and libsoup hands
// it over even before it is ready.
#pragma once

#include <WebCore/ResourceRequest.h>
#include <pal/SessionID.h>
#include <wtf/HashMap.h>
#include <wtf/MonotonicTime.h>
#include <wtf/NeverDestroyed.h>
#include <wtf/text/MakeString.h>
#include <wtf/text/StringHash.h>

namespace IchorPreconnect {

// From the press to the click, and on to the new tab. A server that hasn't answered by then gets its second chance.
inline constexpr Seconds lasts = 2_s;

// Whether there is one already. If not, the caller is about to make it. What a page asks for its own files is only noted.
inline bool underWay(PAL::SessionID session, const WebCore::ResourceRequest& request)
{
    static NeverDestroyed<HashMap<String, MonotonicTime>> recent;
    auto now = MonotonicTime::now();
    recent->removeIf([now](auto& site) { return now - site.value > lasts; });
    // Private tabs and ordinary ones never share a connection.
    auto site = request.url().protocolHostAndPort();
    bool first = recent->add(makeString(session.toUInt64(), ' ', site), now).isNewEntry;
    return !first && request.firstPartyForCookies().protocolHostAndPort() == site;
}

}
