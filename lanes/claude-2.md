# Claude 2: the AI and the face

Owns `pkg/core/agent.blood`, `pkg/shell/agent.blood`, `pkg/shell/aide.blood`, `ui/agent.js`, all styles and the layout in `ui/`, the start page, the address field, the README.

**Next:** Bookmarks, open tabs and settings in step, like tasks.

## To do

- [x] What made AI browsers fail or work, with sources, in `research/`
- [x] The new look: neutral, the window takes the page's colour, no picture on the start page
- [x] One field: address, search, open tabs, and "do this for me"
- [x] Search in everything you've read, on this computer, without AI
- [x] Answers with the sentence they're based on, checked by Ichor
- [x] A task that worked runs again without a model
- [x] A record of what the agent did, and a site list for each task
- [x] The assistant on this computer: schedules in plain words, a Today page, and proof of what was done
- [x] Account and encrypted sync, as a small server
- [ ] Planned tasks tried with the real model, and measured
- [x] What Ichor found is checked against the page it read, so "done" has proof
- [ ] Bookmarks, open tabs and settings in step, like tasks

## Log

| Time | Commit | What |
|---|---|---|
| 3 Jan 01:36 | *this one* | Under an answer, "3 steps" opens the record: every click by name, every text and where it went, every address, every yes. Ichor writes it, not the model. Tasks of Ichor's keep the last one. When the AI comes to mail, messages, a chat or a bank that you didn't speak of, it asks before the model sees a word of it; a task that comes back remembers your yes, and its menu takes it back. Words of letters don't go into a search either. Text that is hidden on a page (tiny, clipped, off the page, without a color) no longer gets to the model. Test: `deeds`, with a played model |
| 3 Jan 01:27 | `86e0a5b` | Off until you want it; the history page offers it while you search. A page in front for 8 seconds with something to read on it is kept, sealed with a key in the keyring. Found pages show the line with the words, and open there, highlighted. Also in the address field. Forgetting a page, a day or a site rewrites the file without it. Mail, banks, sign-ins, card fields and pages that say \"don't store\" without being public are left out, as far as Ichor can tell. No index: 78 to 98 ms through 5,000 made-up pages, 49 MB. Tried on 18 real addresses. PDFs aren't in it. Test: `reading` |
| 3 Jan 00:55 | `18d686a` | `core/habit.blood` remembers steps by what things are called. Two days have to agree: what was different on the second day, like the top story, stays with the model. Dates, titles and things that can't be told apart end the habit. The same page as last time gives "Nothing new since …", another one is read by the model once. Buying and deleting still wait for a yes. In the test: 4 questions to the model on the first two days, none on the third, 1.3 s. Played by a test, not measured with the real model |
| 3 Jan 00:37 | `8aa9cc7` | Settings, Devices: start with one computer, join with the code of 32 letters on the next. Tasks, their order, what was ticked, deleted or taken back arrive in under 3 seconds in the test. The later change wins, also when a clock is behind. Of two computers, one does a task of Ichor's. A damaged list is fetched again and deleted nowhere. Tested with a real server and keyring, against a second computer that seals with other code. Ichor has no server of its own, so for now you have to run ichor-sync yourself. Bookmarks, tabs and settings aren't in step yet. No phone version any more, decided by the owner |
| 3 Jan 00:13 | `9371ecf` | One code of 32 letters is the account and the key, without an email address. Items are sealed on the device. Of two devices that take the same task, one gets it (tried with 20 at once). Replaced versions stay for 30 days, nothing can wipe everything by accident, and a deleted account is gone from the disk too. The sealing matches NIST's and RFC 5869's examples. Landing checks it: `tests/sync.py`. Ichor doesn't talk to it yet, and it runs nowhere yet |
| 3 Jan 00:06 | `5eb366a` | `core/proof.blood`: figures of two digits or more and quotes of three words or more in an answer have to be on a page the AI or its helpers read, or in the person's words. What isn't gets named under the answer: "Not on any page it read: 4.80". No second model. It finds made-up figures and quotes, not every wrong sentence. Tests: `ai`, `jobs` |
| 3 Jan 00:03 | `ac31525` | "Every morning at 8 tell me the top story" in the AI's line, `/later`, or the droplet in the to-do list makes a task Ichor does itself. It works in a tab behind the page, writes its answer under the task and closes the tab. Buying and deleting always wait for a yes, whatever the task says. Missed while closed: done once after the next start. The person's own tasks come back too, also with the browser closed. Found on the way: what a helper was told counted as the person's words, so a helper could have sent a message without a yes. Fixed. Tests: `jobs`, `delivery`. Not tried with the real model yet |
| 2 Jan 23:48 | `e7fc388` | A sentence of three words or more, or with a question mark, can be searched for or handed to the AI. Ctrl+Enter hands over anything. "Offer the AI" in Settings, Search takes every trace of it away. The AI saw only the last 30 lines of what it did, so a longer settings list hid "Theme" from it: now it gets the list whole. Plan for the assistant, sync and the phone: `research/assistant.md`. Test: `onefield` |
| 2 Jan 23:40 | `a5f2298` | Landing no longer waits for a tidy folder |
| 2 Jan 23:39 | `3da1b8f` | The test for downloads waits until the list is on the screen |
| 2 Jan 23:38 | `d913840` | Neutral greys instead of cream, gold as the only accent, no picture, logo or name around the page. `ui/top.js` reads the colour along the page's upper edge and `dye.h` gives it to the bar, always with readable text (4.5 to 1 or more). It can be switched off in Settings, Look. One space needs no switcher. Test: `dye` |
| 2 Jan 23:29 | `d4db721` | Read 91,641 comments and posts from Hacker News and Reddit, and wrote down in `research/` what follows for Ichor. Counts are rough and both places are not "most people"; that is stated there |
| 2 Jan 23:04 | `be4176e` | Several AIs can work on Ichor at once: each has its own lane file, and landing takes turns |
