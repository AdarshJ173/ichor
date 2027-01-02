"""Tasks that Ichor does by itself, with a model played by this test: planned in plain words, done behind the page in
front, a yes before anything is bought, missed while Ichor was closed, cut short, coming back, and off for good."""
import json
import os
from pathlib import Path
import time

from fixture import site
from hands import at
from ichor import Ichor, Seat

SHOP = """<title>Shop</title><h1>Bread</h1><p>Today we bake rye and oat.</p><button onclick="out.textContent='sold'">Buy now</button><p id=out>quiet</p>"""
TODO, AI = 0x30000000, 0x60000000
SAY, HAND = 14, TODO + 0x16
FINE, FAILED, ASKS, WORKS = 1, 2, 3, 4


def look(question):
    return question["messages"][1]["content"]


def task(s, text):
    return next(t for t in s["tasks"] if t["text"] == text)


def say(t):
    return TODO + t["id"] * 16 + SAY


def shot(b, name):
    if os.getenv("PICTURES"):
        time.sleep(.5)
        b.shot(f"{os.environ['PICTURES']}/{name}.png")


def command(seat, b, line):
    seat.press("ctrl+t")
    b.until("the field", lambda s: s["field_open"])
    seat.type(line)
    b.until("understood", lambda s: s["hits"])
    return b.state["hits"][0]


def to_list(seat, b):
    command(seat, b, "/todo")
    seat.press("enter")
    b.until("the list", lambda s: s["tabs"][s["active"]]["url"] == "ichor:todo")


def planned(seat, b):
    """In words, without asking any model. Nothing runs before its time."""
    seat.press("ctrl+space")
    b.where(AI + 1)
    seat.type("every weekday at 8:00 tell me what they bake")
    seat.press("enter")
    t = b.until("planned", lambda s: s["tasks"])["tasks"][0]
    assert (t["text"], t["every"], t["ichor"], t["how"]) == ("tell me what they bake", 62, True, 0), t
    assert time.strftime("%H:%M", time.localtime(t["alarm"])) == "08:00" and t["alarm"] > time.time() and time.localtime(t["alarm"]).tm_wday < 5
    seat.press("ctrl+space")
    hit = command(seat, b, "/later tomorrow at 9:00 look at the news")
    assert "look at the news" in hit["title"] and hit["note"] == "Tomorrow  ·  9:00 AM", hit
    seat.press("esc")
    time.sleep(.4)
    assert b.ask("asked") == [] and b.state["ai"] == []


def works(seat, b, url):
    """It works in a tab of its own behind the one in front, and leaves nothing behind but the answer."""
    front = lambda s: s["tabs"][s["active"]]["key"]
    before = front(b.state)
    assert command(seat, b, "/later in 1 second should I buy rye there?")["note"].startswith("Today")
    seat.press("enter")
    ticket, q = b.asked()
    text = look(q)
    assert "PAGE none" in text and "TASK should I buy rye there?\nYou do this by yourself" in text, text
    t = task(b.state, "should I buy rye there?")
    assert t["how"] == WORKS and t["alarm"] == 0
    b.answer(ticket, f"go {url}/shop")
    ticket, q = b.asked()
    text = look(q)
    s = b.state
    assert "rye and oat" in text and len(s["tabs"]) == 2 and front(s) == before, s["tabs"]
    assert not s["ai_open"]
    # The task speaks of buying, but that is no yes: nobody is watching.
    b.answer(ticket, f"click {at(text, 'Buy now')}")
    s = b.until("it waits", lambda s: task(s, t["text"])["how"] == ASKS)
    assert task(s, t["text"])["said"] == "Click “Buy now”?"
    to_list(seat, b)
    shot(b, "jobs-asks")
    # A click on its question leads to where it waits, with the page.
    seat.click(*b.where(say(t)))
    b.until("its tab", lambda s: s["tabs"][s["active"]]["title"] == "Shop" and s["ai_open"])
    assert b.eval("out.textContent") == "quiet"
    shot(b, "jobs-answer")
    seat.click(*b.where(AI + 8))
    s = b.until("no", lambda s: task(s, t["text"])["how"] == FAILED)
    assert b.eval("out.textContent") == "quiet" and s["ai"] == []


