#!/usr/bin/env bash
# Smoke-test the actual desktop entry in disposable homes, not a developer
# binary. Every display is private, including the X server and its authority.
set -euo pipefail
cd "$(dirname "$0")/.."
unset ICHOR_HOME ICHOR_TEST_BINARY

# What the menu starts: rendered, ads blocked, clicked, zoomed, saved and quit.
installed() {
    local backend=$1 xwayland=0
    shift
    if [[ $backend == x11 ]]; then xwayland=1; fi
    ICHOR_XWAYLAND=$xwayland timeout 60 tools/headless.sh 1280x900 env GDK_BACKEND="$backend" bash -euc '
        [[ -n "$ICHOR_ROOT" && $HOME == "$ICHOR_ROOT/home" && $XDG_CONFIG_HOME == "$HOME/.config" ]]
        if [[ $GDK_BACKEND == x11 ]]; then
            [[ -n $DISPLAY && $XAUTHORITY == "$ICHOR_ROOT/run/"* ]]
            gdbus wait --session --timeout=10 org.gnome.Mutter.RemoteDesktop
        fi
        tools/install.sh "$@"
        python3 tests/ui/installed.py "$XDG_DATA_HOME/applications/io.github.AdarshJ173.Ichor.desktop"
    ' bash "$@"
}

# Somebody who picks the Mesa driver by hand on X11 is not on Wayland because of it. Any warning from GTK ends this one.
# It needs a home of its own: in the one above Ichor would bring back the tab from before.
chosen_driver() {
    local mesa=/usr/share/glvnd/egl_vendor.d/50_mesa.json
    if [[ -f $mesa ]]; then export __EGL_VENDOR_LIBRARY_FILENAMES=$mesa; fi
    G_DEBUG=fatal-criticals ICHOR_XWAYLAND=1 timeout 60 tools/headless.sh 1280x900 env GDK_BACKEND=x11 bash -euc '
        gdbus wait --session --timeout=10 org.gnome.Mutter.RemoteDesktop
        python3 tests/ui/page.py'
}

logs=$(mktemp -d)
trap 'rm -rf -- "$logs"' EXIT
installed wayland "$@" >"$logs/wayland" 2>&1 & jobs=("$! wayland")
installed x11 "$@" >"$logs/x11" 2>&1 & jobs+=("$! x11")
chosen_driver >"$logs/driver" 2>&1 & jobs+=("$! driver")
bad=0
for job in "${jobs[@]}"; do
    if wait "${job% *}"; then
        grep -E '^(wayland|x11) installed|^Real page zoom' "$logs/${job#* }" | cut -c1-120
    else
        bad=1
        echo "error: install check '${job#* }' failed"
        grep -vE 'xkbcomp|^> |libmutter-Message|^$' "$logs/${job#* }" | tail -25
    fi
done
exit "$bad"
