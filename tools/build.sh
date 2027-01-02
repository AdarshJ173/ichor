#!/usr/bin/env bash
# Like blood build, with this system's GTK and WebKit development files.
set -euo pipefail
cd "$(dirname "$0")/.."
deps=('gtk4 >= 4.22' 'libadwaita-1 >= 1.6' 'webkitgtk-6.0 >= 2.52'
      javascriptcoregtk-6.0 libsoup-3.0 gio-unix-2.0 libsecret-1 libcurl libcrypto
      sqlite3 libpulse-mainloop-glib flac wayland-client egl)
pkg=${PKG_CONFIG:-pkg-config}
cc=${BLOOD_CC:-clang}

# Let Clang read the quoted arguments, not a shell. Separate files per build so
# the driver and the browser can be built in parallel from a read-only checkout.
flags=$(mktemp -d)
trap 'rm -rf -- "$flags"' EXIT
"$pkg" --cflags "${deps[@]}" >"$flags/compile"
"$pkg" --libs-only-L "${deps[@]}" >"$flags/link"
if ! "$cc" -std=gnu23 -x c -fsyntax-only - <<'C'
unsigned char probe[] = {
#embed "workspace.blood" limit(1)
};
C
then
    echo 'Ichor needs Clang with C23 #embed support. Set BLOOD_CC to its path.' >&2
    exit 1
fi
ICHOR_CLANG="$cc" ICHOR_FLAGS="$flags" BLOOD_CC="$PWD/tools/ichor-clang" blood build "$@"
