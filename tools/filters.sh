#!/usr/bin/env bash
# Compile locally. The browser only maps read-only data in its sandbox.
set -euo pipefail
cd "$(dirname "$0")/.."
# What the page module is made of, so that others can see whether theirs is an old one.
made=$(find blocker -path blocker/target -prune -o -type f -print0 | LC_ALL=C sort -z | xargs -0 cat pkg/gtkweb/shim/lists.h tools/filters.sh tools/protection.py | sha256sum | cut -c1-20)
if [[ ${1:-} == --fresh ]]; then [[ -s build/extensions/ichor-page.so && $(cat build/extensions.made 2>/dev/null) == "$made" ]]; exit; fi
mkdir -p build/{lists,extensions}
work=$(mktemp -d build/.filters.XXXXXX)
trap 'rm -rf -- "$work"' EXIT
if [[ ${1:-} == --refresh ]]; then
    tools/protection.py --build build/lists --refresh
    shift
else
    tools/protection.py --build build/lists
fi
lists=(build/lists/{easylist,easyprivacy,adguard,ublock,unbreak,quick,indian}.txt blocker/own.txt)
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
"${CC:-${BLOOD_CC:-clang}}" -std=gnu23 -Wall -Wextra -Werror -O2 -fPIC -fvisibility=hidden -fstack-protector-strong -D_FORTIFY_SOURCE=3 \
    -shared -Wl,-z,relro,-z,now,-z,noexecstack,--no-undefined,--exclude-libs,ALL,--gc-sections \
    -o "$work/ichor-page.so" blocker/extension.c "$work/rules.S" blocker/target/release/libichor_filter.a \
    $(pkg-config --cflags --libs webkitgtk-web-process-extension-6.0 libcrypto) -lm -ldl
strip --strip-unneeded "$work/ichor-page.so"
mv -f "$work/ichor-page.so" build/extensions/ichor-page.so
echo "$made" >build/extensions.made
