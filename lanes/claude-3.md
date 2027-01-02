# Claude 3: the engine, speed and everyday use

Owns `engine/`, `blocker/`, `tools/`, the life of tabs and processes, downloads, media, Linux reach and releases. Research: `research/speed-and-memory.md`, `research/everyday-gaps.md`, `research/linux.md`.

**Next:** the video that stays with you in a corner

## To do

Besides "Speed: the goals not reached yet" and the portability points in [tasks.md](../tasks.md):

- [ ] Translation on this computer, like Firefox's. Asks for the owner's yes first: the rule "never a local model" stands
- [ ] The back button shows only two pages at once for all tabs together. Measure what more would cost
- [ ] Memory after hours of opening and closing tabs, not only after the first minute
- [ ] Spelling for other languages without a visit to the package manager: fetch a dictionary on a click

## Log

| Time | Commit | What |
|---|---|---|
| 2 Jan 23:33 | *this one* | Spell checking with nothing to install. WebKit asks a library called Enchant; `spelling.h` answers its eleven questions itself, so it works with the system's engine too. The checker is the `spellbook` crate (`spelling/`), the American and British word lists come along. Opening both takes 45 ms at the first word and 5 MB, a word 3 µs, guesses 20 to 80 ms per list. "Add to your words" did nothing in WebKit on Linux, it does now. Switch: Settings, Look, Writing. Not tried: languages that write without spaces. Test: `spelling` |
| 2 Jan 23:22 | `f11e92d` | Three pages with 3 million objects each: 1,288 MB, still 1,224 MB a minute after they slept or closed. Now 50 MB one second after sleeping (`ic_view_rest` in `rest.h` ends the process, unless another page lives in it) and about 40 MB twelve seconds after closing (`cachedProcessLifetime` in `engine/prepare.py`, 5 minutes before). A closing page still gets its `pagehide`, so drafts are saved. The system's engine still needs 5 minutes for closed tabs. Test: `parked`. First research files |
