"""Commands in the address field and the To-do page: write tasks down, tick, change, drag them around in all three
views, take a deletion back, restart. A web page can't get at any of it."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import RIGHT, Ichor, Seat

LIST, BOARD, MATRIX = 0, 1, 2
OPEN, DOING, DONE = 0, 1, 2
PAGES = {
    "/": "<title>Plain</title><p>A page.",
    "/trick": "<title>Trick</title><style>a,button{display:block;width:600px;height:100px;font-size:30px}</style>"
              "<a id=a href='ichor:todo'>tasks</a><a id=b href='ichor:todo' target=_blank>tasks</a><button onclick=\"window.open('ichor:todo')\">tasks</button>",
}


def own(s):
    return [t for t in s["tabs"] if t["url"] == "ichor:todo"]


def task(s, text):
    return next(t for t in s["tasks"] if t["text"] == text)


if __name__ == "__main__":
    seat = Seat()
    pictures = os.environ.get("PICTURES")
    home = Path(os.environ["XDG_DATA_HOME"]) / "ichor"

    def field(b, text):
        seat.press("ctrl+t")
        b.until("field", lambda s: s["field_open"])
        seat.type(text)

    def view(b, number):
        seat.click(*b.where("todo_switch", number))
        b.until(f"view {number}", lambda s: s["todo_view"] == number)
        time.sleep(.2)

    def drag(b, text, view_number, group, below=0):
        """Drags a card into a place of the view on screen, `below` pixels under its top."""
        x, y, width, height = b.bounds(task(b.state, text), "row")
        left, top, w, h = b.bounds("place", view_number * 4 + group)
        seat.drag((x + 60, y + 14), (left + w / 2, top + below + 10))

    with site(PAGES) as (url, log):
        with Ichor(url + "/") as b:
            b.loaded()

            # A slash lists the commands; the arrows go around, Tab completes.
            field(b, "/")
            s = b.until("all commands", lambda s: len(s["hits"]) >= 15 and {"/bookmarks", "/flags"} <= {h["title"] for h in s["hits"]} and s["hits"][-1]["title"] == "/settings" and s["hit"] == 0)
            seat.press("down")
            b.until("the second", lambda s: s["hit"] == 1)
            seat.press("up")
            seat.press("up")
            b.until("around the end", lambda s: s["hit"] == len(s["hits"]) - 1)
            seat.type("to")
            b.until("one left", lambda s: [h["title"] for h in s["hits"]] == ["/todo"])
            seat.press("tab")
            seat.type("buy milk tomorrow !")
            s = b.until("what it will do", lambda s: s["hits"] and s["hits"][0]["title"] == "Add “buy milk”")
            assert s["hits"][0]["note"] == "Tomorrow  ·  Important", s["hits"]
            seat.press("enter")
            s = b.until("written down from anywhere", lambda s: len(s["tasks"]) == 1 and not s["field_open"])
            assert len(s["tabs"]) == 1 and not s["hits"], "adding a task opens no tab"
            today = int((time.time() + time.localtime().tm_gmtoff) // 86400)
            milk = task(s, "buy milk")
            assert milk["due"] == today + 1 and milk["important"] and not milk["urgent"], milk

            # A slash in the middle of words or an unknown command is no accident waiting to happen.
            field(b, "/nothing")
            seat.press("enter")
            time.sleep(.15)
            assert b.state["field_open"] and len(b.state["tabs"]) == 1
            seat.press("esc")
            b.until("closed", lambda s: not s["field_open"])

            # The page itself.
            field(b, "/todo")
            seat.press("enter")
            s = b.until("tasks on screen", lambda s: own(s) and s["tabs"][s["active"]]["url"] == "ichor:todo")
            time.sleep(.3)
            for line in ("water the plants today", "call the bank friday !!", "fix the bike"):
                seat.type(line)
                seat.press("enter")
            s = b.until("three more", lambda s: len(s["tasks"]) == 4)
            bank = task(s, "call the bank")
            # A bare weekday means its next occurrence, even when today is Friday.
            friday = today + ((4 - time.localtime().tm_wday) % 7 or 7)
            assert bank["important"] and bank["urgent"] and bank["due"] == friday, bank
            assert task(s, "water the plants")["due"] == today and task(s, "fix the bike")["due"] == 0
            if pictures:
                time.sleep(.3)
                b.shot(pictures + "/list.png")

            # Ticking strikes it out, and takes it back.
            seat.click(*b.where(task(s, "water the plants"), "tick"))
            b.until("done", lambda s: task(s, "water the plants")["stage"] == DONE)
            time.sleep(.6)
            low = b.where(task(s, "water the plants"), "tick")
            assert low[1] > b.where(task(s, "fix the bike"), "tick")[1], "done tasks go to the bottom"
            seat.click(*low)
            b.until("open again", lambda s: task(s, "water the plants")["stage"] == OPEN)
            time.sleep(.6)

            # Changing the words in place. A day typed at the end counts, one that was there stays.
            seat.click(*b.where(bank, "face"))
            b.until("changing", lambda s: s["editing"] == bank["id"])
            seat.type("call the big bank")
            seat.press("enter")
            s = b.until("changed", lambda s: s["tasks"] and any(t["text"] == "call the big bank" for t in s["tasks"]) and s["editing"] == 0)
            assert task(s, "call the big bank")["due"] == bank["due"]
            seat.click(*b.where(bank, "face"))
            b.until("changing", lambda s: s["editing"] == bank["id"])
            seat.type("oops")
            seat.press("esc")
            b.until("left as it was", lambda s: s["editing"] == 0)
            time.sleep(.1)
            task(b.state, "call the big bank")
            seat.click(*b.where(bank, "face"))
            b.until("changing", lambda s: s["editing"] == bank["id"])
            seat.type("call them today")
            seat.click(*b.where("todo_add"))
            s = b.until("kept on leaving", lambda s: s["editing"] == 0 and any(t["text"] == "call them" for t in s["tasks"]))
            assert task(s, "call them")["due"] == today and task(s, "call them")["urgent"]

            # The list: from today to any time, which takes the day away.
            drag(b, "call them", LIST, 2)
            b.until("no day any more", lambda s: task(s, "call them")["due"] == 0)

            # The board.
            view(b, BOARD)
            drag(b, "fix the bike", BOARD, 1)
            b.until("doing", lambda s: task(s, "fix the bike")["stage"] == DOING)
            drag(b, "buy milk", BOARD, 1)
            b.until("both", lambda s: task(s, "buy milk")["stage"] == DOING)
            time.sleep(.2)
            assert b.where(milk, "row")[1] < b.where(task(b.state, "fix the bike"), "row")[1], "dropped at the top, it is on top"
            # Within a column, below the other one.
            x, y, w, h = b.bounds("place", BOARD * 4 + 1)
            bike = b.bounds(task(b.state, "fix the bike"), "row")
            top = b.bounds(milk, "row")
            seat.drag((top[0] + 60, top[1] + 14), (x + w / 2, bike[1] + bike[3] + 30), pictures and (lambda: b.shot(pictures + "/drag.png")))
            time.sleep(.3)
            assert b.where(milk, "row")[1] > b.where(task(b.state, "fix the bike"), "row")[1], "dropped below, it is below"
            drag(b, "fix the bike", BOARD, 2)
            b.until("dropped on done", lambda s: task(s, "fix the bike")["stage"] == DONE)
            # The plus of a column decides where the next one goes, once.
            seat.click(*b.where("place_plus", BOARD * 4 + 1))
            seat.type("paint the fence")
            seat.press("enter")
            b.until("straight to doing", lambda s: any(t["text"] == "paint the fence" and t["stage"] == DOING for t in s["tasks"]))
            if pictures:
                time.sleep(.3)
                b.shot(pictures + "/board.png")

            # The matrix shows the same tasks; a corner changes both marks.
            view(b, MATRIX)
            drag(b, "water the plants", MATRIX, 0)
            b.until("do first", lambda s: task(s, "water the plants")["important"] and task(s, "water the plants")["urgent"])
            drag(b, "water the plants", MATRIX, 3)
            b.until("later", lambda s: not task(s, "water the plants")["important"] and not task(s, "water the plants")["urgent"])
            if pictures:
                time.sleep(.3)
                b.shot(pictures + "/matrix.png")

            # The menu of a card: the second day is tomorrow.
            seat.click(*b.where(task(b.state, "water the plants"), "face"), RIGHT)
            time.sleep(.25)
            seat.press("down")
            if pictures:
                b.shot(pictures + "/menu.png")
            seat.press("enter")
            b.until("moved to tomorrow", lambda s: task(s, "water the plants")["due"] == today + 1)
            time.sleep(.2)

            # Deleting.
            seat.click(*b.where(task(b.state, "paint the fence"), "gone"))
            b.until("deleted", lambda s: len(s["tasks"]) == 4)
            time.sleep(.4)
            if pictures:
                b.shot(pictures + "/toast.png")
            page = b.bounds("side")
            seat.click(page[2] + (1280 - page[2]) / 2 + 17, 753)
            b.until("back where it was", lambda s: len(s["tasks"]) == 5 and task(s, "paint the fence")["stage"] == DOING)
            seat.click(*b.where(task(b.state, "paint the fence"), "gone"))
            b.until("deleted again", lambda s: len(s["tasks"]) == 4)
            before = {t["text"]: t for t in b.state["tasks"]}

        # Everything is there the next time, without loading anything until somebody looks.
        saved = json.loads((home / "todo.json").read_text())
        assert {t["text"] for t in saved["tasks"]} == set(before) and saved["view"] == MATRIX
        with Ichor() as b:
            s = b.until("the tab is back", lambda s: own(s) and s["marks"]["frame"])
            assert s["tabs"][s["active"]]["url"] == "ichor:todo"
            s = b.until("tasks are back", lambda s: len(s["tasks"]) == 4)
            assert {t["text"]: (t["stage"], t["due"], t["important"]) for t in s["tasks"]} == {k: (t["stage"], t["due"], t["important"]) for k, t in before.items()}

            # Web pages can neither open it nor pass for it.
            b.ask(f"open {url}/trick")
            b.loaded()
            time.sleep(.2)
            x, y = b.where("address")
            for spot in (110, 210, 310):
                tabs = len(b.state["tabs"])
                seat.click(500, spot)
                time.sleep(.3)
                s = b.state
                assert len(own(s)) == 1 and s["tabs"][s["active"]]["url"] != "ichor:todo", s["tabs"]
                seat.press("esc")
                time.sleep(.1)

        # A damaged file is kept, not written over.
        (home / "todo.json").write_text('{"tasks": [{"id": 1, "te')
        with Ichor() as b:
            b.loaded()
            field(b, "/todo start over")
            seat.press("enter")
            b.until("a new list", lambda s: [t["text"] for t in s["tasks"]] == ["start over"])
        kept = list(home.glob("todo.json.kept-*"))
        assert len(kept) == 1 and kept[0].read_text().startswith('{"tasks": [{"id": 1'), kept

        # A private window has no tasks of its own and doesn't show yours.
        with Ichor("--private", url + "/") as b:
            b.loaded()
            field(b, "/todo")
            seat.press("enter")
            time.sleep(.3)
            assert not own(b.state) and not b.state["tasks"]
    print("commands, three views, drag and drop, restart, a damaged file and a page that tries to get in")
