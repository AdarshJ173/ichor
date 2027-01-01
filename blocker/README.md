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
uBlock's lists and IndianList. They keep their own licences and none of them is in this
repository. `own.txt` has our few own rules.

Sign-in controls and cookie choices are not ads. Ichor does not subscribe to
a cookie-banner hiding list or hide identity pickers. This is independent of
blocking trackers and isolating third-party cookies. The previous rules cache
is ignored without discarding the local phishing list.

Many rules ask for a script by name, for example to skip a waiting page or to keep a pop-up shut. `src/scripts.js` has our
own functions for them, written from their public descriptions. A list can only call these by name; it can never bring code.
Rules that ask for trust (`trusted-…`, `rpnt`) are left out: they could put any code into a page.

Some pages wait for a script that is blocked: a video for Google's ad kit, a button for the analytics. Rules with
`redirect=` name something to give them in its place. `src/standins.js` has our own ones, written from the public
descriptions of those scripts. They do nothing, send nothing, and say at once that there is no ad. A name nobody knows here
just stays blocked.

## Updating protection

An installed Ichor checks for new filter data while a regular window is open.
Settings → About → Protection lets you turn off automatic checks or check now.
Automatic checks skip metered networks. Phishing Army is checked every four
hours, uBlock quick fixes every twelve hours and the remaining lists daily.
The providers see the list downloads. No visited URL is submitted to them.

The updater fetches text over HTTPS, reuses ETags and rejects HTML, unexpected
titles, small files and abrupt drops in size. Only the installed compiler runs.
It publishes read-only data in the XDG cache with an integrity checksum and
atomic replacement. The page processes can read the published data, never the
source cache. Existing pages can use updated rules on the next navigation.
If cached rules fail validation, Ichor has a built-in copy of the ad filters.
A missing phishing list means the local reputation check is unavailable until
the next successful download. This check uses exact hostnames, independent of
ad-blocking exceptions. It cannot detect every malicious site.

The [Phishing Army](https://phishing.army/) feed is fetched on the user's device
for personal use and is not redistributed here. Check the feed's terms before
organizational or commercial use.

Run `python3 tests/protection.py` to exercise the download failure cases and
`tools/test-ui.sh lists` to check live updates, redirects and the fallback.
