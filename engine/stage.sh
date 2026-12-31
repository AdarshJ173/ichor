#!/usr/bin/env bash
# Package the same launcher for tests and for the desktop entry.
set -euo pipefail
cd "$(dirname "$0")/.."
ready=build/engine/ready
dest=$2
if ! sha256sum --quiet --check "$ready/inputs" || ! engine/system.sh | cmp -s - "$ready/system"; then
    echo 'Run engine/build.sh against the installed WebKitGTK package first.' >&2
    exit 1
fi
mkdir -m 755 -p "$dest/engine"
install -m 755 "$1" "$dest/ichor.bin"
install -m 755 engine/launch.sh "$dest/ichor"
install -m 755 engine/system.sh "$dest/engine/"
install -m 644 "$ready"/{system,libwebkitgtk-6.0.so.4,libjavascriptcoregtk-6.0.so.1} "$dest/engine/"
