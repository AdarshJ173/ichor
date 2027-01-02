#!/usr/bin/env bash
# Exercise the same launcher and libraries as the installed browser. Nothing
# runs against a personal profile, display, sound server or public origin.
set -euo pipefail
cd "$(dirname "$0")/.."
c++ -std=c++20 -O1 -Wall -Wextra tests/engine/display.cpp $(pkg-config --cflags --libs glib-2.0) -o build/display
build/display
stage=$(mktemp -d "$PWD/build/.test-engine.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
engine/stage.sh build/ichor-driven "$stage"
cp -a build/extensions build/spelling "$stage/"
unset ICHOR_HOME CLIPS FEED_NOFILE TRACE STAGGER STACKS ROUND ROUNDS ENGINE_LOG
export ICHOR_TEST_BINARY="$stage/ichor" ICHOR_EXPECT_ENGINE="$stage/engine"

# Run one media workload at a time so its peak resource readings are useful.
timeout 90 tools/headless.sh python3 tests/engine/limits.py
timeout 90 tools/headless.sh tests/engine/https.sh python3 tests/engine/partitions.py
timeout 60 tools/headless.sh tools/test-sound.sh tests/engine/https.sh --instagram python3 tests/engine/instagram.py
timeout 35 tools/headless.sh tests/engine/https.sh --instagram python3 tests/engine/photos.py
timeout 60 tools/headless.sh python3 tests/engine/dropped.py
timeout 60 tools/headless.sh python3 tests/ui/sooner.py
timeout 60 tools/headless.sh python3 tests/ui/parked.py
timeout 90 tools/headless.sh python3 tests/ui/squeeze.py
timeout 60 tools/headless.sh python3 tests/ui/back.py
timeout 110 tools/headless.sh python3 tests/ui/house.py
timeout 60 tools/headless.sh python3 tests/ui/spelling.py
timeout 30 tools/headless.sh python3 tests/engine/wheel.py
timeout 35 tools/headless.sh python3 tests/engine/responsive.py
for test in playlist formats streams feed; do
    echo "Bundled engine: $test"
    timeout 120 tools/headless.sh tools/test-sound.sh python3 "tests/engine/$test.py"
done
STAGGER=1 CLIPS=15 timeout 90 tools/headless.sh tools/test-sound.sh python3 tests/engine/feed.py
CLIPS=12 timeout 90 tools/headless.sh tools/test-sound.sh python3 tests/engine/reels.py
for pause in 400 900; do
    ROUND=$pause ROUNDS=6 timeout 60 tools/headless.sh tools/test-sound.sh python3 tests/engine/crowd.py
done
echo "Bundled engine checks passed"
