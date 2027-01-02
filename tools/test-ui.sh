#!/usr/bin/env bash
# Run the UI tests side by side. Each one gets its own hidden display, home and profile, so they can't disturb each other.
# usage: tools/test-ui.sh [NAME...]     JOBS=4 sets how many run at once
set -uo pipefail
cd "$(dirname "$0")/.."
# Shared helpers, followed by tests that need the repaired engine, a separate reference build or installation.
skip=' asking back fixture ichor installed reference '
names=("$@")
if ((${#names[@]} == 0)); then
    for file in tests/ui/*.py; do
        name=$(basename "$file" .py)
        [[ $skip == *" $name "* ]] || names+=("$name")
    done
fi
if [[ " ${names[*]} " == *" delivery "* ]]; then tools/build-reminders.sh || exit 1; fi
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
one() {
    local start=$SECONDS
    local xwayland=0
    if [[ $1 == delivery ]]; then xwayland=1; fi
    if ICHOR_XWAYLAND=$xwayland timeout 90 tools/headless.sh python3 "tests/ui/$1.py" >"$2/$1" 2>&1; then
        printf 'ok    %-14s %2ds  %s\n' "$1" $((SECONDS - start)) "$(grep -v "^libmutter-Message:" "$2/$1" | sed "/^$/d" | tail -1 | cut -c1-110)"
    else
        printf 'FAIL  %-14s %2ds\n' "$1" $((SECONDS - start))
        sed 's/^/      /' "$2/$1" | tail -25
        return 1
    fi
}
export -f one
printf '%s\n' "${names[@]}" | xargs -P "${JOBS:-4}" -I{} bash -c 'one "$1" "$2"' _ {} "$out"
