"""Run the actual desktop clock on a private Wayland display with its own Xwayland."""
from pathlib import Path
import json
import os
import subprocess
import time

from PIL import Image
from Xlib import X, display
from Xlib.ext import xtest
from ichor import Ichor, Seat


def wait_for(label, read, seconds=10):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        value = read()
        if value:
            return value
        time.sleep(.04)
    raise AssertionError(label)


def windows():
    entries = []
    for window in root.query_tree().children:
        try:
            if window.get_wm_name() == "Ichor reminder" and window.get_attributes().map_state == X.IsViewable:
                entries.append(window)
        except Exception:
            continue
    return entries


def click(action, proof=None):
    w = wait_for("alert appeared", windows)[0]
    def identity(window):
        try:
            return (window.id, window.get_full_property(d.intern_atom("_NET_WM_PID"), X.AnyPropertyType).value[0])
        except Exception:
            return None
    active = identity(w)
    assert active
    time.sleep(.4)
    g = w.get_geometry()
    assert abs(2 * g.x + g.width - screen.width_in_pixels) <= 2 and g.y < 64, g
    assert len(windows()) == 1, "one at a time"
    seen = []
    def drawn():
        buf = w.composite_name_window_pixmap().get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff)
        image = Image.frombytes("RGBA", (g.width, g.height), buf.data, "raw", "BGRA")
        colors = image.getcolors(1000000)
        seen.append((len(colors), max(colors), w.get_attributes().map_state))
        return image if len(colors) > 80 else None
    try:
        image = wait_for("the alert is painted", drawn)
    except AssertionError as e:
        raise AssertionError(f"{e}: {len(seen)} looks, first {seen[0]}, last {seen[-1]}, windows {[identity(x) for x in windows()]}, this one {active}")
    if proof and os.getenv("PICTURES"):
        image.save(Path(os.environ["PICTURES"]) / (proof + ".png"))
    x = g.x + g.width - {"done": 102, "snooze": 160, "close": 42}[action]
    xtest.fake_input(d, X.MotionNotify, x=x, y=g.y + g.height // 2)
    xtest.fake_input(d, X.ButtonPress, 1)
    xtest.fake_input(d, X.ButtonRelease, 1)
    d.sync()
    wait_for("alert left", lambda: active not in [identity(win) for win in windows()])


def action(ticket, what):
    path = home / "reminders.json"
    if path.exists():
        for item in json.loads(path.read_text()):
            if item["ticket"] == ticket:
                return item[what]
    return None


def add(b, words, n):
    seat.type(words)
    seat.press("enter")
    return b.until(words, lambda s: len(s["tasks"]) == n)["tasks"][0]


def start():
    return subprocess.Popen(["build/ichor-reminders"], stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    assert os.environ["XAUTHORITY"].startswith(os.environ["ICHOR_ROOT"] + "/run/"), "never interact with a real display"
    d = display.Display()
    screen = d.screen()
    root = screen.root
    seat = Seat()
    home = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    worker = start()
    try:
        with Ichor("ichor:todo") as b:
            # A click tells the window apart from one that is still coming up: keys pressed before that go nowhere.
            b.until("ready", lambda s: s["tabs"] and s["marks"]["frame"])
            seat.click(*b.where("todo_add"))
            time.sleep(.3)
            t = add(b, "Review the project notes in 3 seconds", 1)
            assert t["text"] == "Review the project notes", t
            assert t["alarm"] > time.time()
        assert b.process.poll() is not None
        assert worker.poll() is None, worker.returncode
        wait_for("closed browser reminder", windows)
        assert t["alarm"] <= time.time() < t["alarm"] + 3
        click("snooze", "island-snooze")
        upcoming = wait_for("snooze receipt", lambda: action(t["ticket"], "until"))
        assert 596 <= upcoming - time.time() <= 600
        worker.terminate()
        worker.wait(3)
        worker = start()
        with Ichor() as b:
            s = b.until("snoozed while closed", lambda s: s["tasks"] and s["tasks"][0]["alarm"] == upcoming)
            time.sleep(.4)
            assert not windows()
            seat.click(*b.where("todo_add"))
            t = add(b, "Plan the next release in 2 seconds", 2)
            click("done", "island-done")
            b.until("done while open", lambda s: s["tasks"][0]["stage"] == 2 and s["tasks"][0]["alarm"] == 0)
            time.sleep(.6)
            seat.click(*b.where("todo_add"))
            t = add(b, "Take a short walk in 2 seconds", 3)
            other = add(b, "Water the plants in 2 seconds", 4)
        click("done")
        click("done")
        for ticket in (t["ticket"], other["ticket"]):
            wait_for("done persisted while closed", lambda: action(ticket, "done"))
        with Ichor() as b:
            s = b.until("two closed completions", lambda s: sum(t["stage"] == 2 for t in s["tasks"]) == 3)
            time.sleep(.35)
            seat.click(*b.where("todo_add"))
            t = add(b, "Cancel this reminder in 2 seconds", 5)
            seat.click(*b.where(t, "gone"))
            b.until("deleted", lambda s: len(s["tasks"]) == 4)
        time.sleep(2.2)
        assert not windows() and worker.poll() is None
        assert (home / "reminders.json").stat().st_mode & 0o077 == 0
        assert "Review the project notes" not in (home / "reminders.json").read_text()
        # One that comes back every day, missed for three days: told once for all of them, then again at its time today.
        now = int(time.time())
        daily = {"id": 1, "text": "Water the plants", "every": 127, "alarm": now + 6 - 3 * 86400, "ticket": 71}
        # A task of Ichor's own is no alarm, only what came of it is news. Once.
        own = {"id": 2, "text": "Look at the weather", "ichor": True, "every": 127, "alarm": now - 50, "ticket": 72}
        (home / "todo.json").write_text(json.dumps({"tasks": [daily, own]}))
        click("done")
        assert time.time() < now + 6
        time.sleep(max(0, now + 5 - time.time()))
        assert not windows()
        click("close")
        assert time.time() >= now + 6
        own |= {"said": "It rains until noon.", "how": 1, "told": int(time.time())}
        (home / "todo.json").write_text(json.dumps({"tasks": [daily, own]}))
        click("close", "island-result")
        time.sleep(1)
        assert not windows() and action(72, "shown") == own["told"]
        print("Closed and open delivery, exact centering, concurrent reminders, snooze, done, deletion, restart, every day and results passed")
    finally:
        worker.terminate()
        worker.wait(4)
        d.close()
