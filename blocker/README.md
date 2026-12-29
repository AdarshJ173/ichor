# Content blocking

[Ladybird's content_blocker.rs](https://github.com/LadybirdBrowser/ladybird/blob/8eb7a4932f64fa4fcfb03237f99519eb2842bee4/Libraries/LibFetch/Rust/src/content_blocker.rs)
is included verbatim under [BSD-2-Clause](LICENSE.ladybird), including the upstream tests.
It uses [Brave's adblock-rust](https://github.com/brave/adblock-rust) under MPL-2.0.
Ichor provides the small byte-span and panic adapters in `src/lib.rs` so it can run
outside Ladybird. No Ladybird browser engine or C++ utility library is needed.

Run `cargo test --manifest-path blocker/Cargo.toml --locked` to check the Rust side.
