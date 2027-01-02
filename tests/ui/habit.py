"""A task Ichor has learned: two days with a model (played by this test), then the same way without one. The model is only
asked to read a page that changed, or to find the way again on a site that changed. Buying waits for a yes all the same."""
import json
import os
from pathlib import Path
import time

from fixture import site
from hands import at
from ichor import RIGHT, Ichor, Seat

BREAD, BUY = "tell me what they bake", "get a rye loaf"
FINE, ASKS = 2, 3
AI = 0x60000000
FOLDER = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
pages = {"/": "<title>Town</title><a href=/bakery>Bakery</a> <a href=/news>12 letters</a><p>A quiet town.",
         "/bakery": "<title>Bakery</title><a href=/today>Bread today</a>",
         "/today": "<title>Today</title><h1>Bread</h1><p>Rye and oat.</p><button onclick=\"fetch('/sold');out.textContent='sold'\">Buy now</button><p id=out>quiet</p>"}


def look(question):
    return question["messages"][1]["content"]


def task(b, text):
    return next(t for t in b.state["tasks"] if t["text"] == text)


def now(seat, b, text):
    """Do it now, from the card's menu."""
    seat.click(*b.where(task(b, text), "face"), button=RIGHT)
    time.sleep(.4)
    seat.press("enter")


def over(b, text, said):
    b.until(f"it says {said}", lambda s: any(t["text"] == text and said in t["said"] and t["how"] == 1 for t in s["tasks"]))
    return task(b, text)


def taught(seat, b, url):
    """The long way: a question to the model for every step."""
    now(seat, b, BREAD)
    ticket, _ = b.asked()
    b.answer(ticket, f"go {url}/")
    for name in ("Bakery", "Bread today"):
        ticket, q = b.asked()
        b.answer(ticket, f"click {at(look(q), name)}")
    ticket, q = b.asked()
    assert "Rye and oat" in look(q)
    b.answer(ticket, "say Rye and oat.\ndone")
    return over(b, BREAD, "Rye and oat.")


def bought(seat, b, url, model):
    now(seat, b, BUY)
    if model:
        ticket, _ = b.asked()
        b.answer(ticket, f"go {url}/today")
        ticket, q = b.asked()
        b.answer(ticket, f"click {at(look(q), 'Buy now')}\ndone")
    b.until("it asks", lambda s: any(t["text"] == BUY and t["how"] == ASKS for t in s["tasks"]))


def yes(seat, b):
    seat.click(*b.where(0x30000000 + task(b, BUY)["id"] * 16 + 14))
    b.until("its tab", lambda s: s["tabs"][s["active"]]["title"] == "Today" and s["ai_open"])
    time.sleep(.3)
    seat.click(*b.where(AI + 7))


def a_day_later():
    saved = json.loads((FOLDER / "todo.json").read_text())
    for t in saved["tasks"]:
        t["habit"]["day"] -= 1
    (FOLDER / "todo.json").write_text(json.dumps(saved))


if __name__ == "__main__":
    seat = Seat()
    FOLDER.mkdir(exist_ok=True, parents=True)
    (FOLDER / "preferences.json").write_text(json.dumps({"ai_consent": True, "theme": 1}))
    (FOLDER / "todo.json").write_text(json.dumps({"tasks": [
        {"id": 16, "text": BREAD, "ichor": True, "ticket": 5}, {"id": 17, "text": BUY, "ichor": True, "ticket": 6}], "view": 0, "next": 18}))
    with site(pages) as (url, log):
        for day in (1, 2):
            with Ichor("ichor:todo") as b:
                b.ask("rehearse")
                b.where(0x30000000 + 16 * 16 + 3)
                t = taught(seat, b, url)
                assert (len(t["habit"]["way"]), t["habit"]["whole"]) == ((0, False) if day == 1 else (3, True)), t["habit"]
                bought(seat, b, url, True)
                yes(seat, b)
                b.until("bought", lambda s: any(x["text"] == BUY and x["how"] == 1 for x in s["tasks"]))
            assert log.count("/sold") == day, log
            a_day_later()
        with Ichor("ichor:todo") as b:
            b.ask("rehearse")
            b.where(0x30000000 + 16 * 16 + 3)
            # Out of habit, and the page is the one of yesterday: nobody is asked anything.
            start = time.monotonic()
            now(seat, b, BREAD)
            t = over(b, BREAD, "Nothing new since")
            took = time.monotonic() - start
            assert t["said"].endswith(": Rye and oat.") and b.ask("asked") == [] and t["from"] == f"{url}/today", t
            # Other bread: the model reads the last page, and only that.
            pages["/today"] = pages["/today"].replace("Rye and oat", "Spelt")
            now(seat, b, BREAD)
            ticket, q = b.asked()
            assert "Spelt" in look(q) and "Bread today" in look(q).split("YOU DID")[1], look(q)
            b.answer(ticket, "say Spelt.\ndone")
            over(b, BREAD, "Spelt.")
            assert b.ask("asked") == []
            # Another town: the first link is called something else. The model finds the way from there, and learning begins again.
            pages["/"] = pages["/"].replace(">Bakery<", ">Bread and cake<")
            now(seat, b, BREAD)
            ticket, q = b.asked(15)
            assert "A quiet town" in look(q) and f"go {url}/" in look(q), look(q)
            b.answer(ticket, f"click {at(look(q), 'Bread and cake')}")
            ticket, q = b.asked()
            b.answer(ticket, f"click {at(look(q), 'Bread today')}")
            ticket, q = b.asked()
            b.answer(ticket, "say Still spelt.\ndone")
            t = over(b, BREAD, "Still spelt.")
            assert len(t["habit"]["way"]) == 1 and not t["habit"]["whole"] and len(t["habit"]["trail"]) == 3, t["habit"]
            # It knows the way to the button, and waits there for a yes like the first time.
            sold = log.count("/sold")
            bought(seat, b, url, False)
            time.sleep(.5)
            assert log.count("/sold") == sold and b.ask("asked") == []
            assert task(b, BUY)["said"] == "Click “Buy now”?"
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
    print(f"Learned on two days, {took:.1f} s without a model, one question for a new page, a site that changed, and buying passed")