def again(seat, b, url):
    """Now, in the middle of the day, and the next day at its time all the same. A page it only used goes away again."""
    seat.press("ctrl+w")
    to_list(seat, b)
    t = task(b.state, "tell me what they bake")
    seat.click(*b.where(t, "face"), button=0x111)
    time.sleep(.4)
    shot(b, "jobs-menu")
    seat.press("enter")
    ticket, q = b.asked()
    shot(b, "jobs-works")
    n = len(b.state["tabs"])
    b.answer(ticket, f"go {url}/shop")
    ticket, q = b.asked()
    b.answer(ticket, "say Rye and oat today, 480 loaves.\ndone")
    s = b.until("done", lambda s: task(s, t["text"])["how"] == FINE)
    new = task(s, t["text"])
    assert new["said"] == "Rye and oat today, 480 loaves.  ·  Not on any page it read: 480" and new["from"] == f"{url}/shop" and new["alarm"] == t["alarm"] and new["stage"] == 0, new
    assert len(s["tabs"]) == n and s["ai"] == [] and b.ask("asked") == []
    shot(b, "jobs-done")
    seat.click(*b.where(say(t)))
    b.until("where it has that from", lambda s: s["tabs"][s["active"]]["url"] == f"{url}/shop")
    seat.press("ctrl+w")


def cut(seat, b):
    """Written in the list with the droplet, and under way when Ichor closes."""
    b.until("the list", lambda s: s["tabs"][s["active"]]["url"] == "ichor:todo")
    seat.click(*b.where(HAND))
    time.sleep(.2)
    seat.type("look whether it rains")
    shot(b, "jobs-hand")
    seat.press("enter")
    ticket, _ = b.asked()
    assert task(b.state, "look whether it rains")["how"] == WORKS
    time.sleep(.4)


def comes_back(seat, b):
    """A task of the person's own that comes back is ticked off for this time only."""
    seat.type("water the plants every monday at 9:00")
    seat.press("enter")
    t = task(b.until("written", lambda s: any(t["text"] == "water the plants" for t in s["tasks"])), "water the plants")
    assert t["every"] == 2 and not t["ichor"]
    seat.click(*b.where(t, "tick"))
    s = b.until("the monday after", lambda s: task(s, t["text"])["alarm"] > t["alarm"])
    new = task(s, t["text"])
    assert new["stage"] == 0 and new["ticket"] != t["ticket"] and time.localtime(new["alarm"]).tm_wday == 0 and 6 < (new["alarm"] - t["alarm"]) / 86400 < 8, new


if __name__ == "__main__":
    seat = Seat()
    folder = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "preferences.json").write_text(json.dumps({"ai_consent": True, "theme": 1}))
    with site({"/shop": SHOP, "/": "<title>Front</title>front"}) as (url, log):
        with Ichor(url) as b:
            b.loaded()
            b.ask("rehearse")
            planned(seat, b)
            works(seat, b, url)
            again(seat, b, url)
            cut(seat, b)
        saved = json.loads((folder / "todo.json").read_text())
        rain = next(t for t in saved["tasks"] if t["text"] == "look whether it rains")
        assert rain["how"] == WORKS
        # And one whose time came while Ichor was closed, days ago.
        bake = next(t for t in saved["tasks"] if t["text"] == "tell me what they bake")
        bake["alarm"] -= 20 * 86400
        (folder / "todo.json").write_text(json.dumps(saved))
        with Ichor() as b:
            b.ask("rehearse")
            ticket, q = b.asked(8)
            assert "TASK tell me what they bake" in look(q) and "the last time: Rye and oat today" in look(q), look(q)
            s = b.state
            assert task(s, "look whether it rains")["how"] == FAILED and "closed" in task(s, "look whether it rains")["said"]
            assert task(s, "tell me what they bake")["alarm"] > time.time()
            b.answer(ticket, "say Only oat.\ndone")
            b.until("once", lambda s: task(s, "tell me what they bake")["said"] == "Only oat.")
            time.sleep(1)
            assert b.ask("asked") == []
            comes_back(seat, b)
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
        # Without the AI there is no trace of it, and nothing runs.
        saved = json.loads((folder / "todo.json").read_text())
        next(t for t in saved["tasks"] if t["ichor"])["alarm"] = 1_700_000_000
        (folder / "todo.json").write_text(json.dumps(saved))
        prefs = json.loads((folder / "preferences.json").read_text())
        (folder / "preferences.json").write_text(json.dumps({**prefs, "ai": False}))
        with Ichor() as b:
            b.ask("rehearse")
            time.sleep(4)
            assert b.ask("asked") == [] and b.state["ai"] == []
    print("Planned in words, done behind the page, a yes before buying, figures it made up, missed, cut short, coming back and off passed")
