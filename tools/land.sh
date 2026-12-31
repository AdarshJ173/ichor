#!/usr/bin/env bash
# Check exactly one commit in a copy of its own and, only when all of it is green, move main on GitHub to it.
# usage: [JOBS=7] tools/land.sh [COMMIT]     about 70 s. You can keep working meanwhile: it never looks at uncommitted files.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
home=$PWD; mkdir -p build
exec 9>build/land.lock; flock 9
sha=$(git rev-parse "${1:-HEAD}") || exit 1; copy=$home/build/land; log=$home/build/land.log
[[ -d build/extensions && -x blocker/target/release/ichor-filter ]] || { echo "run tools/filters.sh first"; exit 1; }
git fetch -q origin
git merge-base --is-ancestor origin/main "$sha" || { echo "NOT PUSHED: main has moved on, rebase first"; exit 1; }
# The repository is public.
if git diff "origin/main..$sha" | grep -nE '^\+.*(@gmail\.com|sk-or-v1-[0-9a-f]{8}|BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{20})'; then echo "NOT PUSHED: private data"; exit 1; fi
rm -rf "$copy"; mkdir -p "$copy/build" "$copy/blocker/target/release"; trap 'rm -rf -- "$copy"' EXIT
git archive "$sha" | tar -x -C "$copy"
cp -a build/extensions "$copy/build/"; cp -a blocker/target/release/ichor-filter "$copy/blocker/target/release/"
cd "$copy" || exit 1; start=$SECONDS
check() {
    # What does not depend on each other runs side by side.
    blood check || return 1
    local jobs=() bad=0
    blood build ichor.main -o build/ichor & jobs+=($!)
    blood build drive.main -o build/ichor-driven & jobs+=($!)
    { blood lint && blood test core; } & jobs+=($!)
    { c++ -std=c++20 -O1 -Wall -Wextra tests/engine/jars.cpp $(pkg-config --cflags --libs libsoup-3.0) -o build/jars && build/jars; } & jobs+=($!)
    for j in "${jobs[@]}"; do wait "$j" || bad=1; done
    ((bad)) && { echo "error: a build or unit test failed"; return 1; }
    JOBS=${JOBS:-7} tools/test-ui.sh && return 0
    # A click test can lose to a busy computer. Each one that failed gets one more try by itself; twice is a failure.
    mapfile -t again < <(grep '^FAIL' "$log" | awk '{print $2}'); ((${#again[@]} && ${#again[@]} < 5)) || return 1
    echo "again: ${again[*]}"; JOBS=1 tools/test-ui.sh "${again[@]}"
}
if check >"$log" 2>&1; then
    echo "$(grep -c '^ok  ' "$log") click tests ok, $((SECONDS - start)) s $(grep '^again' "$log")"
    cd "$home" && git push -q origin "$sha:refs/heads/main" 2>&1 | grep -v '^remote'; git fetch -q origin
    echo "main is now $(git log -1 --format='%h %s' origin/main)"
else
    grep -E "^FAIL|error|warning" "$log" | head; echo "NOT PUSHED $(cd "$home" && git log -1 --format='%h %s' "$sha"), see build/land.log"; exit 1
fi
