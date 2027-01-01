#!/usr/bin/env bash
# Build the engine again in a folder that was built before, with limits that leave the computer usable.
# The build only knows the path it was configured in, so this folder stands there, in a view of its own.
# usage: engine/again.sh      a few minutes after a small change
set -euo pipefail
cd "$(dirname "$0")/.."
here=$PWD
there=$(sed -n 's/^CMAKE_HOME_DIRECTORY:INTERNAL=//p' build/engine/out/CMakeCache.txt)
there=${there%/build/engine/src/*}
exec systemd-run --user --wait --pipe --collect --quiet --unit="ichor-engine-$$" --property=MemoryHigh=9G --property=MemoryMax=11G \
    --property=MemorySwapMax=512M --property=CPUQuota=1000% --property=Nice=10 --setenv=JOBS="${JOBS:-6}" --setenv=PATH="$PATH" --setenv=STRIP=strip \
    bwrap --dev-bind / / --bind "$here" "$there" --chdir "$there" --die-with-parent engine/build.sh "$there/build/engine/inside.sh"
