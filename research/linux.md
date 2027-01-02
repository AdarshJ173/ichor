# Getting Ichor onto other people's Linux

How people install programs, what they trust, and what follows. Last looked at: 3 January 2027. HN links are single comments.

## What people say

- **The AUR lost its good name in June 2026.** Hundreds of packages were taken over and brought an infostealer and a rootkit ([HN, 12 June 2026](https://news.ycombinator.com/item?id=48509496)). "I've been trying to get away from the AUR too … using AppImage, Flatpak, brew and cargo" ([HN, 19 June 2026](https://news.ycombinator.com/item?id=48596167)). Taking over orphaned packages was switched off in July ([HN](https://news.ycombinator.com/item?id=49126493)).
- **Flatpak: loved for installing, disliked for what it breaks.** "Great for installing, but … it breaks things all the time. Every desktop app i use has some broken feature" ([HN, 28 Aug 2026](https://news.ycombinator.com/item?id=49475439)). For a browser the sandbox itself is a reason: "the biggest attack surface on a day-to-day device" ([HN, 28 Oct 2026](https://news.ycombinator.com/item?id=50270827)). It is not a strong one ([HN, 28 Oct 2026](https://news.ycombinator.com/item?id=50268748)).
- **AppImage:** simple, but "really poor integration with the system", no updates and no menu entry ([HN, 19 Oct 2026](https://news.ycombinator.com/item?id=50150734)).
- **WebKitGTK's name is bad among developers:** "behind chromium/firefox in terms of stability/security/performance" ([HN, 7 Nov 2026](https://news.ycombinator.com/item?id=50407816)), "kinda rough around the edges" ([HN, 15 Oct 2026](https://news.ycombinator.com/item?id=50106988)), calls don't work out of the box ([HN, 7 Nov 2026](https://news.ycombinator.com/item?id=50407695)). Libraries that differ on every distribution are named as a cause of bugs ([HN, 18 Dec 2026](https://news.ycombinator.com/item?id=50948924)). One voice against it: "much snappier" than Firefox on a slow phone ([HN, 14 Nov 2026](https://news.ycombinator.com/item?id=50496523)).

## Flathub's rules matter for us

From [its requirements](https://docs.flathub.org/docs/for-app-authors/requirements), read on 3 January 2027. In May 2026 it had forbidden nearly all programs made with AI ([GamingOnLinux](https://www.gamingonlinux.com/2026/05/flathub-moves-to-ban-nearly-all-apps-and-submissions-made-with-generative-ai/)), in October that became a duty to say so ([GamingOnLinux](https://www.gamingonlinux.com/2026/10/flathub-walked-back-their-generative-ai-ban-replaced-with-a-disclosure-policy/)):

- What AI made has to be disclosed, with the parts and how much. Ichor's code is nearly all of that kind, and reviewers may refuse for it.
- The packaging file "must not contain AI-generated or AI-assisted content". No AI may open the request, write its text or answer reviewers.
- Everything is built there from source, without a network.

So an AI can't bring Ichor to Flathub. The owner could, by writing that file and talking to the reviewers in person. Nothing in this repository should be handed in there as it is.

## What fits on which computer

Ichor needs GTK 4.22, libadwaita 1.9 and WebKitGTK 2.52 or newer. Only distributions of 2026 have those. The GNOME 51 runtime brings all of them to every distribution with Flatpak, a 435 MB download that programs share.

| Way | For | Against |
|---|---|---|
| A Flatpak of our own, as a file to download | Runs on every distribution, no root, sandboxed | Not in any store. Updates only when the repository is hosted somewhere |
| `tools/install.sh` from source | The repaired engine, built for this computer | Needs compilers, patience and a distribution from 2026 |
| `.deb` and `.rpm` | What people on Ubuntu and Fedora expect | One for each version of each distribution |
| AUR | CachyOS and Arch | Trust is gone for now, and only binaries of ours would be practical |
| AppImage | One file | WebKit starts helper programs by fixed paths and needs its sandbox. Not worth it |

## Video windows on Wayland

A program can't keep its own window on top, only the desktop can ([HN](https://news.ycombinator.com/item?id=46495800)). KDE needs a rule for windows called "Picture-in-Picture" ([HN](https://news.ycombinator.com/item?id=39549013)), GNOME an extension ([Reddit](https://www.reddit.com/r/firefox/comments/1n21la3/picture_in_picture_not_working_correctly_in_gnome/)). That's why Ichor's video stays inside the window for now.

## What it means for Ichor

1. First a Flatpak of our own, from a script anybody can read and run again, on the GNOME 51 runtime. Publishing it is the owner's decision.
2. Everything that Ichor does on the desktop has to be tried inside that sandbox: downloads, the keyring, opening other programs, notifications, reminders.
3. Say plainly which engine a build has. The repaired one and the system's differ in what works.
4. Be open about AI in the README. People look for it, and hiding it costs more trust than saying it.
