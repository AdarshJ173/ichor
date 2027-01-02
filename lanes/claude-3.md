# Claude 3: the engine, speed and everyday use

Owns `engine/`, `blocker/`, `tools/`, the life of tabs and processes, downloads, media, Linux reach and releases. Research: `research/speed-and-memory.md`, `research/everyday-gaps.md`, `research/linux.md`.

**Next:** why 12 sites need 769 MiB

## To do

Besides "Speed: the goals not reached yet" and the portability points in [tasks.md](../tasks.md):

- [ ] Translation on this computer, like Firefox's. Asks for the owner's yes first: the rule "never a local model" stands
- [ ] The back button shows only two pages at once for all tabs together. Measure what more would cost
- [ ] Memory after hours of opening and closing tabs, not only after the first minute
- [ ] Spelling for other languages without a visit to the package manager: fetch a dictionary on a click
- [ ] The corner video in a window of its own, over other programs. On Wayland only the desktop can keep it on top: call it "Picture-in-Picture", which KDE rules and GNOME's extension know
- [ ] Subtitles in the corner video on sites that draw them beside the video (YouTube)

## Log

| Time | Commit | What |
|---|---|---|
| 2 Jan 23:52 | *this one* | The same view moves into a card (`corner.h`) without being hidden or resized in between, and `ui/corner.js` lifts the video over its page with a popover, into the part the card shows. Finds players in shadow rooms and in frames of other sites. Drag it to any corner, pull it larger, seek, pause, click to go back. Closing it offers "Never on this site". Tried on youtube.com too. Missing: subtitles that a site draws itself, and a window over other programs. Test: `corner` |
| 2 Jan 23:33 | `cda2e67` | Spell checking with nothing to install. WebKit asks a library called Enchant; `spelling.h` answers its eleven questions itself, so it works with the system's engine too. The checker is the `spellbook` crate (`spelling/`), the American and British word lists come along. Opening both takes 45 ms at the first word and 5 MB, a word 3 µs, guesses 20 to 80 ms per list. "Add to your words" did nothing in WebKit on Linux, it does now. Switch: Settings, Look, Writing. Not tried: languages that write without spaces. Test: `spelling` |
| 2 Jan 23:22 | `f11e92d` | Three pages with 3 million objects each: 1,288 MB, still 1,224 MB a minute after they slept or closed. Now 50 MB one second after sleeping (`ic_view_rest` in `rest.h` ends the process, unless another page lives in it) and about 40 MB twelve seconds after closing (`cachedProcessLifetime` in `engine/prepare.py`, 5 minutes before). A closing page still gets its `pagehide`, so drafts are saved. The system's engine still needs 5 minutes for closed tabs. Test: `parked`. First research files |
