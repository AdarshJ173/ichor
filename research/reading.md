# Finding a page by any word on it

Built on 3 January 2027. Code: `shim/kept.h`, `shim/ui/keep.js`, `core/reading.blood`, `shell/reading.blood`. Test: `tests/ui/reading.py`.

## What others do

| Who | How | What is wrong with it |
|---|---|---|
| Every big browser | Searches addresses and titles | People remember a sentence, not a title |
| [Chrome's AI history search](https://support.google.com/chrome/answer/15305774) | Keeps page contents, encrypted, and searches by meaning | What you search for and the pages that fit [go to Google](https://www.ghacks.net/2024/06/17/chrome-sends-ai-history-search-data-to-google/). Critics wanted it opt-in and missed a way to [leave sites out](https://tech.yahoo.com/computing/articles/google-chrome-own-version-window-160055488.html) |
| Add-ons such as [Full Text Tabs Forever](https://addons.mozilla.org/firefox/addon/full-text-tabs-forever/) | Index the text of every page on this computer | You have to know that they exist, and trust an add-on with every page |

People have asked for it for more than ten years: [an add-on of 2014](https://www.ghacks.net/2014/07/28/add-full-text-search-chrome-browsing-history/) did it too.

## What Ichor does

1. **Off, until somebody wants it.** It is offered in the history page while they search there, which is where it is missed.
2. **Only what was read.** A page has to be in front for 8 seconds, and has to have text worth reading. Menus, edges and buttons are left out.
3. **It opens on the sentence,** highlighted. The words travel in the part of the address that sites never see.
4. **Sealed.** AES-256-GCM, with a key in the system's keyring. Off means that the pages and the key are deleted.
5. **It goes with the history.** Forgetting a page, an hour, a day or everything rewrites the file without it.
6. **One site can be left out,** under the shield. What was kept of it goes at once.

No AI, no network, nothing in the background but one look at a page that was read.

## What is private

Ichor can't know it, so there are three guesses, and each errs towards leaving a page out:

- The address: mail, chats, sign-ins, banks, carts, messages.
- A visible field for a card number or a one-time code.
- The site says "don't store this" **and** the page has no marks of a public one (its own canonical address, or a card for sharing).

The last one needs both halves. Of 32 well-known sites looked at, the New York Times, Reddit, Medium, Substack, Ars Technica, The Verge and YouTube say "don't store" about public pages too.

**What it can't do:** a page on an intranet, or a letter on a site that says none of this, is kept if it looks like something to read. The setting says "as far as it can tell" for that reason.

## Why there is no index

A search opens all pages and looks. Measured on the owner's laptop with 5,000 made-up pages, 49 MB of text: **78 to 98 ms** for one or two words. In return:

- nothing to keep in order, and no second copy of the words that could stay behind after forgetting;
- words of languages that don't write them apart are found, which the usual index of SQLite can't do;
- accents and capitals don't matter.

It stops at 5,000 pages or 64 MB; then the oldest go.

## Tried on real sites

18 addresses on 3 January 2027, with a test profile. Kept and found again: Wikipedia in English and Japanese, a discussion on Hacker News, Reddit, Stack Overflow, GitHub, the Python docs, MDN, The Verge, LWN. Left out: the sign-ins of Google and PayPal, YouTube's empty start page, a check for robots.

## Not done

- PDF files, and text inside frames.
- Searching by meaning. It would need a model on this computer, which the owner has ruled out, or sending pages away.
- Showing the kept text when a page is gone from the web.
- The AI can't search here yet. It should only do so when asked, because what it finds would leave this computer.
