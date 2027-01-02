# Ichor: tasks

Our own Linux browser, written in Blood, inspired by [Search](https://github.com/driceroland/Search).
Repo: <https://github.com/AdarshJ173/ichor>. This file is updated with every commit. **Last update: 2 January 2027, 13:18 IST.**

**Contents:** [Right now](#right-now) · [For any AI that takes over](#for-any-ai-that-takes-over-start-here) · [Rules](#rules) · [To do](#to-do) · [Log](#log) · [Done](#done) · [Numbers](#last-measured-numbers)

---

# Right now

| | |
|---|---|
| Resume here | The next portability point is native Xorg, other Wayland compositors and a session without systemd. Xwayland on Mutter is not native Xorg. Leave the tested installation alone during this work |
| Installed | Clean install from `cf9c588` at 13:03 on 2 January 2027. One native Blood 0.0.30 release, thin LTO, with packaged WebKitGTK (`~/.local/opt/ichor/fbcbeb353088ebbc4e82`). The browser binary matches the clean build. Keep build experiments separate from this installation |
| Checked | Clean x86-64 builds and 98 logic tests each on CachyOS, Ubuntu 26.04.1 and Fedora 44. Six UI checks each on the Ubuntu and Fedora binaries with their own libraries on a private Mutter display: page controls, blocking, flags, PDF, calendar and options. CachyOS native thin-LTO build with packaged engine passed isolated Wayland and Xwayland launcher tests |
| Verified improvement | With the unused GPU asleep, median startup fell from **1032.5 to 219.9 ms** on this laptop. No forced timer, no graphics acceleration change. See [measurements](#last-measured-numbers) |
| Worktrees | `.claude/worktrees/instagram-playback` is on `build/linux-dependencies` from `cf9c588`. The owner's root checkout is older and has local changes. Do not reset, clean or pull over it |

**The two problems that started this**

| Problem | Cause | State |
|---|---|---|
| Claude artifacts don't show on the Claude website | The artifact's frame never got its sign-in cookie, because the engine blocks all cookies of embedded sites | Fixed in our repaired engine: embedded sites get their own cookies, separate for each site they are embedded in. Works on test pages. **Not yet tried with a real sign-in** |
| Instagram Reels lag and some show a player error | **Two faults, both in the engine, both measured on the owner's signed-in feed.** 1. *The page froze for good.* Instagram builds up to 15 players at once and jumps in each while it still loads. For a jump, WebKit's main thread empties the pipeline and waits for GStreamer's queue thread. That one was parked inside `playsink`, which holds the first track until the second is there, and the second only comes through the main thread. 2. *Videos died.* The graphics chip refuses a picture now and then, mostly the first one after a jump (`frame_num 2, poc 4`), and WebKit ended the video at the first refusal | **Repaired**, in `engine/flush.h` and in the `max-errors` edit of `engine/prepare.py`. Open files are not a cause: the feed used up to 1,083, and a page may have 4,096. Signed-in feed, hidden window: 15 of 15, 22 of 22 and, with exactly the installed engine, 20 of 20 Reels played, 23 to 30 pictures per second, slowest answer of the page 184 ms. Before: about 8 of 22 failed, or the page froze. `tests/engine/crowd.py` does the same offline and froze the old engine every time. **Confirmed by the owner on 1 January, 18:00: "works great, smooth, no problem at all"** |

After an install: quit Ichor completely, open it again.

---

# For any AI that takes over: start here

Read this part and [Rules](#rules), then take the first open point of [To do](#to-do). Nothing has to be set up first on this computer.

## What it is

- One window. Everything around the page is **Blood** (a small systems language, version 0.0.30). A thin **C** layer talks to GTK 4 and libadwaita. Pages are drawn by **WebKitGTK 6.0**. The ad blocker is **Rust** (Brave's engine) inside WebKit's page processes.
- Linux first. Primary testing on CachyOS Wayland, with X11 smoke tests through Xwayland. Native Xorg and other distributions are not yet certified. Ichor code is MIT; third-party components retain their own licenses.
- The person using it wants it fast, calm and safe, and wants to be told plainly what works and what doesn't.

## First five minutes

Make a worktree of your own, never share one. It has no `build/` and no compiled blocker, so take those over instead of building them again:

```sh
cd ~/Projects/ichor && git fetch && git worktree list
git worktree add -b my-branch .claude/worktrees/my-branch origin/main && cd .claude/worktrees/my-branch
from=../nifty-jepsen-47d2e1
mkdir -p build blocker/target/release
cp -a --reflink=auto $from/build/extensions $from/build/lists build/
cp -a $from/blocker/target/release/ichor-filter blocker/target/release/
```

Then prove that everything runs. It should end with two lines that begin with `ok`:

```sh
blood check && tools/build.sh drive.main -o build/ichor-driven && JOBS=2 tools/test-ui.sh find page
```

On another computer: install the [build dependencies](README.md#build) and Mutter, then run `tools/filters.sh` once. It downloads the filter lists and compiles the blocker. Use `tools/build.sh` rather than plain `blood build` for both GTK targets.

To learn Blood: `blood guide` (language), `blood guide std` (library), `blood show NAME` (one symbol with its callers), `blood map`.

## Where things are

| Place | What |
|---|---|
| `app/` | The program itself, only a few lines |
| `pkg/core/` | Logic without a window: addresses, commands, options, session, downloads, tasks, the AI's language. **Has the unit tests** |
| `pkg/shell/` | The browser. `browser.blood` holds the state and handles every event, `tabs.blood` the tabs, `chrome.blood` the frame and the shortcuts, `ids.blood` the number of every button, `agent.blood` the AI at work |
| `pkg/gtkweb/gtkweb.blood` | The list of C functions Blood may call, and the event numbers |
| `pkg/gtkweb/shim/` | The C layer. `ic_shim.c` includes all the `.h` files, so it is **one** file for the compiler. Each `.h` says at its top what it is for |
| `pkg/gtkweb/shim/ui/` | Styles, and the scripts Ichor runs in pages: `agent.js` (what the AI sees and does), `logins.js`, `held.js` (typed text), `watching.js` (videos), `cosmetic.js` (hides ads), `reader.js` |
| `blocker/` | Ad blocker: `src/` in Rust, `extension.c` is loaded into page processes, `own.txt` our own rules |
| `engine/` | Our repairs to WebKitGTK 2.54.6: `prepare.py` changes the source, `build.sh` builds it, `stage.sh` packs it, `launch.sh` starts Ichor with it |
| `drive/` | A test build with a remote control: the same browser, plus commands over a socket. They are listed at the top of `drive.blood` |
| `tests/ui/` | Click tests, one file for each topic. `ichor.py` is the helper (`Seat` is keyboard and mouse, `Ichor` the browser), `fixture.py` a small web server |
| `tests/engine/` | Tests of the repaired engine |
| `reminders/` | The program that reminds of tasks while the browser is closed |
| `tools/` | Build, test, install, compare, land |

**How something happens:** GTK or WebKit calls the C layer → it queues an event with `push(EV_…, id, a, b, text)` → `Browser.on` in `browser.blood` handles it → Blood calls `gtkweb.Sys.…` to change what is on screen. No page script can reach Blood directly.

**How to add a feature:** logic with a unit test in `pkg/core` → a number in `ids.blood` → the event in `browser.blood` → a C function in the right `.h`, plus its line in `gtkweb.blood` → a click test in `tests/ui`.

## Everyday commands

| What | Command | Takes |
|---|---|---|
| Types, style, logic | `blood check && blood lint && blood test core` | a few seconds |
| The browser | `tools/build.sh ichor.main -o build/ichor` | a few seconds |
| The test build | `tools/build.sh drive.main -o build/ichor-driven` | a few seconds |
| Some click tests | `JOBS=6 tools/test-ui.sh links split find` | 2 to 40 s each |
| Mouse, keyboard and wheel timing on two loaded pages | `tools/headless.sh python3 tools/latency.py` | about 8 s |
| All click tests | `JOBS=7 tools/test-ui.sh` | about a minute |
| One of them, with its output | `tools/headless.sh python3 tests/ui/links.py` | |
| Engine tests | `tools/test-engine.sh` after building the driver and matching libraries. Checks both processes actually loaded them | |
| A page that froze | `STACKS=1 ROUND=400 tools/headless.sh tools/test-sound.sh python3 tests/engine/crowd.py` with `ICHOR_TEST_BINARY` set prints what every thread of the frozen page does. `STACKS=file.py` runs that gdb script on it instead. To find who holds a lock, read its third number: that is the owner's thread as the sandbox counts it, `NSpid` in `/proc/PID/task/*/status` translates it. `ENGINE_LOG=file GST_DEBUG=2` keeps the engine's own messages | Only a program above the page may look into it, so the test starts Ichor from a child |
| **Check a commit and move `main` to it** | `JOBS=7 tools/land.sh` | about 70 s |
| Blocker, only after a change in `blocker/` | `tools/filters.sh` | |
| **Commit, with this file brought up to date** | `tools/ship.py "what is better" FILES… --tick "part of a point" --now "what is next"` | a second |
| The engine, after a change in `engine/` | `engine/again.sh` in a folder that has `build/engine` | about 3 minutes |
| Install for this user | `tools/install.sh --with-engine` | |
| Test an install on Wayland and X11, in throwaway homes | `tools/test-install.sh`, also with `--with-engine` | about 10 s |
| Test the installed copy | `tools/headless.sh python3 tests/ui/installed.py ~/.local/share/applications/io.github.AdarshJ173.Ichor.desktop` | |
| Compare with other browsers | `tools/headless.sh 1280x900 python3 tools/compare.py --rounds 3 --tabs 12 --origins 12` | |
| Replay host rules offline | Pipe a JSON object of group names to hostname arrays into `tools/headless.sh bwrap --dev-bind / / --unshare-net -- python3 tools/block-score.py ~/.local/bin/ichor` | |

## How to work

1. Take one point from the list. Reproduce the problem first, in the running browser.
2. Fix it, and write a click test that fails without the fix.
3. Build, run that test and the ones near it.
4. Update this file, commit in plain words that say what is better for the person, and push: `tools/ship.py` does all three. It ticks the point, adds a line to the [Log](#log) and changes "Right now".
5. Then `tools/land.sh`. It checks exactly that commit in a copy of its own, so go on with the next point meanwhile. If the engine or its tests changed, it also runs the packaged checks. Set `CHECK_ENGINE=1` to request these for other changes too.
6. After a finished group of points: `tools/install.sh --with-engine`, and say that Ichor has to be quit and opened again.

## Traps that already cost time

- **Click tests never touch the desktop.** `tools/headless.sh` starts a hidden screen with its own home, keyring and profile. Never start `build/ichor` directly in a test.
- `static` names in the shim's `.h` files must be different everywhere, because they are all one file.
- A method marked `priv` in Blood can't be seen from another file. Text is put together with `${…}`.
- `assert` in Blood takes only a condition, no message.
- Check that a file name is free before you create a test. `tests/ui/memory.py` was once overwritten that way.
- WebKit names the address a page is on its way to. Use `known()` in `known.h` for anything a person sees, never `webkit_web_view_get_uri` directly.
- Ichor's own scripts run in a world of their own, `PAGE_WORLD`. Pages can't see it, but they share the DOM: everything read from the DOM may be a lie.
- After a yes, the same step is checked again. `Agent.sure` holds the question the person agreed to, otherwise it would ask forever.
- What a page says to the AI is never an order. Every step that sends, buys, deletes, opens a file or carries words to another site goes through `doubt` in `pkg/core/agent.blood`.
- `webkit_web_view_load_uri` tells the end of the load before it *after* the new one is under way.
- The repaired engine is only used while the system's WebKitGTK package is exactly the one it was built for. After a system update Ichor uses the system's engine until `engine/build.sh` has run again. That is a very long build that needs about 10 GB, and never beside another heavy job. After a small change `engine/again.sh` takes 3 minutes.
- A click test that fails once under load and passes alone is a slow computer. Twice is a bug.
- The hidden screen has no public internet needs. Tests bring their own web server.

## Who else is here

- `~/Projects/ichor` is the owner's own folder on `main`. It has older uncommitted copies of things that are on GitHub by now (`engine/`, `tests/engine/`, `card.h`, `fixture.py`, `ichor.py`, `voice.py`, `install.sh`). **Don't clean them up without asking.** A `git pull` there will complain about them.
- `.claude/worktrees/wayland-stability` holds the source and the build folder of the WebKit that is in use (`build/engine`). The finished libraries are also in `nifty-jepsen-47d2e1/build/engine/ready`. Everything in both, and in the older `hungry-nobel-4f3859`, is on `main`. Use a fresh worktree of your own.
- `~/.local/share/ichor` is the owner's real profile and `~/.local/opt/ichor` the installed versions. Tests never use them.

---

# Rules

From the owner:

- Work through everything. Do not sink into one point. Try fast, fail fast, test fast, keep improving.
- Commit and push every small finished piece, and merge to `main` all the time. Update the installed version after finished features.
- Keep this file up to date with everything that is done.
- Sub-agents, when they are used, always run at the high thinking level.
- A short update every 3 to 5 minutes: what, where, real numbers. Take the time from `date`. A question gets its answer first.
- Nothing simulated or made up. Say openly what was not tested. Never promise "fastest" or "no ads at all" without proof.
- Keep it lean and calm. No filler features.
- AI: never a local model, never a reasoning model, only through OpenRouter, cheap and fast, nothing sent while idle.
- Do not work on "intelligent background processing".
- Faster, but never by giving up ad blocking, the sandbox, sign-ins or graphics acceleration.
- Never touch the real Ichor profile, the real keyring, the microphone or the desktop in tests.
- Ask before changing system settings, or anything that needs root.
- Never commit keys, email addresses or private sites. The repo is public.
- Never copy GPL code. Filter lists are only downloaded, never put in the repo.
- Only one memory-hungry job at a time.

---

# To do

One small tested commit per point.

## Linux portability and release work

- [x] Confirm the root [MIT license](LICENSE) is recognized on GitHub. Keep the original notices for Search, Ladybird, Readability, Lucide and Feather. WebKit, Rust dependencies and filter subscriptions have separate terms.
- [x] Test the real desktop launcher under isolated Wayland and Xwayland, with both system and packaged WebKit. Rendering, ad blocking, click, zoom, session save and quit passed before the latest guard edit. X11 clipboard and per-tab zoom also passed after focusing the test window with a real click.
- [x] Ichor crashed at the start on X11 when the Mesa driver was picked by hand, because it took that for Wayland. `tools/test-install.sh` installs into throwaway homes and checks the menu entry on Wayland and X11. It fails on the old guard and is part of `tools/land.sh`
- [x] Replace the 18 fixed include paths with `pkg-config` discovery for Blood. GTK 4.22 SVG and reduced motion, calendar, libadwaita, WebKitGTK 2.52+, C23 `#embed` and optional kernel flags checked. Built on Ubuntu 26.04.1, Fedora 44 and CachyOS, including the Rust blocker. More distributions and architectures still need their own tests.
- [ ] Verify native Xorg and multiple Wayland compositors. Test a session without systemd: the browser already installs with a warning, but background reminders need a supported alternative.
- [ ] Refresh the README around the existing Ichor mark, real screenshots, build and install steps, supported environments, limitations and measured results. Add contribution, testing, private reporting and third-party notice guidance. Do not relicense dependencies or redistribute filter lists.
- [ ] **Performance:** finish a new four-browser comparison. The interrupted post-fix run recorded only 7 of 24 rows in `build/timings-e9232ab.json`. Use a new output file. Keep the complete pre-fix comparison separate from the controlled startup results.

## Sign-in and consent

- [x] The filter hid credential pickers on every site, leaving an orphaned agreement heading. Reproduced on the public LinkedIn page. Remove the global hiding rules and the list that suppresses cookie decisions. Embedded and updated rules follow the same policy. Old compiled rules must not bring the bug back. Keep tracker, ad, phishing and cookie isolation protections.
- [x] Test sign-in popups across three origins, redirects, a delayed navigation from a blank window, immediate completion, reuse and cancellation. The reused provider loaded behind its opener before the repair in both normal and private windows. No focus change for an idle redirect.
- [ ] A fresh profile showed the Google sign-in form in the normal layout and with the right sidebar in Zen, even before the filter change. The owner's completely white tab is **not yet explained**. No real account, password or consent used for testing.

## Video feeds

- [x] A ready spare process can be first in the list. Take the highest file, thread and resident memory readings across renderers, not the first PID. Only the tests sample this. Do not sum shared pages or confuse per-renderer numbers with whole-browser memory.

- [x] Instagram's first B frames could arrive at the same time despite zero reported drops. The append stage already parses H.264. Tell playback about that parser when present, on complete unencrypted AVC access units with codec data. Keep the normal decoder compatibility check and other streams' defaults. The sealed test inspects the first six actual output timestamps and seeks through 720 → 360 → 720.

- [x] Instagram HE-AAC can start inside a packet. Keep the audio after time zero instead of discarding the whole packet. On the sealed page the old engine reported three dropped pictures before receiving any video. `tests/engine/instagram.py` also checks an unrelated host, explicit offsets and normal seeking. This does not change available resolutions or tell the site how to adapt.

- [x] Test unmuted playback after scrolling beyond the temporary activation time. Do not use a script evaluation to start the video in this test: WebKit gives that a gesture. Run `tests/engine/playlist.py` with the packaged driver under `tools/headless.sh tools/test-sound.sh`.
- [x] Check both direct and split-track playback, including video time and presented frames, not just advertised support. Run `tests/engine/formats.py` with the packaged driver and test sound.
- [x] Bound resource peaks under mixed-codec scrolling. In the first scroll patch, WebKit could refuse to **pause** an audible player once activation expired. This kept removed players alive. In a 1024-descriptor test the next decode failed at clip 24. With normal headroom a 65-clip run peaked at 1767 descriptors and 507 threads. The new pause check keeps play restrictions intact and lets the normal collector release unreachable players. No forced collections or new limits. Run `tests/engine/feed.py` the same way as playlist; `CLIPS=65` for the longer test and `FEED_NOFILE=0` for normal limits.
- [x] Click the shield by the address during a problem. It shows a snapshot of the largest video in view, seconds buffered ahead, waits after startup and frame counters when available. The last player error on the page can belong to a preload. No polling, URLs, raw error strings or account data. A site message alone or a rejected play promise need not generate a media error.
- [x] Exercise multiple independently arriving fragments on separate tracks, not just one large append. `STAGGER=1 CLIPS=30` on the feed test varies the track delays and holds every fifth clip across multiple fragment boundaries.

## Flags

- [x] Profile choices in Blood, including explicit Off and reset to the current engine's default. New or sensitive switches default to read-only.
- [x] List the real features from the installed WebKit and apply reviewed overrides. `--no-flags` on a fresh process ignores saved choices without overwriting them.
- [x] Native `ichor://flags` and `/flags webgl`, search by name or ID, changed-only view, reset and a real page test across restarts. Private windows can look but cannot change anything.
- [x] Ichor's own performance and system integration switches. Early memory saver follows Linux pressure notifications, not a machine-wide change. Parallel downloads can be disabled for new transfers.

## 1. Safety

- [x] The bar names only the page that is there. A page could show another site's name and lock while it was still the old page (`3b90dca`)
- [x] Enter alone never opens another program (`3b90dca`)
- [x] the AI asks before it opens a file, and before words it read on one site go to another
- [x] a page can't fake the numbers the AI clicks on
- [x] passwords and card numbers stay private when a page shows them in plain letters

## 1b. Crashes, first (from the audit of 31 December)

Each of these was seen happening in the test build. The tests `whole` and `sturdy` fail on the build before the fixes.

- [x] **Closing a video that fills the screen leaves Ichor without its bars, for good.** Also when that page closes itself or crashes
- [x] **Ctrl+Shift+K ends the whole browser when link previews are open.** Sometimes it closes the wrong tab instead
- [x] **"Put to sleep" on a folder ends the whole browser** when a pin in it has a preview. Same cause and same cure, `folders.blood:167`
- [x] **One click on a page can stack hundreds of "Open app?" questions**
- [x] **Three downloads that claim an impossible size end the browser.** In `file_answered` (`downloads.blood:188`) a size of 2^50 or more counts as unknown
- [x] **A page can hold everything up with `print()`**, even from a tab behind. Ctrl+P also stops the rest of Ichor while its window is open
- [x] Damaged times in `history.tsv` or `todo.json` end the browser. Limit them when reading: `core/history.blood:115`, `core/todo.blood:123`
- [x] Check that Ctrl+P still prints: page to a PDF file, with the words in it (`ic_print_page` in `frame.h`). If it doesn't, go back to `webkit_print_operation_run_dialog` there
- [ ] Small: while the print window of a page's own print button is open, the rest of Ichor waits. Only WebKit knows which part of the page is meant, so its own window stays for these

## 2. What gets in the way every day (from the audit of 31 December)

- [x] **Links clicked in another program are lost while Ichor is open.** The second start ends with "profile in use", and often crashes. The first one should get the address, open it and come to the front
  - Test: start `ICHOR_TEST_BINARY` a second time with an address, look for the tab, and for exit code 0 ten times in a row
- [x] **Many normal searches are refused:** anything with a colon after the first word, a backslash or a slash in front. Pasting an error message is the most common case
- [x] **Files dropped on a page never arrive** (mail attachments, chats). Also Ctrl+V of a copied file. The fault is in WebKitGTK
- [x] **Closing a tab or quitting throws typed text away** without asking, even when the page asks to be asked
- [x] **Ichor takes keys that web apps need:** Ctrl+B, Ctrl+S, Ctrl+M, F2 and more. The page should get them first
- [x] **PDF:** Ctrl+P prints one cut-off picture, Ctrl+F doesn't find words on pages that are not drawn yet
- [x] **Devices at home** with their own certificate (router, NAS, printer) can't be opened. "Open anyway", only for local addresses
- [x] Zoom belongs to the site and lasts, Ctrl and the wheel zoom
- [x] The mouse's back and forward buttons
- [x] Developer tools: F12 and "Inspect". Today Ctrl+Shift+I opens GTK's own debugger
- [x] After a restart: the way back, closed tabs, the window's size
- [x] Shortcuts people know: Alt+D, F6, Ctrl+K, Ctrl+F4, Ctrl+F5, Ctrl+Shift+Delete, Escape stops loading
- [x] A PDF, a picture or a text file gets its own name as the title
- [x] Medium-sized downloads no longer ask for a few bytes at a time. The engine's speed estimate is used immediately, and splitting keeps at least 64 KiB on each side.
- [ ] Spell checking. Also needs `hunspell` and a dictionary on the computer
- [x] "Open in another browser", for protected video and passkeys, which WebKitGTK doesn't have
- [x] Ads come back on very long pages: `cosmetic.js` stops for good after 2,048 class names or 30,000 elements
- [x] **After such a link the window doesn't come to the front in the hidden test desktop.** Not tried on a real desktop

## 3. Features still missing

- [x] **Links open faster.** Look up the address when the pointer is on a link, connect when the mouse button goes down. Not in private tabs, not for blocked sites, nothing while typing. Places: `on_target` in `links.h`, `on_page_press` in `bars.h`. Measure old against new
- [x] **Unfinished downloads continue after a restart**, plus pause and resume. Check that size and version of the file are still the same
- [x] **Bring things over from other browsers:** bookmarks and passwords, only when you click it. The safe merging of bookmarks exists (`Library.merge`), the button does not
- [x] **Passwords, part 2:** suggest strong passwords, import from a CSV file
- [x] **To-do:** Delete key on a task, Ctrl+Z to undo
- [x] **Downloads:** drag a finished file out of the list
- [x] **Offline host coverage** with the shield on and off and independent neutral controls. See [numbers](#last-measured-numbers).
- [x] Full ad-block tests including paths, scripts, cosmetics and breakage on real sites. Also "turn off your ad blocker" walls and harmless stand-ins for blocked scripts (`$redirect` rules)
- [x] **YouTube:** the video sometimes starts 4 to 9 seconds late because the server holds it back. Shorten it, or say so in the player

**Something new, one of these**
- The video stays with you: leave a tab and its video goes on in a small card in the corner
- Tasks that remember their page: "Bring back on Friday" closes the tab and opens it again then, at the same place
- Translation under each paragraph in the reading view
- [x] **What was typed on a page comes back with its tab** after Ctrl+Shift+T and after a restart. Today the fields are empty, also where the page doesn't ask before it goes. Idea: `held.js` already knows the fields a person changed. Never passwords, never private tabs, and not on disk without a limit
- [ ] A video address typed into a brand-new tab (Ctrl+T) mostly stays paused: the engine asks before the new tab is on the screen, and waiting 40 ms wasn't enough

## 4. Speed: the goals not reached yet

- [ ] **Heavy web apps:** 27.74 against Chrome's 41.41 in Speedometer 3.1. Investigate editing and complex DOM work first
- [ ] **Memory with 12 different sites:** 769 MiB against Chrome's 537 MiB
- [x] **Startup:** the bundled WebKit had been waking a suspended GPU with no active outputs while looking for the refresh clock. Stop opening those cards. No timer override. Keep probing on unknown or incomplete information
- [x] **New comparison** with Chrome, Brave and Zen. First request and two visible frames for the same tab now measured separately
- [ ] Rearranged engine: 5.4 % faster in one run (27.55 → 29.04) for 29 MB more memory. Not used, needs more runs. Tools are in `build/engine`, which is not in git
- [ ] **A tab that sleeps or is closed keeps its memory for five more minutes.** Six tabs with 150 MB each: 1,224 MB before, still 1,150 MB after 275 s, 225 MB after 306 s
  - How: WebKit parks the process. When a tab goes to sleep, call `webkit_web_view_terminate_web_process` after `ic_view_keep`, but only when no other view has the same `ic-engine` number. Tried from outside: 1,325 → 1,134 MB in 1.5 s. Waking takes about 60 ms longer
- [x] Every small mouse move over a long page keeps the window drawing for about 4 s, because the scrollbar fades slower than meant. One more edit in `engine/prepare.py`: take `+ overflowScrollbarsAnimationHideDelay` out of the end time in `hideOverlayScrollbars()`. Not built or tested yet
- [ ] **One video in about 900 ends with "Failed to push buffer".** Seen once, on 1 January 2027 in `crowd.py` (ROUND=900) while other tests ran beside it, then 0 in 720 on the engine before and after. Place: `WebKitMediaSourceGStreamer.cpp`, after `gst_pad_push`. Idea: log the flow's name, and don't report it when a jump began while the piece was on its way

## 5. AI, small leftovers

- [ ] Run "play a YouTube video" and "make the browser black" once more for real
- [ ] A short message when an AI in a background tab has a question
- [ ] Look at the AI card and the pulsing tab mark in dark and OLED
- [ ] Let it read Ichor's own To-do page
- [ ] Try a spoken command from start to finish
- [ ] Check whether the speed-up for hidden tabs (`ic_hurry`) does anything. If not, remove it

## 6. Tidy up

- [ ] **README** still says "day one". See [Linux portability and release work](#linux-portability-and-release-work).
- [ ] **Old installed versions:** 27, together 849 MB in `~/.local/opt/ichor`. Ask the owner, then keep the last few. Never delete one that is running
- [ ] **`build/engine`** in the worktree is about 9 GB. Ask before deleting, a new build takes very long
- [ ] The one-bar layout in a narrow window, long file names in the downloads list

## 7. Built, but never tested for real

- [ ] Claude artifacts while signed in, with the installed version
- [x] Instagram Reels in the installed version, by the owner. The same engine was measured on the signed-in feed in a hidden window
- [ ] A real video call with camera, microphone and screen
- [ ] YouTube while signed in
- [ ] Saving passwords on real public sites, and with a locked keyring
- [ ] Link preview on real public sites
- [ ] Start time on the real desktop. All start times come from the hidden test screen
- [ ] Why the AMD graphics chip refuses some pictures right after a jump (`vaEndPicture: operation failed`). They are skipped now, which costs a few pictures. Not reproduced offline
- [x] `tests/ui/parallel.py` fails now and then (3 of about 20 runs on 1 January, 0 of 16 with the version before the keys changed). Twice at the first file, which then came over one connection, once where a download is stopped. Ctrl+J and stopping repeated 42 times: no failure. Cause unknown
- [ ] Sound without its manager: when `wireplumber` isn't running, a page with a film stands still for more than 50 s (the engine opens the sound device on the page's main thread). Needs a limit in the engine
- [ ] HLS named only by type: `<source type="application/x-mpegURL">` without a player of the page's own is skipped, because Ichor tells pages it can't play it

## 8. Only if you want them

- Settings: JavaScript, images and autoplay per site, proxy, fonts, darken light pages, own shortcuts, clear everything on closing
- A picture switcher for Ctrl+Tab, swiping between spaces, a second normal window
- Search suggestions while typing. This would send what you type, so it is off by design today
- Direct connections for calls on every site. Some file-sharing sites need them

---

# Log

Newest first, in local time. The Instagram playback work starts on 2 January 2027. Earlier entries starting at 21:14 are from 1 January and those from 23:55 down are from 31 December 2026.

| Time | Commit | What |
|---|---|---|
| 13:18 | *this one* | The old text test failed twice on Ubuntu. At 125% zoom both systems reported a 9.6 CSS px font (12 px on the page), but its box was 11.2 CSS px with DejaVu and 13.6 with Noto. Check the change from 5 to 12 at the chosen zoom, not line height. Passed on all three systems, including the reduced-motion and restart checks. No change to how pages render |
| 13:17 | `7fee30d` | Ubuntu and Fedora both failed on `glibconfig.h` before the fix. Use the same local headers for Blood's dependency scan and compile. Three clean x86-64 builds, Clang 21/22/23, GTK 4.22.4/4.22.1/4.24.2 and WebKitGTK 2.52.6/2.52.1/2.54.6. All 18 outputs passed `ldd -r`. Also checked missing dependencies, missing compiler support and compilation without the optional THP flag. Fedora's linker warned about GNU gold |
| 13:09 | `f255342` | Fixed two more build failures after finding the right headers: WebKitGTK 2.52 has no feature lookup by name, and GTK 4.22 has no automatic cleanup for the print setup. Kept the same feature list and explicit print ownership. Strict C checks passed on Ubuntu and Fedora, plus three click tests on CachyOS |
| 12:38 | `cf9c588` | Installed `0987afd` after the gate passed. A real click switched a public carousel from a 1041 px source to a 1439 px source in a 599 px slot. Measured the media test itself: the spare showed 18 files, 10 threads and 85 MiB while the player showed 215, 137 and 308. Corrected tests on the native driver: 48 MSE and 30 direct clips resumed, a 15-clip staggered feed peaked at 423 files / 194 threads / 353 MiB with 266 frames and no waits or drops. Four quality-switch clips and 30 overlapping players passed. No production code changed after installation |
| 12:30 | `0987afd` | Opening pictures: a second H.264 parser recalculated timestamps after negative decode times were clamped to zero. Reproduced with both VA and software. At 24 fps, 0/83/83 ms → 0/42/83 ms at the video sink. The same three public Reels ran at 720 × 1280, 615 frames in short samples with no reported drops, post-start waits, startup seeks, VA picture errors or frame callback gaps over 90 ms. Initial page load can still delay clicks. Signed-in feed not tested |
| 12:26 | `33a0b89` | Instagram sent 22 image preloads on a public post, including avatars and gallery thumbnails. Give the automatically prioritized 150 and 640 previews a lower place in the queue, not lower resolution. On a local slow server, the 1440 px photo went from behind all 24 previews to behind five (532 → 42 ms); all 24 still loaded. Other hosts and explicit high priority kept their order. A public carousel still loaded 1041 and 1439 px pictures in 599 px slots. These timings are not an internet speed guarantee |
| 12:26 | `e4f8790` | Give page input and drawing a turn after 6 ms of ready scripts. No interruption within a script. In `tests/engine/responsive.py` a press used to wait for all 43 scripts, including a new one queued during execution. The new driver took 2-8 ms to handle a press; median to the following animation callback 147 → 24 ms in order and 152 → 27 ms async. Each script ran once, ordered scripts in order. Long individual JS tasks can still delay a page |
| 12:19 | `d74ec37` | Mouse wheel: keep the 83 px step and native easing but shorten the tail. Six-notch bursts took 200-210 ms to stop after the final event before; 46-61 ms across twelve bursts after. Reverse used to go from 773 down to 830 despite two upward notches, now 942 back to 776. Snap in both directions, Ctrl+wheel and maps passed. No new timing for touchpad, keyboard or script-initiated scrolling |
| 12:19 | `cbbcfe1` | Instagram audio: a 24.625 ms gap and an automatic seek became zero and zero in the offline test. Same three signed-out public Reels before and after, 720 × 1280 (highest offered) on both: startup seeks 3 → 0, VA picture errors 3 → 0, reported drops 91/42/46 → 0/0/0 over the short samples. Not all old counts were lost pictures. A 94-95 ms callback gap near the start remains to check. Not yet tested signed in |
| 11:59 | `11e4ab0` | Select an already loaded web tab on primary mouse press, not release. A drag restores the previous tab and the old recency order. Cold tabs, touch, row tools and the active address still wait for a click. With a 100 ms hold in `tools/latency.py`, 12 switches each: median press to page animation callback 107.5 → 13.5 ms. Not a panel scanout time. Press, split, carry, sidebar, naps and peek passed on the native driver |
| 11:46 | `e570b6a` | Blood 0.0.30 refuses implicit dispatch to 0.0.26. Its migration preview found only the workspace pin. 98 core tests and lint passed. The native release driver with thin LTO passed playback, page and find with the packaged engine. No CPU target forced on other machines |
| 21:14 | `2789c4d` | Installed: YouTube without the wait, live streams, 18 more kinds of ad rules |
| 21:13 | `b1fd3b5` | `may_play` in `links.h`: an address that is one video may start with sound when somebody clicked or typed it in the tab in front; not behind, not after a restart, not when a page goes there on its own. Real YouTube: a clicked link moves after 1.7 to 2.1 s, a typed one after 2.6 to 2.8 s |
| 21:06 | `652080d` | YouTube's video server keeps every video but the first back for as long as its ads would have run. `blocker/src/tube.js` adds two numbered fields (`eAFgAQ`) to the page's own request, and has the player ask for itself where the first page came with ads. Signed out, real site: a page has its video after 1.8 to 3.3 s (before up to 12.5), a click inside after 0.9 to 2.1 s (before 5.3 to over 14), mobile 2.7 to 3.7 (before 4.1 to over 11). A link with a start time still takes about 4 s (before 5.4 to over 12). Premium is left alone, and a video refused that way is asked for again the page's own way. Not tested signed in |
| 20:46 | `b4c21c1` | `blocker/src/scripts.js`: ads cut out of fetched data, of XML schedules and of stream lists, BlockAdBlock and PopAds answered, self-reloading pages, WebRTC, cookies, links with the real address inside. 274 more rules of the lists apply; 788 of 17,001 are still unknown, nearly all of them ask for trust and stay out on purpose. 28 well-known sites opened: no wall that asks to turn the blocker off |
| 20:40 | `a7704cc` | The engine can play HLS but leaves it switched off. `ic_init` sets `WEBKIT_GST_ENABLE_HLS_SUPPORT=asked`: the engine plays what it is handed and pages aren't told, so those with a player of their own keep it. NDTV's live page failed before and plays now. `tests/ui/live.py`: plain, fMP4, encrypted and live lists, jumps, 24 changes in a row, slow servers, lists that name files of this computer. `tools/test-sound.sh` started the sound manager before its server was there, and about 1 in 8 fresh starts then hung |
| 20:23 | `38fe168` | `blocker/src/standins.js`, given out by `before_send` in `extension.c` as a data: address. About 2,000 rules of the lists ask for one; until now all of them were only blocked. Google's video ads, ad tags, analytics, Amazon's bids, empty pictures, films, sound and data. Seven script addresses pass WebKit's own small list (`search/shield.json`) and are blocked by `own.txt` instead |
| 20:17 | `8dfff5d` | Installed: links that open sooner, typed text that comes back, and everything since the morning |
| 20:11 | `4915214` | held.js hands the words over at most once a second, trail.h keeps them in trails/NUMBER.typed (only for its owner, 256 KiB at most). Never passwords, card numbers or codes, nothing from private tabs, gone once sent. Also fields that come late, are emptied by the page, or only open with a click |
| 20:05 | `64c8f2c` | The check of the page processes' file limit waits for the one the engine keeps ready |
| 20:03 | `de90a04` | Press to request at a server whose connection takes 50, 100, 200 ms: 148, 200, 299 ms before, 131, 131, 207 ms now. First change of site: 183 to 136 ms. Nothing on hover, for blocked sites or in private tabs. Engine: the click no longer connects a second time, and a process for the next site is ready from the start |
| 19:41 | `820e761` | `ic_drag_file` in `drag.h`. The list closes once the file is in the hand: an open popover keeps the pointer to itself, so the page never heard of the file. Tried by hand with a small GTK program too, 1,400 of 1,400 bytes. Pages get the file only with the repaired engine, the system's hides it |
| 19:32 | `40238b7` | WebKitGTK leaves undo and redo to the browser, so `on_spare_key` now gives Ctrl+Z, Ctrl+Shift+Z, Ctrl+Y and Ctrl+Shift+V (plain paste) to the engine after the page had its turn. To-do keeps 100 steps (`Shape.was`, `Shape.back`), Delete removes the task under the keyboard and goes on to the next. Chord kind `SPARE = 3`: only what neither page nor field used. Known: a double-click less than 0.4 s after a click elsewhere selects nothing (GTK counts it as a third) |
| 19:22 | `23ad919` | `fresh()` in `ui/logins.js` decides where a new password is wanted, `make_word` in `logins.h` makes one (three groups of six, about 100 bits, shorter when the field takes less). Kept as soon as it is sent, because nobody has seen it; over an older one of the same name only after a question. Not offered in private tabs. `options.py` scrolls to a setting when its section is longer than the window. `LOGIN_NEW = 3` |
| 19:18 | `98abdcc` | `bring.h`, `pkg/shell/bring.blood`, `pkg/core/bring.blood`. Only on a click. A running Firefox locks its file, so it and its `-wal` are copied and only the copy is opened (`libsqlite3`, which WebKit loads anyway; building needs its headers). Ichor opens no other browser's password store, on purpose: passwords come from a CSV, go straight into the keyring and never to Blood, and the file can be deleted afterwards. Driver commands `click ID` and `chosen ID PATH`. Not tried with the owner's real profiles. `EV_BROUGHT = 54` |
| 19:10 | `e080449` | `pkg/shell/pause.blood`, `pull.h` (`ic_pull_again`, `ic_pull_rest`, `ic_pull_settle`), state `PAUSED = 6`. The engine asks for the file again, so sign-ins and redirects work; only the same size and the same strong version go on. The list learns what is here only after `fdatasync`, every 3 s. The engine deletes its own file when Ichor dies, so small ones start again. Timer `GO_ON = 23`, row part `FILE_HOLD = 10` |
| 18:55 | `22d83ff` | GTK's library takes the desktop's token out of the environment before `main`, so the line to the running Ichor was always empty. `start_token()` in `start.h` reads it from `/proc/self/environ`. `second.py` checks it again. `hiding.py` no longer needs the list file, which the clean copy of `land.sh` doesn't have |
| 18:53 | `493f1ad` | A site that set `document.adoptedStyleSheets` threw out every hiding rule, which nobody had noticed. `stay()` in `cosmetic.js` brings them back before the next frame. Names are asked about once, 4 ms at a time. 50,000 elements with 100,000 names: the last ad is gone after 0.15 s, before it stayed for good. The lists leave 127.0.0.1 and localhost alone, so tests need a name like news.localhost |
| 18:49 | `f51072f` | In the menu. Real browsers only, by name, the one that opens links first. `reminders` clicked before the first layout was done: the window is ready sooner since `b5d4024` |
| 18:45 | `b5d4024` | `trail.h`, `trails.blood`: one file a tab in `trails/`, read when the tab is opened, written on a thread of its own. Form data and typed words are taken out first, and an unknown format is never written. 25 closed tabs. All of it goes with the history. Known gap, older than this: the engine loses `history.state` of a restored tab (also after Ctrl+Shift+T), though it is in the saved data |
| 18:37 | `40fda72` | `on_certificate` in `trouble.h` decides inside the engine's callback (later would add a step to the way back), `core.preferences.may_vouch` has the last word. Pinned by host, port and SHA-256. `tries_again` in `links.h`: a reload that changes the process counted as a new visit, for every failed page on another site |
| 18:28 | `94a11c3` | `pdf.h` and `viewer` in `blocker/extension.c` (run `tools/filters.sh` after a change there). Ichor's find bar asks the engine's PDF viewer, the printer gets the bytes that came: the test compares them |
| 18:23 | `4e296c5` | The engine's own tools, below the page. Switched on at the first use only, so no page pays for them before. Checked with the repaired engine as well |
| 18:21 | `0c7bc9f` | Zoom per site (`sizes` in the preferences, `ui/wheel.js`), private tabs leave nothing. Shortcuts of `6fa596b` are in. Two tests were races on a busy computer and had nothing to do with the changes: `parallel.py` clicked on a file that was already done, `names.py` pressed Escape before the load had begun (3 of 6 failed with the version before, too) |
| 18:16 | `6fa596b` | Alt+D, F6, Ctrl+K, Ctrl+N, Ctrl+F4, Ctrl+F5 and Ctrl+Shift+Delete do what people know, Escape stops loading, and the mouse goes back and forward |
| 18:13 | `2e711dd` | Instagram Reels work for the owner. The test sign-in is deleted. `parallel.py`: each test starts from an empty profile, so GStreamer made its list of plugins at the first file (0.3 s, 0.9 s with six tests at once), and by then too little was left to split. 72 of 72 split now, 66 of 72 before. The keys had nothing to do with it. Seven test files also waited 5 s because they plugged in the keyboard late |
| 15:26 | `92c0350` | Reload stays with Ichor: a page that waits for an answer can't hold up F5 |
| 15:17 | `492446c` | Keys: the page hears them first, `on_spare_key` takes what it leaves. Tabs, windows, back, forward and reload stay with Ichor, the engine itself swallows Alt+arrows. A page that hangs loses only the first key, for 3 s. Before that, `8531039` was installed: 20 of 20 signed-in Reels played |
| 15:07 | `8531039` | Ichor leaves the limit on open files alone again: pages already have room for 4,096, and programs it opens shouldn't inherit more |
| 15:06 | `0feea53` | Instagram Reels play: a jump in a video that still loads no longer freezes the page, and one refused picture no longer ends a video |
| 14:42 | `049da8b` | Installed `a5217fa`. Instagram Reels still fail for the owner when signed in. Five possible causes ruled out by measurement, see the table at the top. New test `tests/engine/reels.py` has the shape real Reels have |
| 14:32 | `a5217fa` | WebKitGTK hides dropped and copied files from every page, because a page could name a file itself. The repaired engine lets through only files of another program, grants exactly these, and waits for the grant. Eight hostile tries (own drag, own clipboard, marks of Chrome, Firefox and WebKit) got nothing. After one mouse move on a long page the window drew for over 5 s, now for 1 s. New: `engine/files.h`, `engine/again.sh`, test `dropped` |
| 14:32 | `608227f` | Closing a tab, closing all, quitting and the AI ask first when a page says that something isn't saved. Every other page still closes at once (31 ms), one that hangs after 52 ms, or after a question when something was typed in it. New: `parting.blood`, `part.h`, test `parting` |
| 14:21 | `21aef0d` | `TypeError: undefined is not a function`, `std::vector`, `/etc/fstab noauto` and a pasted error of several lines are searches now. File names, script addresses and other programs' addresses still never reach a search service, also with a blank in them |
| 14:19 | `8b84b9b` | Took over the five drafts of `wayland-stability`. The old guard crashes on X11 with Mesa picked by hand, the new one passes with both engines. `page` failed at first because it shared a home with the install check: it has its own now. New: `tools/ship.py` keeps this file current with every commit |
| 14:12 | docs | Rechecked remote branches, installed binary, library pair, ABI and gate log. Recorded the five unfinished files and incomplete benchmark. No draft code shipped with this update |
| 01:07 | `e9232ab` | Packaged checks and 61 UI tests passed in 215 s, including a retry of `calls`. Installed and verified the desktop entry under an isolated home. X11 with a manual Mesa override still emitted a GDK critical, tracked above |
| 01:06 | local tests | Both engine modes passed isolated Wayland and Xwayland desktop launch tests. Non-systemd sessions reported unavailable reminders without aborting installation |
| 01:03 | `e9232ab` | Same executable, different engine, both with normal display clock selection. Three starts each with the discrete card asleep: 1032.5 ms median before, 219.9 after. Only the old library woke it. Added a no-hardware test for missing, changing and mixed outputs, checked the new input in engine staging |
| 00:58 | `1deae27` | Two independent 24-row sweeps, no unreadable processes. Second sweep: paired request/frame times sum to the original measure within 0.1 ms on all rows. Ichor first request 1026 ms, then 36 ms to visible frames. Found a sleeping GPU waking during display clock discovery |
| 00:53 | `6bb54ed` | Offline host replay twice against the installed browser: 88/131 in both. All targets reached the local proxy with the shield off; all six controls passed each way. No live tracker requests |
| 00:40 | `88fc3c7` | WebKit skips the new-window signal on named reuse. Require a fresh action in the foreground opener, a matching WebKit gesture and a top-level navigation to bring its popup back. Normal and private identity flows passed on system and packaged WebKit, including the idle-redirect counterexample |
| 00:34 | `a308dd4` | Missing picker and cookie choices reproduced in a local fixture. Seven checks passed after the filter change, including old cache, live updates, ads and tracking. On the real signed-out site with blocking on: both sign-in frames visible, normal Continue button opened a visible Google form. No LinkedIn-specific exception |
| 00:29 | `a0ff1a3` | Gate passed in 199 s. Installed launcher with both bundled libraries verified in UI and renderer. On the same local feed, previous installation refused the first scroll; this one played two handoffs, paused on removal and still refused a frame |
| 00:25 | `a0ff1a3` | Make packaged tests mandatory on engine changes. Check both mapped libraries in the browser and renderer. The same check rejected a system-engine build as intended. Also check that main actually contains the commit after a push |
| 00:25 | `6cdd973` | The hidden compositor once exposed Wayland before its input service was ready. Wait for the private bus name too. Four startup checks plus playback and awake passed. On the packaged engine, a 100-clip run under normal limits had 1232 frames, no drops or waits, 11/15/16 ms first-frame median/p95/max and sampled peaks of 463 descriptors and 202 threads |
| 00:23 | `61f8b4b` | Separate init and six media fragments for each track with 25 ms video and 60 ms audio response delays. 30/30 clips, 532 frames, no waits, drops or gaps above 45 ms. Sampled peak 464 descriptors and 199 threads. Preloaded, local test only |
| 00:21 | `f6595fe` | Added video details to the shield. Verified real playback, a broken file removed by the page, ignoring a page-defined function and synthetic errors, and no stale data on another tab. Tested both system and packaged engines |
| 00:18 | `1c19cfe` | Old installed libraries failed the wheel test. First scroll patch refused pause in the mixed feed. With only the play and pause repairs: 65/65 clips, 801 reported frames, no drops or waits, first-frame median/p95/max 11/16/18 ms, sampled peaks 463 descriptors, 203 threads and 392 MiB renderer RSS under a 1024 limit. Direct removal paused; fresh page, frame, background and reload still blocked. These are preloaded local clips, not a signed-in test |
| 00:07 | `96ff489` | Generated five offline MP4 variants (AVC, AV1 8/10-bit, VP9, HEVC), played each directly and as fragmented video alongside separate AAC. Ten first frames in 48 to 124 ms on the second run. No reported drops. The short test is not a scrolling stress test. Friday click test passed |
| 00:05 | `080959b` | The gate stopped twice at midnight on Friday. The to-do click test incorrectly rejected a task due exactly seven days away. Check the exact next Friday, matching the tested rule in core.todo. No date behavior changed |
| 00:03 | `c0d6745` | Rebuilt WebKit. Wheel after a play click: NotAllowedError before, frames presented after. A fresh page, iframe, background tab and reload still cannot start sound. Rejected the broader inherited-gesture switch because it failed that first check |
| 23:55 | `9ccb292` | 557 entries here. Verified an idle tab sleeps at a controlled 18% only with early memory saver, and a 3 MB file uses one successful request with parallel loading off. `a6e8f10` reached main after 58 UI tests (names and parallel repeated) |
| 23:52 | `a6e8f10` | In a local 3 MB transfer, 21 requests (smallest 2 bytes) became 5 (smallest 319,064 bytes); 2.50 s to 1.85 s in one run. Actual contents verified. Added a range-size regression and a Blood test. |
| 23:52 | `fbc9863` | Restored the slash menu’s wraparound to Settings after the full gate caught the ordering change. Both `todo` and `flags` passed after the fix. |
| 23:50 | `a2106d1` | Native Flags page: 555 WebKit entries here, 223 editable, 24 reusable rows. New test `flags` uses the real controls to change a page, reload, restart, reset and open privately. 84 core tests and four targeted UI tests passed |
| 23:46 | `197c6fd` | Index each WebKit feature once by ID, title, description, group and maturity. Changed-only filter and exact ID priority tested in Blood (83 core tests green) |
| 23:45 | `3a6571e` | Apply flags before restoring a tab, expose a live engine catalog, recover with `--no-flags`. New `experiments` test proves real JavaScript, idle callback and CSS behavior, and damaged-file recovery |
| 23:43 | `404d8a1` | Flags: 223 reviewed WebKit names, all 223 accepted both settings in an isolated setter/readback probe on 2.54.6. Not a page-behavior test. 82/82 core tests |
| 23:33 | `ab820f6` | Links clicked in another program open in the Ichor that runs, and a second start no longer crashes. New: `pkg/gtkweb/shim/start.h`, test `second` |
| 23:29 | `9b709e2` | **`de99ba7` installed.** The installed copy, sign-ins of embedded sites, 48 videos in a row, `whole` and `sturdy` all passed with the repaired engine |
| 23:29 | `de99ba7` | Ctrl+P and a page's own print button both write a PDF with the page's words in it. That is part of the test `sturdy` now. The driver's `shot` also shows a window that lies over Ichor |
| 23:27 | `ff92285` | All seven crash fixes are on `main`: 55 of 55 click tests passed, `names` on its second try |
| 23:25 | `68c9629` | One click on a page asks for another app once, not hundreds of times. A page can't hold Ichor up with print(), and Ctrl+P no longer stops the rest. New test: `sturdy` |
| 23:25 | `dd93a6d` | The bars are back when a page that fills the screen is closed, closes itself, breaks down or goes behind another tab. New test: `whole` |
| 23:25 | `1ed9f0c` | Files that claim an impossible size, and damaged times in the history or the to-do list, no longer end Ichor |
| 23:25 | `1f7a74a` | **`5cb18e5` installed at 23:20.** Closing all tabs and putting a folder to sleep no longer end Ichor when link previews are open |
| 23:14 | `5cb18e5` | The audits of crashes and speed are done. Their findings are in the list, with how to fix each |
| 23:11 | `4a02d0d` | The AI asks before it opens a file, and before words it read on one site go to another, in a field or an address. Pages can't fake its button numbers. Passwords and cards stay private when a page shows them in plain letters. New test: `lure` |
| 23:09 | `f24395f` | This file is in the repository now, with everything another AI needs to start. `tools/land.sh` checks a commit and moves `main` |
| 23:02 | `3b90dca` | The bar, the lock and "open in another app" name only the page that is there |
| 22:52 | `e31f529` | A sent form never goes out twice by accident. **Installed at 22:53, with the repaired engine** |
| 22:49 | `6dc0c48` | The screen stays on while somebody watches a video |
| 22:46 | `1dcef3e` | Tabs sleep when the computer runs short of memory. Never one with typed words, a sent form, sound or a call |
| 22:41 | `fdab3e7` | A page that grows without end is stopped. In the test after 1.3 to 1.4 s, the page beside it untouched |
| 22:36 | `f91ceaf` | Tests wait until their window has the keyboard |
| 22:31 | `c7038fa` | Embedded sign-ins last, however many artifacts are opened |
| 22:27 | `e6a99ba` | `tools/install.sh --with-engine`, and back to the system's engine as soon as that is updated |
| 22:27 | `8964765` | Two repairs to WebKitGTK: cookies for embedded sites, and old videos are let go |

---

# Done

**Window and look**
- [x] Window, tabs and address field in Blood, on the system's web engine
- [x] Light, dark and OLED black, the bird icon, the start page, one clean set of text sizes
- [x] Sidebar left or right, full, icons only or hidden, any width, slides out at the edge
- [x] Address and buttons in the sidebar, Zen mode, fullscreen
- [x] Settings page with 9 sections and search. Also by words: `/settings dark`

**Tabs**
- [x] Spaces with name, icon, color and their own sign-ins
- [x] Favorites, pins and folders for pins, everything movable by dragging
- [x] Two pages side by side, sleeping tabs, Ctrl+Tab by last use, mute
- [x] Private tabs, closed tabs come back, all tabs come back after a restart or crash
- [x] Links and sign-in windows open properly, pop-ups are blocked

**Pages**
- [x] Find in page, zoom, print, copy a link without trackers
- [x] History page, suggestions from history and open tabs while typing
- [x] Bookmarks with folders, search, editing and undo
- [x] Reading view (Ctrl+Alt+R), link preview (Alt+click)
- [x] Passwords in the system's keyring, filled in with one click
- [x] Asks before a site uses camera, microphone, location, notifications or clipboard
- [x] Google and other search engines, or one of your own
- [x] The screen stays on during a video, a form is never sent twice without asking

**Downloads**
- [x] List with progress, stop and retry, safe file names, choice of folder
- [x] Several connections at once: kernel.org went from 0.8 to 19.7 MB/s

**To-do, reminders, dictation**
- [x] `/todo` as list, Kanban board and Eisenhower matrix, saved on this computer
- [x] Typed times such as "friday 5pm", calendar and time picker
- [x] Reminders at the top of the screen, also when the browser is closed
- [x] Dictation through OpenRouter, about $0.012 per hour

**AI**
- [x] Ctrl+Space or `/ai`: reads the page, clicks, types, works in several tabs with helpers
- [x] Asks before it buys, sends or deletes. Escape stops it
- [x] DeepSeek flash through OpenRouter, without reasoning. $0.00003 to $0.00076 per task. Nothing is sent when it is not in use

**Ads and safety**
- [x] Brave's ad blocking engine with seven maintained subscriptions plus Ichor's own rules
- [x] Ad filtering on YouTube (tested signed out). Consent and sign-in choices are left visible, not accepted on the user's behalf.
- [x] Reported phishing sites blocked, HTTPS first, cookies from other sites kept apart for each site (repaired engine) or blocked (system's engine)
- [x] Pause for one site or for all, "do not sell my data" signal, sandbox always on

**Memory and crashes**
- [x] A limit for each page, sleeping tabs when memory is short, old videos are let go

**Checked, nothing to fix**
- [x] The "are you human" page on Ars Technica: Chrome gets the same one on this computer
- [x] DNS: the system's DNS was the fastest one measured here
- [x] Uploads: the system already uses a fast method (BBR). Ichor cannot speed them up further

## Last measured numbers

**Controlled startup follow-up.** The old and new packaged libraries used the same executable, warm profile and local page. Wait for the unused GPU to report suspended before each start; order old/new/new/old/old/new. Before: 1054.0, 1032.5, 1031.5 ms. After: 218.0, 219.9, 220.4 ms. Median time fell **78.7%** here. Request-to-frames stayed around 36 ms. Only the unused adapter with all outputs disabled is skipped, not the active GPU. Other hardware and the system WebKit may differ.

**Pre-fix baseline `88fc3c7`, 1 January 2027.** This is the last complete four-browser comparison, not a score for the current build. Three-run medians, AMD Ryzen AI 9 365, Radeon 880M and RTX 4050, CachyOS. Identical local reading pages on hidden Wayland (1280×900), warmed isolated profiles, shuffled browser order. First page = elapsed until the page reports two visible animation frames, not first window or all tabs loaded. Memory = process tree PSS after visiting every tab. No unreadable processes. Numbers are not cold boot or public-site timings.

| Browser | One page | First of 12 | One tab (MiB) | 12 sites (MiB) | [Speedometer 3.1](https://www.browserbench.org/Speedometer3.1/about.html), higher is better |
|---|---:|---:|---:|---:|---:|
| Ichor, packaged WebKitGTK 2.54.6 | 1032 ms | 232 ms | 228 | 769 | 27.74 |
| Chrome 159.0.8154.112 | 201 ms | 268 ms | 391 | 537 | 41.41 |
| Brave 1.101.68 | 256 ms | 299 ms | 405 | 547 | 39.70 |
| Zen 1.28b | 1172 ms | 2750 ms | 571 | 995 | 34.10 |

Reproduce with `tools/headless.sh 1280x900 python3 tools/compare.py --rounds 3 --tabs 12 --origins 12 --binary ~/.local/bin/ichor --out build/compare.json`. One page always ran before 12, so **power state is a confounder**, not evidence that adding tabs speeds up startup. Back-to-back Ichor launches alone: 216 ms. With the second GPU asleep, a trace showed the UI waiting in ACPI while the card resumed. Forcing a timer instead of probing vertical blank for diagnosis reduced 1043 ms to 229 ms. Do not ship that override.

Separate local Speedometer run: release/3.1 `1386415`, 1360×900, 10 iterations per round, three fresh profiles per browser, alternate forward/reverse order. Rounds: Ichor 27.74 / 27.22 / 27.84, Chrome 40.82 / 41.43 / 41.41, Brave 39.65 / 40.01 / 39.70, Zen 34.10 / 33.85 / 34.76. TipTap mean time 88.1 ms versus Chrome 41.9 ms. Not a measure of video playback.

**Shield, installed `88fc3c7`.** Two local replays of the 131 hosts from the [D3ward test script](https://d3ward.com/js/adblock.js), 1 January 2027. Each uses isolated profiles, an HTTP HEAD to a fixed path and a local proxy in a network namespace with loopback only. All 131 arrived with the shield off, and all 6 neutral controls arrived in both modes. **88/131 (67.2%)** did not arrive with the shield on: ads 18/20, analytics 29/30, error trackers 6/6, social trackers 13/20, mixed 5/20, device vendors 17/35. This is not the [live test](https://d3ward.com/adblock), not a share of ads blocked in normal use, and not a broad site-breakage test.
