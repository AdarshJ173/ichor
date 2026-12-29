#!/usr/bin/env bash
# Compile locally. The browser only maps read-only data in its sandbox.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/{lists,extensions}
work=$(mktemp -d build/.filters.XXXXXX)
trap 'rm -rf -- "$work"' EXIT
lists=()
fetched=()
# Name, the least number of lines, the start of its title, address. Nothing of them is in this repository.
while read -r name least title url; do
    target=build/lists/$name.txt
    if [[ ! -s $target || ${1:-} == --refresh ]]; then
        target=$work/$name.txt
        curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
            --max-filesize 25165824 --max-time 90 --retry 2 "$url" -o "$target" &
        fetched+=("$name $least $title")
    fi
    lists+=("$target")
done <<LISTS
easylist 10000 EasyList https://easylist.to/easylist/easylist.txt
easyprivacy 10000 EasyPrivacy https://easylist.to/easylist/easyprivacy.txt
adguard 10000 AdGuard https://filters.adtidy.org/extension/ublock/filters/2_without_easylist.txt
ublock 5000 uBlock https://ublockorigin.github.io/uAssets/filters/filters.min.txt
unbreak 500 uBlock https://ublockorigin.github.io/uAssets/filters/unbreak.min.txt
quick 50 uBlock https://ublockorigin.github.io/uAssets/filters/quick-fixes.min.txt
cookies 5000 EasyList https://secure.fanboy.co.nz/fanboy-cookiemonster_ubo.txt
indian 1000 IndianList https://easylist-downloads.adblockplus.org/indianlist.txt
LISTS
wait
for list in "${fetched[@]}"; do
    read -r name least title <<<"$list"
    grep -iq "^! Title: $title" "$work/$name.txt"
    [[ $(wc -l <"$work/$name.txt") -ge $least ]]
done
lists+=(blocker/own.txt)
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
for list in "${fetched[@]}"; do mv "$work/${list%% *}.txt" build/lists/; done
rm -f build/extensions/*.so
mv "$work/ichor-page.so" build/extensions/ichor-page.so
