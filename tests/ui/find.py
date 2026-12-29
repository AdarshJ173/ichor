"""Finding words in a page: how many there are, going through them, and leaving again."""
import os
import time

from fixture import site
from ichor import Ichor, Seat

BOX, FIELD, COUNT, BACK, NEXT, SHUT = range(0x70000000, 0x70000006)

if __name__ == "__main__":
    seat = Seat()
    lines = "".join(f"<p style='margin:300px 20px'>Line {i}: a red Apple and an apple pie</p>" for i in range(6))
    pages = {"/": f"<title>fruit</title>{lines}<a href=/other>other</a>", "/other": "<title>other</title><p>one apple"}
    with site(pages) as (url, log), Ichor(url, url + "/other") as b:
        b.loaded()
        b.until("fruit", lambda s: s["tabs"][s["active"]]["title"] == "fruit")
        found = lambda words, n: b.until(f"{n} of {words}", lambda s: s["find"] == {"open": True, "words": words, "count": n})
        marked = lambda: b.eval("(s => s.toString() + ' ' + Math.round(s.rangeCount ? s.getRangeAt(0).getBoundingClientRect().top + scrollY : -1))(getSelection())")
        seat.press("ctrl+f")
        b.until("the bar", lambda s: s["find"]["open"])
        time.sleep(.2)
        seat.type("apple")
        found("apple", 12)
        seat.press("enter")
        time.sleep(.2)
        assert marked().lower().startswith("apple") and b.state["find"]["count"] == 12
        # Far enough down that the page has to come along, and back up.
        for _ in range(4):
            seat.press("enter")
        time.sleep(.3)
        low = b.eval("scrollY")
        assert low > 300, low
        seat.press("shift+enter")
        seat.press("shift+f3")
        for _ in range(3):
            seat.click(*b.where(BACK))
        time.sleep(.3)
        assert b.eval("scrollY") < low
        if os.environ.get("PICTURES"):
            b.shot(os.environ["PICTURES"] + "/find.png")
        seat.press("ctrl+a")
        seat.type("pear")
        found("pear", 0)
        # The page gets its keys back, and the words are still there next time.
        seat.press("esc")
        b.until("gone", lambda s: not s["find"]["open"])
        seat.press("ctrl+f")
        found("pear", 0)
        seat.press("ctrl+a")
        seat.type("apple")
        found("apple", 12)
        # Another tab has other words. It closes, and F3 brings it back for that page.
        seat.press("ctrl+pagedown")
        b.until("other", lambda s: s["tabs"][s["active"]]["title"] == "other" and not s["find"]["open"])
        b.loaded()
        seat.press("f3")
        found("apple", 1)
        seat.click(*b.where(SHUT))
        b.until("gone again", lambda s: not s["find"]["open"])
        print("Count, next, previous, nothing found, Escape, another tab and F3 passed")
