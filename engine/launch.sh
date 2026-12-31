#!/bin/sh
# Use the distribution's engine if its package changed or a library
# path is already in use. The launcher is reached through two symlinks.
set -eu
self=$(readlink -f -- "$0")
base=${self%/*}
runtime="$base/engine"
case "$runtime" in
    *:*|*';'*) exec "$base/ichor.bin" "$@" ;;
esac
if [ -z "${LD_LIBRARY_PATH-}" ] && [ -s "$runtime/libwebkitgtk-6.0.so.4" ] &&
    [ -s "$runtime/libjavascriptcoregtk-6.0.so.1" ] &&
    "$runtime/system.sh" 2>/dev/null | cmp -s - "$runtime/system"; then
    export LD_LIBRARY_PATH="$runtime" ICHOR_ENGINE_DIR="$runtime"
fi
exec "$base/ichor.bin" "$@"
