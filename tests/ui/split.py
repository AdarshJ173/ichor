"""Two pages side by side: by dragging, by the address field, from menus; turning to one, pulling the line, closing, restarting."""
import os
import time
from pathlib import Path

from fixture import site
from ichor import Ichor, Seat

LEFT, RIGHT = 219, 220
VIEW = lambda tab: tab["key"] * 16

if __name__ == "__main__":
    seat = Seat()
    pictures = os.environ.get("PICTURES")
    text = "<p>Words and more words to read on this page.</p>" * 30
    pages = {"/" + x: f"<title>{x}</title><body style='background:{c};font:20px sans-serif;padding:20px'><h1>{x}</h1><a id=l href=/four>four</a>{text}"
             for x, c in {"one": "#fde9d9", "two": "#dcefe3", "three": "#e3e6fa", "four": "#fbf3c4"}.items()}
    with site(pages) as (url, log):
        with Ichor(url + "/one", url + "/two", url + "/three") as b:
            tab = lambda title, s=None: next(t for t in (s or b.state)["tabs"] if t["title"] == title)
            names = lambda s: [t["title"] for t in s["tabs"]]
            front = lambda s: s["tabs"][s["active"]]["title"] if s["active"] < len(s["tabs"]) else ""
            aside = lambda s: next((t["title"] for t in s["tabs"] if t["key"] == s["aside"]), "")
            for i in (1, 2, 0):
                b.ask(f"show {i}")
                b.until("loaded", lambda s: not s["tabs"][i]["loading"] and s["tabs"][i]["title"] in ("one", "two", "three"))
            time.sleep(.3)
            whole = b.bounds(VIEW(tab("one")))

            # Dropped on the right half: "three" stands beside "one", and their rows stand together.
            x, y, w, h = whole
            seat.drag(b.where(tab("three"), "row"), (x + w * .8, y + h / 2), pictures and (lambda: b.shot(pictures + "/split-drag.png")))
            s = b.until("beside", lambda s: front(s) == "three" and aside(s) == "one")
            assert names(s) == ["one", "three", "two"], names(s)
            one, three = b.bounds(VIEW(tab("one"))), b.bounds(VIEW(tab("three")))
            assert abs(one[2] - three[2]) <= 2 and three[0] == one[0] + one[2] + 8 and one[2] < w / 2, (one, three, whole)
            if pictures:
                seat.move(700, 790)
                time.sleep(.3)
                b.shot(pictures + "/split.png")

            # A click on the other page makes it the one in front, without moving anything.
            seat.click(one[0] + 200, one[1] + 400)
            b.until("turned to one", lambda s: front(s) == "one" and aside(s) == "three")
            assert b.bounds(VIEW(tab("one"))) == one and log.count("/one") == 1
            seat.press("ctrl+l")
            b.until("its address", lambda s: s["field_open"])
            seat.press("esc")

            # The line can be pulled, and stays there.
            seat.drag((three[0] - 4, y + h / 2), (three[0] - 154, y + h / 2))
            time.sleep(.3)
            pulled = b.bounds(VIEW(tab("one")))
            assert abs(one[2] - pulled[2] - 150) < 8, (one, pulled)

            # Another tab hides both, coming back shows both as they were.
            seat.click(*b.where(tab("two"), "row"))
            b.until("two alone", lambda s: front(s) == "two" and not s["aside"])
            assert b.bounds(VIEW(tab("two"))) == whole
            seat.click(*b.where(tab("three"), "row"))
            b.until("both again", lambda s: front(s) == "three" and aside(s) == "one")
            time.sleep(.2)
            assert abs(b.bounds(VIEW(tab("one")))[2] - pulled[2]) <= 1

            # Dropped on the left half, "two" takes the place of "one".
            seat.drag(b.where(tab("two"), "row"), (x + w * .1, y + h / 2))
            s = b.until("two instead", lambda s: front(s) == "two" and aside(s) == "three")
            assert names(s) == ["one", "two", "three"] and len(s["pairs"]) == 1, (names(s), s["pairs"])

            # Closing one leaves the other with the whole window.
            seat.press("ctrl+w")
            b.until("three alone", lambda s: front(s) == "three" and not s["aside"] and not s["pairs"])
            time.sleep(.2)
            assert b.bounds(VIEW(tab("three"))) == whole

            # The shortcut asks what goes beside it, and knows open tabs and own pages.
            seat.press("ctrl+alt+v")
            b.until("asked", lambda s: s["field_open"])
            time.sleep(.2)
            seat.type("one")
            b.until("offered", lambda s: any(h["note"] == "Switch to tab" for h in s["hits"]))
            while b.state["hits"][b.state["hit"]]["note"] != "Switch to tab":
                seat.press("down")
            seat.press("enter")
            b.until("one beside three", lambda s: front(s) == "one" and aside(s) == "three")
            seat.press("ctrl+alt+v")
            b.until("apart", lambda s: front(s) == "one" and not s["aside"] and len(s["tabs"]) == 2)
            seat.press("ctrl+t")
            time.sleep(.2)
            seat.type("/split /todo")
            time.sleep(.1)
            seat.press("esc")
            seat.press("ctrl+alt+v")
            time.sleep(.2)
            seat.type("/todo")
            seat.press("enter")
            s = b.until("tasks beside one", lambda s: front(s) == "To-do" and aside(s) == "one")
            time.sleep(.4)
            if pictures:
                b.shot(pictures + "/split-todo.png")
            seat.type("Buy bread")
            seat.press("enter")
            b.until("a task", lambda s: [t["text"] for t in s["tasks"]] == ["Buy bread"])

            # Both come back after a restart, divided as before.
            seat.drag((b.bounds(VIEW(tab("one")))[0] + b.bounds(VIEW(tab("one")))[2] + 4, y + h / 2), (x + w * .7, y + h / 2))
            time.sleep(.5)
            wide = b.bounds(VIEW(tab("one")))[2]
            pairs = b.state["pairs"]
        with Ichor() as b:
            b.until("both after a restart", lambda s: front(s) == "To-do" and aside(s) == "one")
            b.until("one is there", lambda s: not tab("one", s)["loading"])
            time.sleep(.4)
            assert abs(b.bounds(VIEW(tab("one")))[2] - wide) <= 2, (b.bounds(VIEW(tab("one"))), wide, pairs, b.state["pairs"])
            b.log.flush()
            said = Path(b.log.name).read_text()
            assert "CRITICAL" not in said and "Gtk-WARNING" not in said, said
    print("Dragging, turning, pulling, replacing, closing, the shortcut, tasks beside a page and a restart passed")
