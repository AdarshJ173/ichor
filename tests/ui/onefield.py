"""One field: a whole sentence can be searched for or handed to the AI, and one switch takes the AI away."""
import os
import time

from ai import front, look, mine
from fixture import site
from ichor import Ichor, Seat
from options import Settings

ASK = "Ask or do  ·  Ctrl Enter"
PAGES = {"/": "<title>Shop</title><h1>Bread</h1><p>Rye is 4 euros.", "/other": "<title>Other</title>Tea"}


if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (url, log), Ichor(url) as b:
        b.loaded()
        b.ask("rehearse")
        notes = lambda s: [h["note"] for h in s["hits"]]

        def field(words, key="ctrl+t"):
            seat.press(key)
            b.until("the field", lambda s: s["field_open"])
            time.sleep(.15)
            seat.type(words)

        # A word or two is a search, and nobody speaks of an AI.
        field("rye bread")
        time.sleep(.4)
        assert ASK not in notes(b.state), b.state["hits"]
        seat.press("esc")
        # A sentence can be both. Enter searches as ever, the line below asks.
        field("what does the rye cost")
        s = b.until("both ways", lambda s: notes(s) == ["Google", ASK])
        assert s["hit"] == 0 and b.ask("asked") == [] and s["ai"] == []
        if os.environ.get("PICTURES"):
            b.shot(os.environ["PICTURES"] + "/onefield.png")
        seat.press("down")
        seat.press("enter")
        b.until("its line", lambda s: s["ai_open"] and not s["field_open"])
        time.sleep(.3)
        assert b.ask("asked") == [], "the first time it asks the person first"
        seat.press("enter")
        ticket, q = b.asked()
        assert look(q).endswith("TASK what does the rye cost") and "Rye is 4 euros." in look(q), look(q)
        b.answer(ticket, "say 4 euros.\ndone")
        b.until("the answer", lambda s: mine(s)["said"] == "4 euros.")
        # Any words at all with Ctrl+Enter, for the page that is there, and no new tab for it.
        before = len(b.state["tabs"])
        field("cheaper")
        seat.press("ctrl+enter")
        ticket, q = b.asked()
        assert look(q).endswith("TASK cheaper") and len(b.state["tabs"]) == before
        # Switched off, whatever was under way ends, and there is no trace of it.
        seat.press("ctrl+space")
        with Settings(b, seat) as s:
            s.section("Search")
            s.click("Ai")
            b.until("off", lambda st: not st["prefs"]["ai"])
        assert not b.state["ai_open"] and b.state["ai"] == []
        field("what does the rye cost")
        time.sleep(.4)
        assert ASK not in notes(b.state)
        seat.press("ctrl+enter")
        time.sleep(.3)
        assert b.ask("asked") == [] and b.state["ai"] == []
        seat.press("esc")
        field("/")
        s = b.until("the commands", lambda s: len(s["hits"]) > 5)
        assert not any(h["title"] == "/ai" for h in s["hits"]), s["hits"]
        seat.press("esc")
        seat.press("ctrl+space")
        time.sleep(.3)
        assert not b.state["ai_open"] and front(b.state)["title"] == "Shop"
    print("a sentence to search for or to hand over, Ctrl+Enter, and off without a trace")
