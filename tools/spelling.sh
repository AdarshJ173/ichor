#!/usr/bin/env bash
# usage: tools/spelling.sh [--test]
# Build the spelling checker and put the dictionaries beside it, in build/spelling.
set -euo pipefail
cd "$(dirname "$0")/.."
target=${SPELL_TARGET:-build/spell-target}
[[ ${1:-} != --test ]] || cargo test --quiet --manifest-path spelling/Cargo.toml --target-dir "$target" --release --locked -j 4
cargo build --quiet --manifest-path spelling/Cargo.toml --target-dir "$target" --release --locked -j 4
rm -rf build/spelling && mkdir -p build/spelling
install -m 755 "$target"/release/libichor_spell.so build/spelling/libichor-spell.so
strip --strip-unneeded build/spelling/libichor-spell.so
install -m 644 spelling/words/* build/spelling/
