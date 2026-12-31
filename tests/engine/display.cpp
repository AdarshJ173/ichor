// Use a temporary directory, never real graphics devices or power controls.
#include "../../engine/display.h"
#include <cassert>
#include <filesystem>
#include <fstream>

int main()
{
    namespace fs = std::filesystem;
    g_autofree char* root = g_dir_make_tmp("ichor-display-XXXXXX", nullptr);
    assert(root);
    fs::path card = fs::path(root) / "card12";
    auto status = card / "device/power/runtime_status";
    auto first = card / "card12-HDMI-A-1/enabled";
    auto other = card / "card12-eDP-1/enabled";
    auto idle = [&] { return IchorDisplay::idle("/dev/dri/card12", root); };
    assert(!idle());
    fs::create_directories(status.parent_path());
    std::ofstream(status) << "suspended\n";
    assert(!idle());
    fs::create_directory(first.parent_path());
    assert(!idle());
    std::ofstream(first) << "disabled\n";
    assert(idle());
    fs::create_directory(other.parent_path());
    assert(!idle());
    std::ofstream(other) << "enabled\n";
    assert(!idle());
    std::ofstream(other) << "disabled\n";
    assert(idle());
    for (auto state : { "active", "resuming", "suspending", "unsupported", "" }) {
        std::ofstream(status) << state;
        assert(!idle());
    }
    fs::remove(status);
    assert(!idle());
    assert(!IchorDisplay::idle(nullptr, root));
    assert(!IchorDisplay::idle("/dev/dri/renderD128", root));
    fs::remove_all(root);
    g_print("Idle, multi-output, active, unknown and changing graphics devices checked\n");
}
