#!/usr/bin/env bash
# Only inside headless.sh. A separate sound server with one monitor and
# no hardware policy means these tests cannot open a physical microphone.
set -euo pipefail
[[ -n "$ICHOR_ROOT" && "$XDG_RUNTIME_DIR" == "$ICHOR_ROOT/run" && "$HOME" == "$ICHOR_ROOT/home" ]] || exit 64
unset PULSE_COOKIE PULSE_RUNTIME_PATH PIPEWIRE_REMOTE GNOME_KEYRING_CONTROL
export PIPEWIRE_RUNTIME_DIR="$XDG_RUNTIME_DIR" PULSE_SERVER="unix:$XDG_RUNTIME_DIR/pulse/native"
export PULSE_SOURCE=ichor_test.monitor PULSE_SINK=ichor_test
pids=()
trap 'kill "${pids[@]}" 2>/dev/null || true; wait || true' EXIT
pipewire >"$ICHOR_ROOT/pw" 2>&1 & pids+=("$!")
# Its manager gives up at once when the server isn't there yet. Without a manager nobody lets a page in its sandbox use
# sound, and the page waits for that for good.
for _ in $(seq 100); do pw-cli info 0 >/dev/null 2>&1 && break; sleep .03; done
wireplumber -p policy >"$ICHOR_ROOT/wp" 2>&1 & manager=$!; pids+=("$manager")
pipewire-pulse >"$ICHOR_ROOT/pulse" 2>&1 & pids+=("$!")
for _ in $(seq 100); do pactl info >/dev/null 2>&1 && break; sleep .03; done
pactl load-module module-null-sink sink_name=ichor_test >/dev/null
[[ "$(pactl list short sources | cut -f2)" == "ichor_test.monitor" ]]
kill -0 "$manager" || { echo "the sound server has no manager"; exit 70; }
if [[ $1 == --live ]]; then
    # Read a key on stdin only into the test bus's nonpersistent session collection.
    shift
    gnome-keyring-daemon --foreground --components=secrets --control-directory="$XDG_RUNTIME_DIR/keyring" >"$ICHOR_ROOT/keys" 2>&1 & pids+=("$!")
    for _ in $(seq 100); do busctl --user status org.freedesktop.secrets >/dev/null 2>&1 && break; sleep .03; done
    secret-tool store --collection=/org/freedesktop/secrets/collection/session --label='Ichor voice test' application io.github.AdarshJ173.Ichor server https://openrouter.ai/api/v1
fi
"$@"
