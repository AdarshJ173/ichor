# What Ichor should become

As of 2 January 2027. A plan, not a promise. It changes when we learn something.

## The idea in one sentence

**A quiet, fast browser that remembers what you read and takes over what you repeat.**

Others put a chatbot next to the web. Ichor looks like less than a normal browser and can do more when you ask.

## How we build: 90% proven, 10% new

Take what already works apart, rebuild it until we are good at it, understand why it works, then put it together in a new way. Everything that is solved stays borrowed, and only the one new part is a risk. We borrow how things work, never code under the GPL, names, texts or someone's branding.

| Part | Proven by | Why people want it | What we change |
|---|---|---|---|
| Engine, sandbox, sign-ins | WebKit, in Safari and GNOME | Sites have to work | Nothing. It only gets lighter |
| Tabs at the side, one command field | Arc, and since then Zen, Brave, Firefox | Titles stay readable, everything is one key away | Fewer ideas to learn. Arc's own numbers showed [which ones nobody used](ai-browsers.md) |
| The bar in the page's colour | Safari | The page gets the whole window | Read from what is really drawn, so it also works for sites that never declared a colour. Always readable |
| Ad blocking with public lists | uBlock Origin, Brave | The most wanted thing of all, next to extensions | On from the first start |
| Answers with sources | Perplexity, NotebookLM | Trust | The sentence itself is checked against the page, without a model |
| Record and repeat | Macros in Excel. In browsers [iMacros, until it was given up in 2022](https://en.wikipedia.org/wiki/IMacros) | Nobody likes doing the same thing twice | Nobody has to record: the AI does it once, and that run is the macro. A page that changed gets repaired instead of breaking |
| Search in full text | Every mail program | People remember a word, not a title | Moved to where it is missing: the pages you have read |

The last two are the new 10%. Both take something proven from another place to one that lacks it.

## Three things nobody else has together

**1. Closing a tab never loses anything.**
People keep a hundred tabs because they fear losing something. ["Closing tabs isn't a job that should have to be performed by humans. [...] Browsers should record everything"](https://news.ycombinator.com/item?id=43835308). Bookmarks don't help: ["I've never, ever, once, in 15ish years [...] looked at any of the bookmarks"](https://news.ycombinator.com/item?id=43834475). Browsers only search titles and addresses, and [even that often poorly](https://news.ycombinator.com/item?id=42697099).
Ichor keeps the text of pages you actually read, on your computer. Type any word you remember into the address field, and the page comes up at that sentence. No AI, no server. Private windows and sign-in pages are never kept.
[Someone wished for exactly this](https://news.ycombinator.com/item?id=44334220). Extensions can do it, but need access to everything you open.

**2. Do it once, then never again.**
Agents fail because each run is a new gamble. When a task has worked, Ichor keeps the steps. Next time it runs them without a model: fast, free, the same each time. Only when the page has changed does the model look again.

**3. Answers you can check.**
Each answer about a page comes with the sentence it is based on. Ichor itself checks that the sentence is really there. One click takes you to it. If it isn't there, Ichor says so.

## What makes it pleasant every day

- **One field** for addresses, search, open tabs, pages you've read, and "do this for me".
- **The window takes the page's colour.** No bars that shout.
- **AI is invisible** until you ask, and one switch removes it.
- **Light:** pages that rest give their memory back at once (done on 2 January).

## Order

1. The new look (2 January).
2. One field.
3. Search in everything you've read.
4. Answers with proof.
5. Repeat a task.
6. A record of what the agent did, a site list for each task, and published measurements.

## What we leave out

A chat sidebar, AI names for tabs, a news feed, crypto, points and badges, an account, a page of widgets, themes by the dozen.

## How we know that it works

- A new person finds everything without an explanation.
- The address list answers within 16 ms with a year of history.
- An agent task is measured against doing it by hand. If it is slower, we say so.
- People who close all their tabs in the evening and don't worry.
