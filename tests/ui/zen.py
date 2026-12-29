"""Zen mode, the sidebar on either side, and fullscreen, all with a real pointer and keyboard."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import RIGHT, Ichor, Seat

PAD = """<title>Pad</title><body style='margin:0'><textarea id=pad autofocus style='width:100vw;height:100vh;border:0'></textarea>
<script>addEventListener('mousedown', e => window.hit = [e.clientX, e.clientY]);
addEventListener('keydown', e => { if (e.key == 'F8') document.documentElement.requestFullscreen() })</script>"""

if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/preferences.json"
    size = lambda b: tuple(b.eval("[innerWidth, innerHeight]"))
    bars = lambda s: (s["side_visible"], s["bar_visible"])
    with site({"/": PAD}) as (url, log):
        with Ichor(url) as b:
            b.loaded()
            docked = size(b)
            for right in (False, True):
                near, far = (1279, 0) if right else (0, 1279)
                if right:
                    # A right click on the sidebar button lists the layouts: three widths, then left and right.
                    seat.click(*b.where("fold"), RIGHT)
                    time.sleep(.3)
                    for _ in range(4):
                        seat.press("down")
                    seat.press("enter")
                    b.until("on the right", lambda s: s["right"])
                    time.sleep(.2)
                    assert size(b) == docked and b.where("side")[0] > 1100, "the page only trades places with the sidebar"
                else:
                    assert b.where("side")[0] < 180

                seat.press("ctrl+alt+z")
                b.until("zen", lambda s: s["zen"] and bars(s) == (False, False))
                b.until("the whole window", lambda s: size(b) == (1280, 800))
                seat.click(640, 400)
                seat.press("ctrl+a")
                seat.type("one ")
                # The sidebar comes to the pointer. The page keeps its size and the keyboard.
                seat.move(near, 400)
                b.until("sidebar at its edge", lambda s: bars(s) == (True, False))
                assert size(b) == (1280, 800)
                seat.type("two ")
                seat.move(640, 400)
                b.until("sidebar gone", lambda s: bars(s) == (False, False))
                seat.move(far, 400)
                time.sleep(.3)
                assert bars(b.state) == (False, False), "the other edge is only an edge"
                # So does the top bar, and it stays while its menu is open.
                seat.move(640, 0)
                b.until("bar at the top", lambda s: bars(s) == (False, True))
                seat.type("three")
                assert b.eval("pad.value") == "one two three" and size(b) == (1280, 800)
                seat.press("f10")
                time.sleep(.3)
                seat.move(640, 500)
                time.sleep(1.2)
                assert bars(b.state)[1], "a bar with an open menu stays"
                seat.press("esc")
                time.sleep(.2)
                seat.move(640, 510)
                b.until("bar gone", lambda s: bars(s) == (False, False))
                # Called by a key, the sidebar waits for the next click, which the page still gets.
                seat.press("ctrl+s")
                b.until("sidebar by key", lambda s: s["side_visible"])
                seat.click(700, 333)
                b.until("sent away", lambda s: not s["side_visible"])
                assert b.eval("hit") == [700, 333]
                seat.press("ctrl+alt+z")
                b.until("back", lambda s: not s["zen"] and bars(s) == (True, True))
                b.until("same page size as before", lambda s: size(b) == docked)

            # F11 is the same without the setting. A page that takes the whole screen gets no bars at all.
            seat.press("f11")
            b.until("fullscreen", lambda s: bars(s) == (False, False) and size(b) == (1280, 800))
            seat.press("f11")
            b.until("window again", lambda s: bars(s) == (True, True) and size(b) == docked)
            seat.click(300, 300)
            seat.key(0xFFC5, True)
            seat.key(0xFFC5, False)
            b.until("video-like fullscreen", lambda s: bars(s) == (False, False) and size(b) == (1280, 800))
            seat.move(1279, 400)
            time.sleep(.3)
            seat.move(640, 0)
            time.sleep(.3)
            assert bars(b.state) == (False, False)
            seat.press("esc")
            b.until("back from it", lambda s: bars(s) == (True, True) and size(b) == docked)
            seat.press("ctrl+alt+z")
            b.until("zen before quitting", lambda s: s["zen"])
            b.log.flush()
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
        prefs = json.loads(path.read_text())
        assert prefs["zen"] and prefs["right"]
        with Ichor() as b:
            b.loaded()
            assert bars(b.state) == (False, False) and size(b) == (1280, 800)
    print("Zen mode, both sides, held menus, fullscreen and restart passed; page", docked, "to (1280, 800)")
