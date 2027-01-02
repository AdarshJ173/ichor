#!/usr/bin/env bash
# Build the two GTK libraries in isolation. Never install anything in /usr.
# Optional arguments prefix the build commands, for example a toolchain wrapper.
set -euo pipefail
cd "$(dirname "$0")/.."
version=2.54.6
sha=805aa90870a94c22832cf2630acb92af3e9ef7fc8992bc70134c443483d1ca1b
work=$PWD/build/engine
release=webkitgtk-$version
archive=$work/dl/$release.tar.xz
tree=$work/src/$release
mkdir -p "$work"/{src,dl,out}
stage=$(mktemp -d "$work/.bundle.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
if ! pkg-config --exact-version="$version" webkitgtk-6.0 ||
   ! pkg-config --exact-version="$version" javascriptcoregtk-6.0; then
    echo "These changes require the matching WebKitGTK $version package." >&2
    exit 1
fi
engine/system.sh >"$stage/system"
if [[ ! -s $archive ]]; then
    curl --proto '=https' -fLsS "https://webkitgtk.org/releases/$release.tar.xz" -o "$stage/source"
    echo "$sha  $stage/source" | sha256sum --check
    mv "$stage/source" "$archive"
fi
echo "$sha  $archive" | sha256sum --check
if [[ ! -d $tree ]]; then
    tar -xJf "$archive" -C "$work/src"
fi
python3 engine/prepare.py "$tree"
if [[ ! -f $work/out/CMakeCache.txt ]]; then
    "$@" cmake -S "$tree" -B "$work/out" -G Ninja \
        -DPORT=GTK -DUSE_GTK4=ON -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
        -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_INSTALL_LIBEXECDIR=lib -DCMAKE_SKIP_RPATH=ON \
        -DENABLE_DOCUMENTATION=OFF -DENABLE_INTROSPECTION=OFF -DENABLE_MINIBROWSER=OFF \
        -DENABLE_WEBDRIVER=OFF -DENABLE_SPEECH_SYNTHESIS=OFF -DENABLE_WEB_RTC=ON \
        -DENABLE_MEDIA_SOURCE_IN_WORKERS=OFF -DUSE_FLITE=OFF -DUSE_LIBBACKTRACE=OFF
fi
grep -qx 'ENABLE_MEDIA_SOURCE_IN_WORKERS:BOOL=OFF' "$work/out/CMakeCache.txt"
grep -Fqx "CMAKE_HOME_DIRECTORY:INTERNAL=$tree" "$work/out/CMakeCache.txt"
"$@" ninja -C "$work/out" -j"${JOBS:-3}" WebKit
for lib in libwebkitgtk-6.0.so.4 libjavascriptcoregtk-6.0.so.1; do
    [[ $(basename "$(readlink -f "$work/out/lib/$lib")") == "$(basename "$(readlink -f "/usr/lib/$lib")")" ]]
    install -m 755 "$work/out/lib/$lib" "$stage/$lib"
    "${STRIP:-strip}" --strip-unneeded "$stage/$lib"
done
engine/system.sh | cmp - "$stage/system"
sha256sum engine/prepare.py engine/partitions.h engine/display.h engine/files.h engine/flush.h engine/preconnect.h blocker/squeeze.h blocker/swap.h engine/build.sh engine/system.sh >"$stage/inputs"
if [[ -d $work/ready ]]; then mv "$work/ready" "$stage/previous"; fi
mv -T "$stage" "$work/ready"
rm -rf -- "$work/ready/previous"
echo "Local WebKitGTK libraries built in $work/ready"
