"""Tabs, pins, favorites and spaces, picked up with the pointer and put down somewhere else."""
import os
import time

from fixture import site
from ichor import Ichor, Seat

TAB, PIN, STAR = 0, 1, 2
SPACE = 0x10000000
SWITCHER = 37
HEAD, NEW, TABS, DOT = 1, 9, 10, 11


def middle(box):
    x, y, w, h = box
    return x + w / 2, y + h / 2


if __name__ == "__main__":
    seat = Seat()
    names = ["mail", "notes", "news", "music"]
    pages = {"/" + x: f"<title>{x}</title><h1>{x}</h1>" for x in names}
    with site(pages) as (url, log), Ichor(*[url + "/" + n for n in names]) as b:
        b.loaded()
        b.until("titles", lambda s: s["tabs"][s["active"]]["title"] == "mail")
        named = lambda name: next(t for t in b.state["tabs"] if t["url"].endswith("/" + name))
        row = lambda name: b.bounds(named(name), "row")
        order = lambda s, kind=TAB, space=1: [t["url"].rsplit("/", 1)[1] for t in s["tabs"] if t["kind"] == kind and t["space"] == space]
        place = lambda space, part: SPACE + space * 16 + part
        assert order(b.state) == names, b.state["tabs"]

        def drag(name, x, y, pause=None):
            seat.drag(middle(row(name)), (x, y), pause)

        # Down the list, and up again.
        x, y, w, h = row("news")
        drag("mail", x + w / 2, y + h - 4)
        b.until("moved down", lambda s: order(s) == ["notes", "news", "mail", "music"])
        x, y, w, h = row("notes")
        drag("music", x + w / 2, y + 4)
        b.until("moved up", lambda s: order(s) == ["music", "notes", "news", "mail"])
        # Below everything means last.
        x, y, w, h = row("mail")
        drag("music", x + w / 2, y + h + 120)
        b.until("last", lambda s: order(s) == ["notes", "news", "mail", "music"])
        # A click is still a click, and nothing was loaded again.
        seat.click(*middle(row("news")))
        b.until("news in front", lambda s: s["tabs"][s["active"]]["title"] == "news")
        assert log.count("/mail") == 1 and b.eval("document.title") == "news"

        # There are no pins and favorites yet. While something is in the hand, two places offer themselves, and nothing moves.
        pictures = os.environ.get("PICTURES")
        before = row("mail")

        def look():
            assert row("mail") == before
            if pictures:
                b.shot(pictures + "/carry.png")

        seat.drag(middle(row("news")), b.where(place(1, NEW)), look)
        b.until("pinned", lambda s: order(s, PIN) == ["news"])
        seat.drag(middle(row("mail")), b.where(place(1, HEAD)))
        b.until("a favorite", lambda s: order(s, STAR, 0) == ["mail"])
        # A second favorite in front of the first, a second pin under the first.
        x, y, w, h = row("mail")
        drag("music", x + 6, y + h / 2)
        b.until("two favorites", lambda s: order(s, STAR, 0) == ["music", "mail"])
        x, y, w, h = row("news")
        drag("notes", x + w / 2, y + h - 4)
        b.until("two pins", lambda s: order(s, PIN) == ["news", "notes"] and not order(s))
        # And one back into the list.
        x, y, w, h = b.bounds(place(1, TABS))
        drag("music", x + w / 2, y + 60)
        b.until("open again", lambda s: order(s) == ["music"] and order(s, STAR, 0) == ["mail"])
        assert named("music")["home"] == ""

        # Onto the sign of another space.
        seat.press("ctrl+l")
        seat.type("/space Work")
        seat.press("enter")
        b.until("Work", lambda s: s["spaces"][s["space"]]["name"] == "Work")
        work = b.state["spaces"][1]["id"]
        seat.press("alt+1")
        b.until("home", lambda s: s["space"] == 0)
        time.sleep(.4)
        seat.drag(middle(row("music")), b.where(place(work, DOT)))
        b.until("in Work", lambda s: order(s, TAB, work) == ["music"] and s["space"] == 0)
        # The spaces themselves.
        x, y, w, h = b.bounds(place(1, DOT))
        seat.drag(b.where(place(work, DOT)), (x + 3, y + h / 2))
        s = b.until("Work first", lambda s: [p["id"] for p in s["spaces"]] == [work, 1])
        assert s["space"] == 1
        print("Reorder, pin, favorite, another space and the order of spaces, all by dragging, passed")
