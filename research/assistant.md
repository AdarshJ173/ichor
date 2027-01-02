# An assistant that works while you don't

As of 3 January 2027. The owner wants Ichor's own version of OpenAI Dots, Grok Bot and Claude's cloud tasks, in the browser.

## What is proven

| | Runs on | You talk to it in | Price |
|---|---|---|---|
| [OpenAI Dots](https://www.engadget.com/2272230/dots-are-openais-new-personal-agents-and-soon-youll-be-able-to-control-several-of-them/) | Its own cloud computer and browser | ChatGPT, Slack, Teams, later iMessage and RCS | From $100 a month, [being tested at $20](https://www.engadget.com/2322656/openai-is-testing-dots-personal-agents-on-its-20-per-month-plus-tier/) |
| [Grok Bot](https://wetheflywheel.com/en/ai-assistants/grok-bot/) | Its own cloud computer | Grok app | From $30 a month |
| [Claude, tasks in the cloud](https://christopheralarcon.com/blog/claude-cowork-on-phone) | Anthropic's cloud, hourly to weekly | Claude app on every device | From $20 a month |
| [Meta Muse](https://www.engadget.com/2256577/how-to-get-started-with-meta-s-new-ai-agent-muse/) | Meta's cloud | Its own app, also Android | Not stated |

Demand is proven: four large companies within five months. We are not first, and that is fine.

## What people complain about

Mostly from blogs that quote users, some of them from competitors. Few hard numbers.

1. **Cost nobody can foresee.** [A weekly allowance without a published size](https://grokbotschool.com/grokbot-review/). It is dear for the makers too: Musk called the cost of serving it ["unsustainably high relative to revenue"](https://cellcog.ai/blog/grok-bot-problems/).
2. **"Done", when it isn't.** [Assistants that "claim work is finished when it isn't"](https://rerun.build/blog/grok-bot-review). And the fear of one that ["fails silently at 3am"](https://christopheralarcon.com/blog/claude-cowork-scheduled-tasks).
3. **One endless conversation.** ["One unbounded thread"](https://cellcog.ai/blog/grok-bot-problems/): every step reads the whole history again, so it gets slower and dearer with every week.
4. **Your sign-ins on someone else's computer.** Profiles that reset, and [31 looks into calendar, mail, Slack and GitHub in five days that nobody asked for](https://rerun.build/blog/grok-bot-review).
5. **Asking each time.** Scheduled browser tasks that want permission on every run ["defeat the purpose"](https://christopheralarcon.com/blog/claude-cowork-scheduled-tasks).

What they like: a brief in the morning, steering it from the phone, watching prices, and not having to choose between modes.

## Taken apart

Talk to it · it understands a time or a trigger · it runs without you · it has your sign-ins · it asks before risky steps · it reports · it remembers what you like.

## 90% the same, 10% ours

The same: one place to talk, schedules in plain words, a yes for risky steps, a report when it is done.

Ours, each an answer to a complaint:

1. **Work runs where you are signed in.** Signed-in tasks run in Ichor on one of your own computers, whichever is awake. Your passwords and cookies never go to our servers. The cloud does what needs no sign-in: public pages, prices, news, the clock, and waking the right device. It also means the site sees your own connection. Nobody else has this, because nobody else has both the browser and the assistant.
2. **The second run costs next to nothing.** A task that worked is replayed without a model ([vision.md](vision.md)). Daily tasks are the same task over and over, so the biggest cost of the others mostly disappears.
3. **"Done" has proof.** Each report shows what it saw: the sentence, the number, the page after the last step. Without proof it says "I don't know whether this worked".
4. **Short memory, on purpose.** Each run starts with the task, what you prefer and the last result. Not with everything ever said.
5. **Permission once, within limits.** You allow a task these sites and these actions, up to this amount. Anything beyond waits for you, with a message on the desktop.

## What the day looks like

One page, the to-do list: reminders, what is running, what was done with its proof, and what waits for a yes. A brief in the morning if you ask for one. No chat window to keep up with.

## No phone version

Decided by the owner on 3 January 2027: only the laptop browser. Nothing is built or planned for Android or iOS.

## Sync

Tabs, bookmarks, history, tasks, settings and the assistant's results, encrypted on your device with a key we never see. Losing every device and the recovery words means losing the data. That has to be said clearly at the start.

## How a task is learned

`pkg/core/habit.blood`. Macros are the proven model ([vision.md](vision.md)). What breaks them is known: they press the third button, and tomorrow the third button is another one. So:

- **Two days have to agree.** The steps of two runs on different days are compared, and only what both did is a habit. "Open the top story" goes to the site out of habit, and leaves the story to the model, because that was another one on the second day.
- **By name, not by place.** "The button called More, the second of two." When there is only one left, Ichor doesn't guess: the model takes over from there, and learning begins again.
- **Dates and titles are never learned.** A search with "January 2027" in it, or a link with more than four words, ends the habit at that point.
- **An answer is never repeated from memory as if it were new.** If the last page is the same as last time, letter by letter, Ichor says "Nothing new since Saturday, 3 January: …". If not, the model reads that one page.
- **Buying, deleting and sending ask as always.** Every step goes through the same question as one from the model.

In the test a task of four questions to the model needs none the third time, and one when the page has changed. What that saves in money with the real model is not measured yet.

## Order

1. Schedules and reminders for the assistant on the laptop. **Built on 3 January 2027**, without a new page: the to-do list is the one place. A task belongs to you or to Ichor, and Ichor's answer stands under it.
2. Replay without a model, and proof. **Built on 3 January 2027**, see [How a task is learned](#how-a-task-is-learned).
3. Account and encrypted sync, as a small server that anyone could run.
4. Work handed to the computer that is awake. **Built on 3 January 2027**: whoever takes a task says so first, and the server lets only one through.
5. The cloud for public pages. This is where running costs begin.

## Open

- Hosting, prices and the payment service: the owner decides.
- Agents on sites that forbid them, see [ai-browsers.md](ai-browsers.md): legal advice before this is sold.
- Google Play has rules for apps that act for the person. To be read before we publish.
