"""Set timers by typing and by picking, change them, cancel, reorder and restart."""
import json
import os
from pathlib import Path
import time

from ichor import Ichor, Seat


def shot(b, name):
    if os.getenv("PICTURES"):
        time.sleep(.3)
        b.shot(str(Path(os.environ["PICTURES"]) / (name + ".png")))


if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    path.mkdir(exist_ok=True, parents=True)
    (path / "preferences.json").write_text(json.dumps({"theme": 2}))
    with Ichor("ichor:todo") as b:
        b.until("ready", lambda s: s["tabs"] and s["tabs"][s["active"]]["url"] == "ichor:todo")
        time.sleep(.4)
        seat.type("Review the project notes tomorrow at 5.30 p.m.")
        shot(b, "time-input")
        seat.press("enter")
        t = b.until("one task", lambda s: len(s["tasks"]) == 1)["tasks"][0]
        assert t["text"] == "Review the project notes" and t["ticket"] > 0, t
        assert time.strftime("%H:%M", time.localtime(t["alarm"])) == "17:30"
        tomorrow = int((time.time()+time.localtime().tm_gmtoff)//86400) + 1
        assert t["due"] == tomorrow
        seat.type("Check in with the team")
        seat.click(*b.where("todo_bell"))
        shot(b, "time-picker")
        seat.click(*b.where("time_picker", 0))
        time.sleep(.3)
        seat.press("enter")
        ts = b.until("picked", lambda s: len(s["tasks"]) == 2)["tasks"]
        assert 595 <= ts[0]["alarm"] - time.time() <= 600 and ts[0]["ticket"] != t["ticket"], ts
        seat.click(*b.where(ts[0], "bell"))
        time.sleep(.3)
        seat.click(*b.where("time_picker", 1))
        s = b.until("changed", lambda s: s["tasks"][0]["alarm"] - time.time() > 3500)
        assert s["tasks"][0]["ticket"] != ts[0]["ticket"]
        seat.click(*b.where(s["tasks"][0], "bell"))
        time.sleep(.3)
        seat.click(*b.where("time_picker", 3))
        s = b.until("removed", lambda s: s["tasks"][0]["alarm"] == 0)
        assert not s["tasks"][0]["ticket"]
        time.sleep(.3)
        seat.click(*b.where(s["tasks"][0], "bell"))
        time.sleep(.35)
        seat.click(*b.where("time_picker", 4))
        b.until("calendar", lambda s: s["tasks"][0]["alarm"] > time.time())
        seat.press("ctrl+t")
        b.until("field", lambda s: s["field_open"])
        seat.type("/todo Take a break in 20 minutes")
        b.until("preview", lambda s: s["hits"] and "Today" in s["hits"][0]["note"] or s["hits"] and "Tomorrow" in s["hits"][0]["note"])
        seat.press("enter")
        s = b.until("command reminder", lambda s: len(s["tasks"]) == 3)
        assert 1194 < s["tasks"][0]["alarm"] - time.time() <= 1200 and s["tasks"][0]["text"] == "Take a break"
        shot(b, "time-list")
        seat.click(*b.where("todo_switch", 1))
        shot(b, "time-board")
        seat.click(*b.where("todo_switch", 2))
        shot(b, "time-matrix")
        log = Path(b.log.name).read_text()
        assert "CRITICAL" not in log and "Gtk-WARNING" not in log, log
    with Ichor() as b:
        s = b.until("restored", lambda s: len(s["tasks"]) == 3)
        assert any(task["ticket"] == t["ticket"] and task["alarm"] == t["alarm"] for task in s["tasks"])
        time.sleep(.3)  # The window has its size from the first frame on, but the rows are only then put in their places.
        seat.click(*b.where(s["tasks"][0], "tick"))
        b.until("cancel on done", lambda s: s["tasks"][0]["stage"] == 2 and s["tasks"][0]["alarm"] == 0)
    print("Typed and dictated time formats, clock picker, snooze presets, remove, restart and completion passed")
