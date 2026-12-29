#!/usr/bin/env bash
# Compile the original GTK port from PR 197 without changing the checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
out=$PWD/build/reference
mkdir -p "$out"
ref=8509d70f6e5644620ae351451580f11add092712
src=${1:-$out/Search}
if [[ ! -d $src ]]; then
    git clone --quiet --branch linux-port --depth 1 https://github.com/woelper/Search.git "$src"
fi
[[ $(git -C "$src" rev-parse HEAD) == "$ref" ]] && git -C "$src" diff --quiet HEAD || {
    echo "Provide a clean woelper/Search checkout at $ref" >&2
    exit 1
}
# New GLib headers omit this spelling from the Swift importer. The default is zero.
printf '%s\n' 'import CWebKitGTK' 'let G_APPLICATION_DEFAULT_FLAGS = GApplicationFlags(rawValue: 0)' > "$out/GLib.swift"
read -ra includes <<< "$(pkg-config --cflags-only-I webkitgtk-6.0)"
read -ra libs <<< "$(pkg-config --libs-only-l webkitgtk-6.0)"
cd "$src"
swiftc -swift-version 5 -O -j 4 -I Sources/CWebKitGTK "${includes[@]}" \
    Sources/SearchLinux/*.swift Sources/SearchLinux/Shared/*.swift "$out/GLib.swift" \
    -o "$out/SearchLinux" "${libs[@]}"
