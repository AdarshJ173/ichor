// SPDX-License-Identifier: MIT
// Opening a primary DRM node can power the whole card back up. A sleeping
// card with no enabled outputs cannot be the source of this display's vblank.
#pragma once

#include <glib.h>
#include <string_view>

namespace IchorDisplay {

inline bool readsAs(const char* path, std::string_view expected)
{
    g_autofree char* value = nullptr;
    return g_file_get_contents(path, &value, nullptr, nullptr) && g_strchomp(value) == expected;
}

inline bool idle(const char* node, const char* root = "/sys/class/drm")
{
    // Preserve the original probe on non-Linux systems, in a restricted
    // filesystem, during hotplug, or if any of the answers are ambiguous.
    if (!node)
        return false;
    g_autofree char* card = g_path_get_basename(node);
    std::string_view base(card);
    if (!base.starts_with("card") || base.length() == 4 || base.find_first_not_of("0123456789", 4) != std::string_view::npos)
        return false;
    g_autofree char* power = g_build_filename(root, card, "device", "power", "runtime_status", nullptr);
    if (!readsAs(power, "suspended"))
        return false;
    g_autofree char* path = g_build_filename(root, card, nullptr);
    g_autoptr(GDir) directory = g_dir_open(path, 0, nullptr);
    if (!directory)
        return false;
    g_autofree char* prefix = g_strconcat(card, "-", nullptr);
    bool found = false;
    while (const char* name = g_dir_read_name(directory)) {
        if (!std::string_view(name).starts_with(prefix))
            continue;
        g_autofree char* enabled = g_build_filename(path, name, "enabled", nullptr);
        if (!readsAs(enabled, "disabled"))
            return false;
        found = true;
    }
    return found;
}

} // namespace IchorDisplay
