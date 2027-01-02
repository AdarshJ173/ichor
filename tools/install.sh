#!/usr/bin/env bash
# User-local install. Leave running browsers, profile data and default handlers alone.
set -euo pipefail
cd "$(dirname "$0")/.."
if (( $# > 1 )) || [[ $# == 1 && $1 != --with-engine ]]; then
    echo "usage: $0 [--with-engine]" >&2
    exit 64
fi
tools/build-reminders.sh
app=io.github.AdarshJ173.Ichor
base="$HOME/.local/opt/ichor"
launcher="$HOME/.local/bin/ichor"
share=${XDG_DATA_HOME:-"$HOME/.local/share"}
desktop="$share/applications/$app.desktop"
icon="$share/icons/hicolor/scalable/apps/$app.svg"
if [[ ! -x build/ichor || ! -s build/extensions/ichor-page.so || ! -s build/spelling/libichor-spell.so ]]; then
    echo 'Build Ichor, its protection module and its spelling (tools/spelling.sh) before installing.' >&2
    exit 1
fi
if [[ -e "$launcher" || -L "$launcher" ]] && [[ $(readlink "$launcher" || true) != "$base/current/ichor" ]]; then
    echo "Another launcher already exists at $launcher" >&2
    exit 1
fi
mkdir -p "$base" "$(dirname "$launcher")" "$(dirname "$desktop")" "$(dirname "$icon")"
stage=$(mktemp -d "$base/.install.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir -m 755 -p "$stage/bin/extensions" "$stage/bin/spelling"
install -m 755 build/ichor-reminders build/ichor-island "$stage/bin/"
if (( $# )); then
    engine/stage.sh build/ichor "$stage/bin"
else
    install -m 755 build/ichor "$stage/bin/"
fi
install -m 755 tools/protection.py blocker/target/release/ichor-filter "$stage/bin/"
install -m 644 blocker/own.txt "$stage/bin/"
install -m 644 build/extensions/ichor-page.so "$stage/bin/extensions/"
install -m 644 build/spelling/* "$stage/bin/spelling/"
tag=$(cd "$stage/bin" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -c1-20)
dest="$base/$tag"
python3 - "$launcher" "$stage/$app.desktop" "$app" <<'PY'
from pathlib import Path
import sys
exe, target, app = sys.argv[1:]
if any(ch in exe for ch in '\n\r"\\`$%'):
    raise SystemExit("Unsupported characters in the launcher path")
Path(target).write_text(Path(f"packaging/{app}.desktop.in").read_text().replace("@BINARY@", exe))
PY
if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$stage/$app.desktop"; fi
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
keep_worker=false
if cmp -s "$base/current/ichor-reminders" "$stage/bin/ichor-reminders" &&
    cmp -s "$base/current/ichor-island" "$stage/bin/ichor-island" &&
    cmp -s "$unit_dir/ichor-reminders.service" packaging/ichor-reminders.service &&
    systemctl --user is-enabled --quiet ichor-reminders.service 2>/dev/null &&
    systemctl --user is-active --quiet ichor-reminders.service 2>/dev/null; then
    keep_worker=true
fi
if [[ ! -e $dest ]]; then mv -T "$stage/bin" "$dest"; fi
ln -s "$tag" "$stage/current"
mv -Tf "$stage/current" "$base/current"
if [[ ! -L "$launcher" ]]; then ln -s "$base/current/ichor" "$launcher"; fi
install -m 644 "pkg/gtkweb/shim/ui/$app.svg" "$icon"
install -m 644 "$stage/$app.desktop" "$desktop"
if command -v update-desktop-database >/dev/null; then update-desktop-database "$share/applications" || true; fi
if [[ $keep_worker == false ]]; then
    mkdir -p "$unit_dir"
    install -m 644 packaging/ichor-reminders.service "$unit_dir/"
    if command -v systemctl >/dev/null && systemctl --user is-active --quiet graphical-session.target; then
        systemctl --user daemon-reload
        systemctl --user enable ichor-reminders.service
        systemctl --user restart ichor-reminders.service
        systemctl --user is-active --quiet ichor-reminders.service
    else
        printf 'A running systemd user session is required to enable desktop reminders.\n' >&2
    fi
fi
printf 'Installed %s\nLauncher %s\nMenu %s\n' "$dest" "$launcher" "$desktop"
