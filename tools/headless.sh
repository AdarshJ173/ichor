#!/usr/bin/env bash
# Run a command on a private, invisible Wayland display, sealed off from the desktop you are using:
# its own home, runtime folder, settings and D-Bus, with no desktop services to start.
# usage: tools/headless.sh [WIDTHxHEIGHT] command [args...]
#   ICHOR_HOME=dir   keep the private home between runs (warm caches, for benchmarks)
set -euo pipefail

size=1280x800
if [[ "${1:-}" =~ ^[0-9]+x[0-9]+$ ]]; then size=$1; shift; fi
[[ $# -gt 0 ]] || { echo "usage: $0 [WIDTHxHEIGHT] command [args...]" >&2; exit 64; }

# Short on purpose: a Unix socket path must fit in 108 bytes.
root=$(mktemp -d /tmp/ichor.XXXXXX)
trap 'rm -rf -- "$root"' EXIT
mkdir -m 700 "$root/run"
home=${ICHOR_HOME:-$root/home}
mkdir -p "$home"
# A new home has no list of the video plugins, and making one costs 0.3 to 1 s in the first page that needs it. Nobody
# who uses this computer waits for that, so the list it already has comes along.
plugins=${XDG_CACHE_HOME:-$HOME/.cache}/gstreamer-1.0
if [[ -d "$plugins" && ! -e "$home/.cache/gstreamer-1.0" ]]; then mkdir -p "$home/.cache"; cp -r "$plugins" "$home/.cache/"; fi

cat >"$root/bus.conf" <<XML
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:path=$root/run/bus</listen>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
XML

status=0
env -u LD_LIBRARY_PATH -u DISPLAY -u WAYLAND_DISPLAY -u DBUS_SESSION_BUS_ADDRESS -u XDG_CONFIG_HOME -u XDG_DATA_HOME \
    -u XDG_CACHE_HOME -u XDG_STATE_HOME -u XAUTHORITY -u DESKTOP_STARTUP_ID -u XDG_ACTIVATION_TOKEN \
    HOME="$home" XDG_DATA_HOME="$home/.local/share" XDG_CACHE_HOME="$home/.cache" \
    XDG_CONFIG_HOME="$home/.config" XDG_STATE_HOME="$home/.local/state" XDG_RUNTIME_DIR="$root/run" GSETTINGS_BACKEND=memory GTK_A11Y=none NO_AT_BRIDGE=1 \
    ICHOR_ROOT="$root" ICHOR_SIZE="$size" \
    dbus-run-session --config-file="$root/bus.conf" -- bash -c '
  # For the reminder surface only, get DISPLAY and its matching authority
  # from this private compositor, never the desktop of the person running it.
  if [[ ${ICHOR_XWAYLAND:-0} == 1 ]]; then
    export GDK_BACKEND=wayland GDK_DEBUG=no-portals
    exec mutter --headless --wayland --virtual-monitor "$ICHOR_SIZE" --wayland-display wayland-0 -- "$@"
  fi
  mutter --headless --wayland --no-x11 --virtual-monitor "$ICHOR_SIZE" --wayland-display wayland-0 \
    >"$ICHOR_ROOT/mutter.log" 2>&1 &
  compositor=$!
  # Usually there within 0.2 s. A graphics card that has to wake up first can take several seconds.
  for _ in $(seq 2000); do [[ -S "$XDG_RUNTIME_DIR/wayland-0" ]] && break; sleep 0.01; done
  # Mutter can open the socket before it owns the private input service.
  # Wait for both instead of racing the first Seat.createSession call.
  if [[ ! -S "$XDG_RUNTIME_DIR/wayland-0" ]] || ! gdbus wait --session --timeout=10 org.gnome.Mutter.RemoteDesktop; then
    kill -9 "$compositor" 2>/dev/null || true
    echo "the hidden display or its input service did not start:" >&2; cat "$ICHOR_ROOT/mutter.log" >&2; exit 70
  fi
  status=0
  WAYLAND_DISPLAY=wayland-0 GDK_BACKEND=wayland GDK_DEBUG=no-portals "$@" || status=$?
  kill "$compositor" 2>/dev/null || true
  wait "$compositor" 2>/dev/null || true
  exit $status
' bash "$@" || status=$?
exit $status
