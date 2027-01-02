# Claude 3: the engine, speed and everyday use

Owns `engine/`, `blocker/`, `tools/`, the life of tabs and processes, downloads, media, Linux reach and releases. Research: `research/speed-and-memory.md`, `research/everyday-gaps.md`, `research/linux.md`.

**Next:** spell checking, then the video that stays with you in a corner.

## To do

Besides "Speed: the goals not reached yet" and the portability points in [tasks.md](../tasks.md):

- [ ] Translation on this computer, like Firefox's. Asks for the owner's yes first: the rule "never a local model" stands
- [ ] The back button shows only two pages at once for all tabs together. Measure what more would cost
- [ ] Memory after hours of opening and closing tabs, not only after the first minute

## Log

| Time | Commit | What |
|---|---|---|
| 2 Jan 23:22 | *this one* | Three pages with 3 million objects each: 1,288 MB, still 1,224 MB a minute after they slept or closed. Now 50 MB one second after sleeping (`ic_view_rest` in `rest.h` ends the process, unless another page lives in it) and about 40 MB twelve seconds after closing (`cachedProcessLifetime` in `engine/prepare.py`, 5 minutes before). A closing page still gets its `pagehide`, so drafts are saved. The system's engine still needs 5 minutes for closed tabs. Test: `parked`. First research files |
