#!/usr/bin/env bash
# Check exactly one commit in a copy of its own and, only when all of it is green, move main on GitHub to it.
# usage: [JOBS=7] [CHECK_ENGINE=1] tools/land.sh [COMMIT]
# One at a time for all worktrees of this repository. Without COMMIT, a branch that main has overtaken is rebased first.
# Engine changes also run the packaged checks against verified build inputs.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
home=$PWD; mkdir -p build
exec 9>"$(git rev-parse --path-format=absolute --git-common-dir)/ichor-land.lock"; flock -n 9 || { echo "another worktree is landing, waiting"; flock 9; }
git fetch -q origin || exit 1
if (($# == 0)) && ! git merge-base --is-ancestor origin/main HEAD; then
    # What is still being worked on stays as it is: only commits are checked and landed.
    git rebase -q --autostash origin/main || { git rebase --abort; echo "NOT PUSHED: conflicts with main, rebase by hand"; exit 1; }
    git push -q --force-with-lease origin HEAD || exit 1
fi
sha=$(git rev-parse "${1:-HEAD}") || exit 1; copy=$home/build/land; log=$home/build/land.log
if ! tools/filters.sh --fresh; then tools/filters.sh >build/filters.log 2>&1 || { echo "NOT PUSHED: the page module can't be built, see build/filters.log"; exit 1; }; fi
git merge-base --is-ancestor origin/main "$sha" || { echo "NOT PUSHED: main has moved on, rebase first"; exit 1; }
bundle=${CHECK_ENGINE:-0}
git diff --quiet origin/main "$sha" -- engine tests/engine tools/test-engine.sh || bundle=1
# The repository is public.
if git diff "origin/main..$sha" | grep -nE '^\+.*(@gmail\.com|sk-or-v1-[0-9a-f]{8}|BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{20})'; then echo "NOT PUSHED: private data"; exit 1; fi
rm -rf "$copy"; mkdir -p "$copy/build" "$copy/blocker/target/release"; trap 'rm -rf -- "$copy"' EXIT
git archive "$sha" | tar -x -C "$copy"
cp -a build/extensions "$copy/build/"; cp -a blocker/target/release/ichor-filter "$copy/blocker/target/release/"
if [[ $bundle == 1 ]]; then
    mkdir -p "$copy/build/engine" && ln -s "$home/build/engine/ready" "$copy/build/engine/ready" || exit 1
fi
unset ICHOR_TEST_BINARY ICHOR_HOME
cd "$copy" || exit 1; start=$SECONDS
check() {
    # What does not depend on each other runs side by side.
    blood check || return 1
    local jobs=() bad=0
    tools/build.sh ichor.main -o build/ichor & jobs+=($!)
    tools/build.sh drive.main -o build/ichor-driven & jobs+=($!)
    { blood lint && blood test core; } & jobs+=($!)
    SPELL_TARGET=$home/build/spell-target tools/spelling.sh --test & jobs+=($!)
    { c++ -std=c++20 -O1 -Wall -Wextra tests/engine/jars.cpp $(pkg-config --cflags --libs libsoup-3.0) -o build/jars && build/jars; } & jobs+=($!)
    { export CARGO_TARGET_DIR=$home/build/sync-target; cargo test -q --manifest-path sync/Cargo.toml && cargo build -q --release --manifest-path sync/Cargo.toml && python3 sync/vectors.py --check && python3 tests/sync.py && cp "$CARGO_TARGET_DIR/release/ichor-sync" build/; } & jobs+=($!)
    for j in "${jobs[@]}"; do wait "$j" || bad=1; done
    ((bad)) && { echo "error: a build or unit test failed"; return 1; }
    if [[ $bundle == 1 ]]; then
        tools/test-engine.sh || { echo "error: bundled engine checks failed"; return 1; }
        tools/test-install.sh --with-engine || { echo "error: packaged install checks failed"; return 1; }
    else
        tools/test-install.sh || { echo "error: system-engine install checks failed"; return 1; }
    fi
    JOBS=${JOBS:-7} tools/test-ui.sh && return 0
    # A click test can lose to a busy computer. Each one that failed gets one more try by itself; twice is a failure.
    mapfile -t again < <(grep '^FAIL' "$log" | awk '{print $2}'); ((${#again[@]} && ${#again[@]} < 5)) || return 1
    echo "again: ${again[*]}"; JOBS=1 tools/test-ui.sh "${again[@]}"
}
if check >"$log" 2>&1; then
    echo "$(grep -c '^ok  ' "$log") click tests ok, $((SECONDS - start)) s $(grep '^again' "$log")"
    cd "$home" || exit 1
    git push -q origin "$sha:refs/heads/main" || exit 1
    git fetch -q origin || exit 1
    git merge-base --is-ancestor "$sha" origin/main || { echo "NOT VERIFIED: commit not on main"; exit 1; }
    echo "main is now $(git log -1 --format='%h %s' origin/main)"
else
    grep -E "^FAIL|error|warning" "$log" | head; echo "NOT PUSHED $(cd "$home" && git log -1 --format='%h %s' "$sha"), see build/land.log"; exit 1
fi
