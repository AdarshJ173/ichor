# Claude 2: the AI and the face

Owns `pkg/core/agent.blood`, `pkg/shell/agent.blood`, `pkg/shell/aide.blood`, `ui/agent.js`, all styles and the layout in `ui/`, the start page, the address field, the README.

**Next:** the new look.

## To do

- [x] What made AI browsers fail or work, with sources, in `research/`
- [ ] The new look: neutral, the window takes the page's colour, no picture on the start page
- [ ] One field: address, search, open tabs, and "do this for me"
- [ ] Search in everything you've read, on this computer, without AI
- [ ] Answers with the sentence they're based on, checked by Ichor
- [ ] A task that worked runs again without a model
- [ ] A record of what the agent did, and a site list for each task

## Log

| Time | Commit | What |
|---|---|---|
| 2 Jan 23:29 | *this one* | Read 91,641 comments and posts from Hacker News and Reddit, and wrote down in `research/` what follows for Ichor. Counts are rough and both places are not "most people"; that is stated there |
| 2 Jan 23:04 | `be4176e` | Several AIs can work on Ichor at once: each has its own lane file, and landing takes turns |
