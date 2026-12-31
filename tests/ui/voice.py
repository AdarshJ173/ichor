"""Real clicks and audio through a dedicated monitor source with no hardware attached."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from ichor import Ichor, Seat


def mic(b, seat, field):
    x, y, w, h = b.bounds(field)
    seat.click(x + w - 14, y + h / 2)


def shot(b, name):
    if os.getenv("PICTURES"):
        time.sleep(.2)
        b.shot(str(Path(os.environ["PICTURES"]) / (name + ".png")))


if __name__ == "__main__":
    if os.environ.get("PULSE_SOURCE") != "ichor_test.monitor":
        os.execv("tools/test-sound.sh", ["tools/test-sound.sh", sys.executable, __file__])
    assert os.environ["PULSE_SERVER"] == "unix:" + os.environ["ICHOR_ROOT"] + "/run/pulse/native"
    assert subprocess.check_output(["pactl", "list", "short", "sources"], text=True).split()[1] == "ichor_test.monitor"
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    path.mkdir(exist_ok=True, parents=True)
    (path / "preferences.json").write_text(json.dumps({"theme": 2}))
    with Ichor("ichor:todo") as b:
        b.until("tasks", lambda s: s["tabs"] and s["tabs"][s["active"]]["url"] == "ichor:todo")
        # Initial layout can finish before the compositor assigns keyboard focus.
        # Focus the visible entry and wait for each submission to reach the list.
        seat.click(*b.where("todo_add"))
        lines = ("Prepare the demo tomorrow !", "Send the agenda today !!", "Water the plants")
        for count, words in enumerate(lines, 1):
            seat.type(words)
            seat.press("enter")
            b.until("task written", lambda s: len(s["tasks"]) == count)
        shot(b, "voice-add")
        mic(b, seat, "todo_add")
        time.sleep(.45)
        shot(b, "voice-permission")
        seat.press("enter")
        b.until("input connected", lambda s: s["mic"] == 2)
        shot(b, "voice-record")
        seat.press("esc")
        b.until("cancelled", lambda s: not s["mic"])
        assert b.state["prefs"]["voice_consent"] and len(b.state["tasks"]) == 3
        for view in (1, 2, 0):
            seat.click(*b.where("todo_switch", view))
            b.until("switched", lambda s: s["todo_view"] == view)
            time.sleep(.25)
            seat.click(*b.where("todo_add"))
            seat.press("ctrl+shift+m")
            b.until("recording", lambda s: s["mic"] == 2)
            shot(b, f"voice-{view}")
            seat.type("a")
            b.until("typing cancelled capture", lambda s: s["mic"] == 0)
            seat.press("backspace")
        if len(sys.argv) > 1:
            mic(b, seat, "todo_add")
            b.until("listening", lambda s: s["mic"] == 2)
            subprocess.run(["paplay", sys.argv[1]], check=True, timeout=15)
            time.sleep(.3)
            mic(b, seat, "todo_add")
            start = time.monotonic()
            b.until("transcribing", lambda s: s["mic"] == 3)
            b.until("reply", lambda s: s["mic"] == 0, seconds=29)
            print("Stop to transcript", round(time.monotonic()-start, 3), flush=True)
            shot(b, "voice-ready")
            assert len(b.state["tasks"]) == 3, "review first"
            seat.press("enter")
            b.until("saved", lambda s: len(s["tasks"]) == 4)
            print("New task", b.state["tasks"][0], flush=True)
            assert "project notes" in b.state["tasks"][0]["text"].lower()
            t = b.state["tasks"][0]
            assert t["ticket"] and time.strftime("%H:%M", time.localtime(t["alarm"])) == "17:30"
            saved = json.loads((path / "todo.json").read_text())["tasks"][0]
            assert saved["alarm"] == t["alarm"] and saved["ticket"] == t["ticket"]
        seat.press("ctrl+t")
        b.until("field", lambda s: s["field_open"])
        seat.press("ctrl+shift+m")
        b.until("recording in the address field", lambda s: s["mic"] == 2)
        seat.press("esc")
        b.until("discarded, field still open", lambda s: not s["mic"] and s["field_open"])
        seat.press("ctrl+shift+n")
        time.sleep(.25)
        seat.press("ctrl+shift+m")
        time.sleep(.25)
        assert not b.state["mic"]
        b.log.flush()
        warnings = Path(b.log.name).read_text()
        assert "CRITICAL" not in warnings and "Gtk-WARNING" not in warnings, warnings
    print("Microphone permission, cancel, typing, all task views, normal and private fields passed")
