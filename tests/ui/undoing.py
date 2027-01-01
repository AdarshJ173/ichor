"""Ctrl+Z on the To-do page takes back whatever was done last, step by step, and Ctrl+Shift+Z does it again. Delete works on
the task under the keyboard. Typing keeps its own undo, and a web page keeps its keys."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import TODO, Ichor, Seat
from todo import BOARD, DOING, DONE, task

KEYS = """<title>Keys</title><style>*{margin:0;font:16px sans-serif}textarea,input,div,p{position:fixed;left:0;width:300px;height:30px}</style>
<textarea></textarea><input style='top:100px'><div contenteditable style='top:150px'></div><p style='top:200px'><b style='font-weight:bold'>bold</b></p>"""


if __name__ == "__main__":
    seat = Seat()
    with site({"/": KEYS}) as (url, _), Ichor(url + "/") as b:
        b.loaded()
        b.ask("open ichor:todo")
        b.until("the page", lambda s: s["tabs"][s["active"]]["url"] == "ichor:todo")
        time.sleep(.3)

        def names():
            return [t["text"] for t in b.state["tasks"]]

        def until(*want):
            b.until(want, lambda s: [t["text"] for t in s["tasks"]] == list(want))
            time.sleep(.05)

        for text in ("one", "two", "three", "four"):
            seat.click(*b.where("todo_add"))
            seat.type(text)
            seat.press("enter")
        until("four", "three", "two", "one")

        # While something is typed, the keys belong to the words.
        seat.type("abc")
        seat.press("ctrl+z")
        seat.press("delete")
        time.sleep(.1)
        assert len(names()) == 4
        for _ in range(3):
            seat.press("ctrl+z")
        time.sleep(.1)
        seat.press("ctrl+a")
        seat.press("backspace")

        # Delete on the task under the keyboard, and on with the next one.
        seat.click(*b.where(task(b.state, "three"), "face"))
        seat.press("esc")
        time.sleep(.2)
        seat.press("delete")
        until("four", "two", "one")
        seat.press("delete")
        until("four", "one")
        seat.press("ctrl+z")
        until("four", "two", "one")
        seat.press("ctrl+z")
        until("four", "three", "two", "one")
        seat.press("ctrl+shift+z")
        until("four", "two", "one")
        seat.press("ctrl+z")
        until("four", "three", "two", "one")

        # A tick, other words and another place, all back in turn.
        seat.click(*b.where(task(b.state, "one"), "tick"))
        b.until("done", lambda s: task(s, "one")["stage"] == DONE)
        seat.click(*b.where(task(b.state, "two"), "face"))
        time.sleep(.2)
        seat.press("ctrl+a")
        seat.type("zwei !")
        seat.press("enter")
        b.until("reworded", lambda s: any(t["text"] == "zwei" and t["important"] for t in s["tasks"]))
        seat.click(*b.where("todo_switch", BOARD))
        b.until("the board", lambda s: s["todo_view"] == BOARD)
        time.sleep(.3)
        x, y, _, _ = b.bounds(task(b.state, "four"), "row")
        left, top, width, _ = b.bounds("place", BOARD * 4 + 1)
        seat.drag((x + 60, y + 14), (left + width / 2, top + 10))
        b.until("moved", lambda s: task(s, "four")["stage"] == DOING)
        time.sleep(.3)
        for what, test in (("four is back", lambda s: task(s, "four")["stage"] == 0 and s["tasks"][0]["text"] == "four"),
                           ("the old words", lambda s: any(t["text"] == "two" and not t["important"] for t in s["tasks"])),
                           ("not done", lambda s: task(s, "one")["stage"] == 0 and task(s, "one")["done"] == 0)):
            seat.press("ctrl+z")
            b.until(what, test)
        for _ in range(3):
            seat.press("ctrl+y")
        b.until("all done again", lambda s: task(s, "four")["stage"] == DOING and task(s, "zwei")["important"] and task(s, "one")["stage"] == DONE)

        # The button under a deletion takes back that one, whatever came after it. Then the keys go on with the one before.
        seat.click(*b.where(task(b.state, "three"), "gone"))
        b.until("deleted", lambda s: len(s["tasks"]) == 3)
        seat.click(*b.where(task(b.state, "four"), "tick"))
        b.until("ticked", lambda s: task(s, "four")["stage"] == DONE)
        b.ask(f"click {TODO + 0x11}")
        b.until("back", lambda s: len(s["tasks"]) == 4 and task(s, "three")["stage"] == 0 and task(s, "four")["stage"] == DONE)
        seat.press("ctrl+z")
        b.until("unticked", lambda s: task(s, "four")["stage"] == DOING and len(s["tasks"]) == 4)
        seat.click(*b.where(task(b.state, "three"), "gone"))
        b.until("deleted", lambda s: len(s["tasks"]) == 3)
        seat.press("ctrl+z")
        b.until("back", lambda s: len(s["tasks"]) == 4)
        # New work ends the way forward.
        seat.click(*b.where("todo_add"))
        seat.type("five")
        seat.press("enter")
        b.until("added", lambda s: len(s["tasks"]) == 5)
        seat.press("ctrl+shift+z")
        time.sleep(.2)
        assert len(names()) == 5
        seat.press("ctrl+z")
        b.until("not added", lambda s: "five" not in [t["text"] for t in s["tasks"]])
        time.sleep(.5)
        saved = json.loads((Path(os.environ["XDG_DATA_HOME"]) / "ichor/todo.json").read_text())
        assert [t["text"] for t in saved["tasks"]] == names()

        # In the fields of a web page the same keys take back typing, and pasting without its looks works too.
        seat.press("ctrl+1")
        b.until("the page", lambda s: s["tabs"][s["active"]]["title"] == "Keys")
        left, top, _, _ = b.bounds(b.tab, "view")
        for y, what in ((20, "textarea.value"), (115, "input.value"), (165, "div.innerHTML")):
            tag, part = what.split(".")
            value = lambda: b.eval(f"document.querySelector('{tag}').{part}")
            seat.click(left + 200, top + y)
            seat.type("xy")
            for keys, want in (("ctrl+z", ""), ("ctrl+shift+z", "xy"), ("ctrl+z", ""), ("ctrl+y", "xy")):
                seat.press(keys)
                b.until(f"{keys} in {tag}", lambda _: value().replace("<br>", "") == want)
        time.sleep(.5)
        seat.double(left + 20, top + 215)
        seat.press("ctrl+c")
        time.sleep(.2)
        seat.click(left + 200, top + 165)
        seat.press("end")
        seat.press("ctrl+shift+v")
        # The engine puts a space before a whole word.
        b.until("pasted plain", lambda _: value() == "xy&nbsp;xybold")
        # One with an undo of its own keeps it.
        b.eval("onkeydown=e=>{if(e.ctrlKey&&e.key=='z'){e.preventDefault();document.title='Its own'}},1")
        seat.press("ctrl+z")
        b.until("heard", lambda s: s["tabs"][s["active"]]["title"] == "Its own")
        time.sleep(.2)
        assert value() == "xy&nbsp;xybold" and len(names()) == 4
    print("Undo and redo of tasks: added, ticked, reworded, moved and deleted, with the keyboard going on to the next one, and typing on web pages")
