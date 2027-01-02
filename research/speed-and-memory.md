# Speed and memory

What people say, what the engine really does, and what follows for Ichor. Last looked at: 3 January 2027.
HN links are single comments on Hacker News.

## What people say

- Memory costs money again: 32 GB of DDR5 is at $375 ([HN story of 3 June 2026](https://news.ycombinator.com/item?id=48387129)). The same comment: YouTube in a Chromium browser grows to "5GB+ if the tab's open too long".
- Firefox with one Hacker News tab "uses about 1.3 GB", more than the whole desktop beside it ([14 May 2026](https://news.ycombinator.com/item?id=48133639)).
- "I think with today's RAM prices a browser that uses a lot less RAM … would be interesting for many people" ([23 Nov 2026](https://news.ycombinator.com/item?id=50616740)).
- Somebody with 370 tabs in Brave builds a browser of their own, because "each tab still takes resources when asleep" ([12 Oct 2026](https://news.ycombinator.com/item?id=50053248)).
- Sleeping tabs are praised for battery life, not only for memory ([20 Nov 2026](https://news.ycombinator.com/item?id=50570976)).
- What was praised about a small WebKit browser on the Mac after a week: cold start, and that memory "stays low even after a few days with 20+ tabs" ([18 Nov 2026](https://news.ycombinator.com/item?id=50551946)).
- WebKitGTK has a bad name: "much slower compared to more popular browser engines and is particularly bad with RAM usage" ([22 June 2026](https://news.ycombinator.com/item?id=48635004)), "slow, unstable, and frequently lagging behind" ([22 June 2026](https://news.ycombinator.com/item?id=48627505)).
- Speed also means that the window doesn't get worse over weeks: Zen "got very slow" and crashed at random, and that person went to Brave within minutes ([22 Oct 2026](https://news.ycombinator.com/item?id=50198316)).

## Why people leave a browser over speed, battery or broken sites

Looked at on 3 January 2027, in threads on Reddit and Hacker News. Single voices, not a survey.

- **Battery decides more switches than speed.** With the same pages and add-ons, one person got "nearly 6h20m" in Brave and "barely" 5 hours in Firefox on Linux, and stopped using it ([r/firefox, 24 Jan 2026](https://www.reddit.com/r/firefox/comments/1qlob1m/comment/o1foki1/)). Another: "1 hrs of extra battery life was enough for me to switch" ([same thread](https://www.reddit.com/r/firefox/comments/1qlob1m/comment/o1fz6ax/)).
- **It's the tabs nobody looks at.** With 30 tabs in Firefox a laptop took 12 watts, without it 5 ([r/framework, 6 Jan 2026](https://www.reddit.com/r/framework/comments/1q59iq2/browser_battery_life_in_linux/)). The answers were browsers that put tabs to sleep: Vivaldi, Edge, Brave, where "fans dont act up with many tabs" ([same thread](https://www.reddit.com/r/framework/comments/1q59iq2/comment/nxzvtbt/)).
- **A site that doesn't open is compared with Chrome within a minute.** "It won't load facebook where chrome loads it instantly" ([r/firefox, Sept 2025](https://www.reddit.com/r/firefox/comments/1neyi6m/comment/ni0gjw2/)). For one person it was the secure DNS setting ([same thread](https://www.reddit.com/r/firefox/comments/1neyi6m/comment/ndxq5vi/)). The advice was always the same work: turn off add-ons, make a new profile, clear the cache.
- **Protection takes the blame, and people don't know where it is.** Somebody new to Brave, "relatively ignorant" in their own words, can't open stock sites and wonders whether that is normal ([r/browsers, 2 Jan 2027](https://www.reddit.com/r/browsers/comments/1yzo2ll/brave_not_loading_some_websites/)). The answer was a switch behind an icon they had never clicked.
- **Hangs in the browser's own window count more than slow pages.** Back to another browser because "the app hangs for 1~2 sec partway through typing a URL" ([HN, 10 June 2026](https://news.ycombinator.com/item?id=48478825)).
- **A browser that isn't cared for loses people too.** Arc was "too buggy since" its makers stopped, and that person went back to Brave ([HN, 23 Oct 2026](https://news.ycombinator.com/item?id=50204841)).

## What the engine does (WebKitGTK 2.54.6, read in the source and measured here)

- A process whose last page is gone is parked for the next visit to the same site: up to 32 of them, for 5 minutes, stopped after 30 s (`UIProcess/WebProcessCache.cpp`). Three closed tabs, MB per process, measured on 2 January 2027 on this laptop:

  | What the page held | In front | 60 s after closing |
  |---|---:|---:|
  | 150 MB of typed arrays | 198 | 203 |
  | 3 million small objects | 427 | 408 |
  | 150,000 paragraphs | 754 | 152 |

- There is no public switch for that. `webkit_web_view_terminate_web_process` ends a process while the view is still there, but then the page never hears `pagehide`, which is when sites save drafts.
- The back button can show a page at once for only **two** pages of all tabs together (`Shared/CacheModel.cpp`, `backForwardCacheCapacity`). Chrome and Firefox keep several per tab. Ichor's engine keeps more, see "Going back" below.
- The engine is built with Clang, ThinLTO, `-O3`, for this computer's processor and with a profile of real use. The easy gains of the compiler are taken.

## Where the memory of a small tab goes

A page with one line of text takes 54 to 64 MB in a process of its own (`smaps`, and a counter in `malloc`, 2 January 2027):
about 15 MB is the graphics driver (Mesa), 9 MB the engine's own heaps, 6 MB tables that the loader fills in for each
library, 2 MB LLVM, 1 MB the list of fonts. Little of that is the page. Settings of Mesa, of the C library and drawing
without the graphics card were tried one by one: nothing worth having.

So instead of making it smaller, Ichor moves it. Many Linux desktops swap into memory (zram, on by default in Fedora for example), where data takes a fraction of its size. A process can ask for that itself, with `madvise(MADV_PAGEOUT)`.
Ichor does so for a tab that has been behind the others for five minutes, and for all of them as soon as the computer runs short.
The page is not frozen and loses nothing.

| Measured on 3 January 2027, this laptop, zram with zstd | Before | After | Compressed swap it took |
|---|---:|---:|---:|
| The whole browser with 12 different small sites | 839 MB | 373 MB | 50 MB |
| With Wikipedia, GitHub, BBC News, The Verge, YouTube, Hacker News, Stack Overflow and Reddit | 2,267 MB | 936 MB | 156 MB |

- Going back to one of those tabs: its first answer came after 1 to 43 ms. A page with 600,000 objects was drawn after 42 ms.
- Busy pages take part of it back: the eight sites were at 1,116 MB a minute later. That's why it happens once more after half an hour.
- It costs about 1.4 s of processor time for 300 MB, in a thread with the lowest priority.
- Chrome needed 537 MB for the 12 sites, in the comparison of tasks.md. That is no fair race: nothing was squeezed there, and for the first five minutes nothing is here either.
- A disk would be slow and wear out, so without zram or zswap nothing happens. Private tabs need zram, because zswap may write to its disk later.
- Not tried: zswap on a real computer, and what it does to the battery.

## Going back

Ichor's engine keeps eight pages for the back button on a computer with 12 GB or more, five from 6 GB, else the two of WebKitGTK. Ten seconds after one is left, its memory goes into compressed swap the same way. Measured on 3 January 2027:

- The Verge came back after 41 ms instead of 1,463 ms. GitHub and BBC News took 200 to 650 ms when they had to load again. One busy page needed 401 ms once.
- Twelve small pages on other sites, eight of them waiting: 671 MB, and 330 MB after the squeeze.
- **A place nobody can find again is worse than a slow page.** WebKitGTK writes down how far a page is scrolled 300 ms after the last movement, and throws away what a page reports while it is being set aside for another site. Who scrolls and clicks at once comes back to the top of the page, and typed text is gone if the page has to load again. Of eleven sites left like that, the system's engine found the place on none. Ichor's finds it on all, kept or loaded again (`tests/ui/back.py`).
- All waiting pages go when 90% of the computer's memory is in use. That is WebKitGTK's own rule, read in the source, not tried here.
- Not tried: what it does to the battery, and computers with less than 12 GB.

## What it means for Ichor

1. Memory that comes back is worth more than memory that is saved by a percent: a closed tab has to be gone within seconds, and it has to be visible in the system monitor.
2. Measure what stays after hours, not only the first minute. A test that opens and closes tabs for a long time belongs to the release.
3. Never promise "light" without a table beside it. WebKitGTK's reputation means people will check.
4. Battery belongs into the comparison: watts with 30 open tabs, not only seconds. Not measured yet.
5. When a page stays empty, Ichor should say itself that it may be the protection, and offer to open it without. Nobody should have to know what the shield is.
