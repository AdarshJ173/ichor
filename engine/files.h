// Which files another program handed over, and which a page may have named itself.
#pragma once

#include <array>
#include <gdk/gdk.h>
#include <string.h>

namespace IchorFiles {

// Browsers mark what their pages put on the clipboard or in a drag. File managers send none of these.
inline bool writtenByPage(GdkContentFormats* formats)
{
    static constexpr std::array families { "chromium/", "text/x-moz-", "application/x-moz-", "org.webkitgtk.", "application/vnd.webkitgtk." };
    static constexpr std::array kinds { "text/html", "_NETSCAPE_URL" };
    for (auto* kind : kinds) {
        if (gdk_content_formats_contain_mime_type(formats, kind))
            return true;
    }
    gsize count = 0;
    auto* types = gdk_content_formats_get_mime_types(formats, &count);
    for (gsize i = 0; i < count; i++) {
        for (auto* family : families) {
            if (g_str_has_prefix(types[i], family))
                return true;
        }
    }
    return false;
}

}
