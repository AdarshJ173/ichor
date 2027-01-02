# Everyday gaps

What people complain about in Chrome, Firefox, Zen, Brave and Arc, and what keeps them from switching. Last looked at: 3 January 2027.
HN links are single comments on Hacker News. Reddit is read through a paid service, so only few threads are here.

## Why people leave, and what they look for

- **Arc is gone.** Its farewell of 22 October 2026 had 256 comments. What they miss: pins and bookmarks are one thing, and open tabs clear themselves, "most browsers try to port the vertical tabs or the split view and … say look, we did it" ([HN](https://news.ycombinator.com/item?id=50202097)). Most went to Zen ([HN](https://news.ycombinator.com/item?id=50198177)).
- **Zen** is loved for its look and disliked for bugs and speed: downloads that start again on a click, random crashes, "very slow" ([HN](https://news.ycombinator.com/item?id=50198316)), "unusably slow for the way I work" ([HN](https://news.ycombinator.com/item?id=50693325)). No sound when sharing a tab in Meet sent one person back to Chrome ([HN](https://news.ycombinator.com/item?id=50198146)).
- **Chrome** put a 4 GB AI model on computers without asking, in May 2026 ([HN](https://news.ycombinator.com/item?id=48028634)), and ends the old extensions, so full ad blocking goes ([HN story](https://news.ycombinator.com/item?id=49515554)).
- **Firefox:** people want its AI off, but not its translation (below).
- **Minimal is not the same as unfinished.** About a small Mac browser: "so minimal, it somehow feels not finished" ([HN](https://news.ycombinator.com/item?id=50552278)), and "I hate the effect of design minimalism bleeding into functional minimalism" ([HN](https://news.ycombinator.com/item?id=50553047)).
- **Trust:** one person is happy with "two and only two browser extensions (uBlock Origin and Bitwarden)" ([HN](https://news.ycombinator.com/item?id=50658921)). "Not sure I wanna trust a solo dev on my daily browser" ([HN](https://news.ycombinator.com/item?id=50202459)).

## What is missing day by day

| Gap | What people say | In Ichor |
|---|---|---|
| Spell checking | "my browser still can't spell check" ([HN](https://news.ycombinator.com/item?id=50496629)), Firefox's is "Gawd Awful" ([HN](https://news.ycombinator.com/item?id=49005410)). "browser spellcheck works fine" is why others need no AI for it ([HN](https://news.ycombinator.com/item?id=47341126)) | Works without installing anything, in English. Other languages when their Hunspell dictionary is on the computer |
| Video beside other work | "the only reason I use firefox every day is their superior picture-in-picture player" ([HN](https://news.ycombinator.com/item?id=48473588)). On Wayland such a window can't stay on top by itself ([HN](https://news.ycombinator.com/item?id=46495800)) | In a corner of the window when its tab is left. Not yet over other programs |
| Translation on the computer | "I really enjoy Firefox' local translation … without having to send that text to god knows where", from somebody who dislikes most AI ([HN](https://news.ycombinator.com/item?id=46290000)). 20 to 70 MB for each language pair ([HN](https://news.ycombinator.com/item?id=44388237)) | **Missing** |
| "Sign in with Google" over the page | One left Chrome over it ([HN](https://news.ycombinator.com/item?id=44717919)), another wants it to "go away forever" ([HN](https://news.ycombinator.com/item?id=49027192)) | Shown. Hiding it everywhere broke real sign-ins, see tasks.md |
| Films with copy protection | Netflix is one of two reasons to still open another browser ([HN](https://news.ycombinator.com/item?id=51121649)) | "Open in another browser". WebKitGTK has no Widevine |
| Extensions, mostly a password manager | See above | Own ad blocker and passwords, Bitwarden's CSV can be imported. No extensions |
| Sync without a stranger's server | "I don't want to use a browser without sync, but I also don't want to trust this data with any 3rd party" ([HN](https://news.ycombinator.com/item?id=46555067)) | Missing |
| Videos that start by themselves | Still a top annoyance ([HN](https://news.ycombinator.com/item?id=47975051)) | Sound needs a click. Videos without sound can be stopped everywhere or for one site, see below |

## Videos that stay: what people love and hate about it

Firefox and Chrome both let a video go on by itself when its tab is left, and both annoyed people with it.

- **Loved:** "really miss the feature of Arc which makes videos automatically pop out when you switch tabs" ([Reddit](https://www.reddit.com/r/browsers/comments/1idsyiy/any_way_to_get_arc_like_automatic_video_popout_in/)), "I realized I need this" ([Reddit](https://www.reddit.com/r/browsers/comments/1bfyhe2/ways_to_get_automatic_pictureinpicture_when/)).
- **Hated, because nobody finds the switch:** "This picture in picture is driving me insane", on Firefox, where the setting also came back after a restart ([Reddit](https://www.reddit.com/r/firefox/comments/1ydu1v8/this_picture_in_picture_is_driving_me_insane_i/)). On Chrome people blame the site: "I have mini player disabled in settings but that doesnt work", "I like having it on sometimes, but sometimes … it's annoying that it's always on and can't disable it" ([Reddit](https://www.reddit.com/r/Twitch/comments/1ypx2jp/how_to_disable_automatic_picture_in_picture_when/)).
- **Over other programs:** on GNOME with Wayland Firefox's window goes behind the others, and people install an extension for it ([Reddit](https://www.reddit.com/r/firefox/comments/1n21la3/picture_in_picture_not_working_correctly_in_gnome/)). KDE needs a rule for windows called "Picture-in-Picture" ([HN](https://news.ycombinator.com/item?id=39549013)).

**What Ichor takes from them:** it starts by itself, one card, a corner to choose, a size to pull, pause, a line to seek with, a click leads back. **What is ours:** closing the card offers "Never on this site" right there, and the page doesn't notice anything: it isn't hidden, gets no other size and keeps its place, so sites that stop a hidden video don't stop it. It lies inside the window, where no desktop has a say. Music without a picture, muted videos and videos shorter than 10 seconds stay where they are.

## What people want to decide for one site

- **Noise:** Firefox's small Android browser is turned down for having "no ability to block sound per-site" ([HN, 2 Sept 2026](https://news.ycombinator.com/item?id=49533434)).
- **Videos without sound:** the built-in switches count as broken. The New York Times' "supremely annoying autoplay video … somehow gets around browsers set to NEVER (swearing) AUTOPLAY ANYTHING" ([HN, 3 Nov 2026](https://news.ycombinator.com/item?id=50356884)). Somebody else wrote an ad blocker rule for one news site's videos ([HN, 3 Nov 2026](https://news.ycombinator.com/item?id=50353287)).
- **Scripts:** "a lot of news sites are bearable with javascript disabled" ([HN, 15 Oct 2026](https://news.ycombinator.com/item?id=50111559)). That person pays for a browser on the phone that can do it per site.

**In Ichor:** one list under the shield, "More for this site": Sound, Videos start by themselves, JavaScript. It shows only what was changed, so most people never see it. A site that may make no noise is quiet in every new tab. What is ours: without scripts the page also shows what it keeps for readers without them, and Ichor's own help (ads gone, cookie questions answered) goes on, because the engine leaves out only the page's scripts. That one needs Ichor's engine.
**Not built:** pictures off for one site. Nobody in these threads asked for it.

## What it means for Ichor

1. Spell checking and the video in the corner are done. Both are used daily, and neither needs explaining.
2. Translation is the one "AI" feature that even people who dislike AI ask for, because it stays on the computer. The owner's rule says "never a local model", which was about the assistant. Ask before building.
3. Bugs cost more users than missing features do. Downloads, text selection and dragging have to work every time.
4. Extensions: no promise. The real need behind them is a password manager that fills in forms and an ad blocker that works, and both are there.
5. Nothing is downloaded or switched on behind the person's back. That is a feature, so it should be said.
