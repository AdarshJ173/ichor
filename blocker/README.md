# Content blocking

[Ladybird's content_blocker.rs](https://github.com/LadybirdBrowser/ladybird/blob/8eb7a4932f64fa4fcfb03237f99519eb2842bee4/Libraries/LibFetch/Rust/src/content_blocker.rs)
is included verbatim under [BSD-2-Clause](LICENSE.ladybird), including the upstream tests.
It uses [Brave's adblock-rust](https://github.com/brave/adblock-rust) under MPL-2.0.
Ichor provides the small byte-span and panic adapters in `src/lib.rs` so it can run
outside Ladybird. No Ladybird browser engine or C++ utility library is needed.

Run `cargo test --manifest-path blocker/Cargo.toml --locked` to check the Rust side.

YouTube sends its ads from the same servers as its videos, so no address rule can stop them. `extension.c` takes the
entries for them out of the data its player and its Shorts get, on YouTube only and only while ads are blocked there.
This is our own code; no filter project's scriptlets are included. YouTube's video server may still hold a video back
for about as long as the ad would have run.

`tools/filters.sh` fetches the lists and compiles them on your computer: EasyList, EasyPrivacy, AdGuard's base list,
uBlock's lists, EasyList's cookie notices and IndianList. They keep their own licences and none of them is in this
repository. `own.txt` has our few own rules.

Many rules ask for a script by name, for example to skip a waiting page or to keep a pop-up shut. `src/scripts.js` has our
own functions for them, written from their public descriptions. A list can only call these by name; it can never bring code.
Rules that ask for trust (`trusted-…`) are left out.
