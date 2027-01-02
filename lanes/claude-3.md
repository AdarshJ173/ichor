# Claude 3: the engine, speed and everyday use

Owns `engine/`, `blocker/`, `tools/`, the life of tabs and processes, downloads, media, Linux reach and releases. Research: `research/speed-and-memory.md`, `research/everyday-gaps.md`, `research/linux.md`.

**Next:** a Flatpak people can download

## To do

Besides "Speed: the goals not reached yet" and the portability points in [tasks.md](../tasks.md):

- [ ] Translation on this computer, like Firefox's. Asks for the owner's yes first: the rule "never a local model" stands
- [x] The back button shows only two pages at once for all tabs together. Measure what more would cost
- [ ] Memory after hours of opening and closing tabs, not only after the first minute
- [ ] Spelling for other languages without a visit to the package manager: fetch a dictionary on a click
- [ ] The corner video in a window of its own, over other programs. On Wayland only the desktop can keep it on top: call it "Picture-in-Picture", which KDE rules and GNOME's extension know
- [ ] Subtitles in the corner video on sites that draw them beside the video (YouTube)
- [ ] Battery in the comparison: watts with 30 tabs open, not only seconds. That is what people switch for (`research/speed-and-memory.md`)

## Log

| Time | Commit | What |
|---|---|---|
| 3 Jan 01:31 | *this one* | Ichor's engine keeps eight pages for the back button (five below 12 GB, two below 6) and squeezes them after ten seconds. The Verge is back after 41 ms instead of 1,463. Found on the way: WebKitGTK lost the place of a page that is left within 300 ms of scrolling, and typed text when it had to load again. Of eleven sites it found none again, ours all. Waiting pages go at 90% of memory (read in the source, not tried). Test: `back`, only with our engine |
| 3 Jan 00:31 | `aa31f51` | Shield, "More for this site": Sound, Videos start by themselves, JavaScript. A quiet site is quiet in every new tab. Tabs in Settings has "Videos start by themselves" for all. Scripts need our engine (`ichor-scripts` in `engine/prepare.py`): only the page's own stop, it shows its `<noscript>`, Ichor's go on. A page that is still empty after 3 s with something blocked on it offers "Try without", once per site (`empty.blood`). Research: `linux.md`, why people leave. Flathub takes no packaging file an AI helped with. Tests: `house`, `empty`. Not tried on public sites |
| 3 Jan 00:13 | `88b98f6` | After five minutes behind the others the memory of a tab goes into compressed swap (`blocker/squeeze.h`, asked for by `ic_view_squeeze` in `rest.h`), at once when the computer runs short. The page goes on. 12 small sites: 839 MB, then 373 and 50 MB of swap; eight real ones: 2,267 MB, then 936 and 156. Back within 43 ms. Only with zram or zswap. The page module has to be new: `tools/filters.sh`, and land.sh now does that itself. Test: `squeeze` |
| 2 Jan 23:52 | `ec2f854` | The same view moves into a card (`corner.h`) without being hidden or resized in between, and `ui/corner.js` lifts the video over its page with a popover, into the part the card shows. Finds players in shadow rooms and in frames of other sites. Drag it to any corner, pull it larger, seek, pause, click to go back. Closing it offers "Never on this site". Tried on youtube.com too. Missing: subtitles that a site draws itself, and a window over other programs. Test: `corner` |
| 2 Jan 23:33 | `cda2e67` | Spell checking with nothing to install. WebKit asks a library called Enchant; `spelling.h` answers its eleven questions itself, so it works with the system's engine too. The checker is the `spellbook` crate (`spelling/`), the American and British word lists come along. Opening both takes 45 ms at the first word and 5 MB, a word 3 µs, guesses 20 to 80 ms per list. "Add to your words" did nothing in WebKit on Linux, it does now. Switch: Settings, Look, Writing. Not tried: languages that write without spaces. Test: `spelling` |
| 2 Jan 23:22 | `f11e92d` | Three pages with 3 million objects each: 1,288 MB, still 1,224 MB a minute after they slept or closed. Now 50 MB one second after sleeping (`ic_view_rest` in `rest.h` ends the process, unless another page lives in it) and about 40 MB twelve seconds after closing (`cachedProcessLifetime` in `engine/prepare.py`, 5 minutes before). A closing page still gets its `pagehide`, so drafts are saved. The system's engine still needs 5 minutes for closed tabs. Test: `parked`. First research files |
