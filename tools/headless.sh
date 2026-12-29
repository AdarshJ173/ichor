#!/usr/bin/env bash
# Run a command on a private, invisible Wayland display with its own D-Bus session,
# so tests and benchmarks never touch the desktop you are using.
# usage: tools/headless.sh [WIDTHxHEIGHT] command [args...]
set -euo pipefail
size=1280x800
if [[ "${1:-}" =~ ^[0-9]+x[0-9]+$ ]]; then size=$1; shift; fi
[[ $# -gt 0 ]] || { echo "usage: $0 [WIDTHxHEIGHT] command [args...]" >&2; exit 64; }
export ICHOR_SOCKET="ichor-test-$$" ICHOR_SIZE="$size"
exec dbus-run-session -- bash -c '
  log=$(mktemp); trap "rm -f $log" EXIT
  mutter --headless --wayland --no-x11 --virtual-monitor "$ICHOR_SIZE" --wayland-display "$ICHOR_SOCKET" >"$log" 2>&1 &
  compositor=$!
  for _ in $(seq 200); do [[ -S "$XDG_RUNTIME_DIR/$ICHOR_SOCKET" ]] && break; sleep 0.02; done
  [[ -S "$XDG_RUNTIME_DIR/$ICHOR_SOCKET" ]] || { echo "headless compositor did not start:" >&2; cat "$log" >&2; exit 70; }
  unset DISPLAY
  WAYLAND_DISPLAY="$ICHOR_SOCKET" GDK_BACKEND=wayland GDK_DEBUG=no-portals "$@"
  status=$?
  kill "$compositor" 2>/dev/null; wait "$compositor" 2>/dev/null
  exit $status
' bash "$@"
