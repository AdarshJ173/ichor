#!/usr/bin/env bash
# No browser engine in either binary. Only the visible alert needs GTK.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build
flags=(-std=gnu17 -O2 -Wall -Wextra -Werror -D_FORTIFY_SOURCE=3 -fstack-protector-strong -Wl,-z,relro,-z,now)
cc=${CC:-${BLOOD_CC:-clang}}
# Finished files only, put in place at once: an install test beside this one may be copying them.
new=$(mktemp -d build/.reminders.XXXXXXXX)
trap 'rm -rf -- "$new"' EXIT
"$cc" "${flags[@]}" reminders/clock.c $(pkg-config --cflags --libs gio-unix-2.0 json-glib-1.0) -o "$new/ichor-reminders"
"$cc" "${flags[@]}" reminders/island.c $(pkg-config --cflags --libs gtk+-3.0) -o "$new/ichor-island"
mv -f "$new/ichor-reminders" "$new/ichor-island" build/
