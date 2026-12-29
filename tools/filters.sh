#!/usr/bin/env bash
# Compile locally. The browser only maps read-only data in its sandbox.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/{lists,extensions}
work=$(mktemp -d build/.filters.XXXXXX)
trap 'rm -rf -- "$work"' EXIT
lists=()
for name in easylist easyprivacy; do
    target=build/lists/$name.txt
    if [[ ! -s $target || ${1:-} == --refresh ]]; then
        curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
            --max-filesize 12582912 --max-time 90 --retry 2 "https://easylist.to/easylist/$name.txt" -o "$work/$name.txt"
        grep -iq "^! Title: $name" "$work/$name.txt"
        [[ $(wc -l <"$work/$name.txt") -ge 10000 ]]
        target=$work/$name.txt
    fi
    lists+=("$target")
done
if [[ ${1:-} == --refresh ]]; then shift; fi
cargo build --manifest-path blocker/Cargo.toml --release --locked -j 4
blocker/target/release/ichor-filter "$work/rules.dat" "${lists[@]}" "$@"
cat >"$work/rules.S" <<ASM
.section .rodata
.balign 8
.hidden ichor_rules, ichor_rules_end
.global ichor_rules, ichor_rules_end
ichor_rules:
.incbin "$work/rules.dat"
ichor_rules_end:
.section .note.GNU-stack,"",@progbits
ASM
cc -std=gnu17 -Wall -Wextra -Werror -O2 -fPIC -fvisibility=hidden -fstack-protector-strong -D_FORTIFY_SOURCE=3 \
    -shared -Wl,-z,relro,-z,now,-z,noexecstack,--no-undefined,--exclude-libs,ALL,--gc-sections \
    -o "$work/ichor-page.so" blocker/extension.c "$work/rules.S" blocker/target/release/libichor_filter.a \
    $(pkg-config --cflags --libs webkitgtk-web-process-extension-6.0) -lm -ldl
strip --strip-unneeded "$work/ichor-page.so"
for name in easylist easyprivacy; do
    if [[ -e $work/$name.txt ]]; then mv "$work/$name.txt" "build/lists/$name.txt"; fi
done
rm -f build/extensions/*.so
mv "$work/ichor-page.so" build/extensions/ichor-page.so
