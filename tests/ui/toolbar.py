"""Address and buttons inside the sidebar, on both sides, and pulling the sidebar wider and narrower."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import LEFT, RIGHT, Ichor, Seat

size = lambda b: tuple(b.eval("[innerWidth, innerHeight]"))


def drag(seat, x, to, y=600):
    """Pulls something sideways like a person does: press, several moves, release."""
    seat.move(x, y)
    time.sleep(.05)
    seat._session("NotifyPointerButton", "(ib)", LEFT, True)
    for i in range(1, 9):
        seat._session("NotifyPointerMotionRelative", "(dd)", (to - x) / 8, 0.0)
        time.sleep(.02)
    seat._session("NotifyPointerButton", "(ib)", LEFT, False)
    time.sleep(.1)


if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/preferences.json"
    config = Path(os.environ["XDG_CONFIG_HOME"]) / "gtk-4.0"
    config.mkdir(parents=True)
    (config / "settings.ini").write_text("[Settings]\ngtk-decoration-layout=appmenu:close\n")
    pages = {"/": "<title>One</title><a href=/two>two</a>", "/two": "<title>Two</title>"}
    with site(pages) as (url, log):
        with Ichor(url) as b:
            b.loaded()
            assert size(b) == (1050, 758)
            # A right click on the sidebar button, then the last of the seven layouts.
            seat.click(*b.where("fold"), RIGHT)
            time.sleep(.3)
            for _ in range(6):
                seat.press("down")
            seat.press("enter")
            b.until("no top bar", lambda s: s["together"] and not s["bar_visible"] and size(b) == (1050, 800))
            for right in (False, True):
                if right:
                    seat.press("ctrl+,")
                    time.sleep(.4)
                    seat.press("esc")
                    time.sleep(.3)
                    seat.click(*b.where("fold"), RIGHT)
                    time.sleep(.3)
                    for _ in range(4):
                        seat.press("down")
                    seat.press("enter")
                    b.until("on the right", lambda s: s["right"])
                    time.sleep(.2)
                    assert size(b) == (1050, 800)
                inside = (lambda x: x > 1050) if right else (lambda x: x < 230)
                near = 1279 if right else 0
                parts = ("fold", "back", "forward", "reload", "address")
                assert all(inside(b.where(p)[0]) for p in parts), [b.where(p) for p in parts]
                # They still do their work from there.
                seat.click(*b.where("address"))
                b.until("field", lambda s: s["field_open"])
                seat.type(url + "/two")
                seat.press("enter")
                b.until("there", lambda s: s["tabs"][0]["title"] == "Two" and not s["tabs"][0]["loading"])
                seat.click(*b.where("back"))
                b.until("back", lambda s: s["tabs"][0]["title"] == "One" and not s["tabs"][0]["loading"])
                seat.click(*b.where("forward"))
                b.until("forward", lambda s: s["tabs"][0]["title"] == "Two" and not s["tabs"][0]["loading"])
                seat.click(*b.where("back"))
                b.until("back again", lambda s: s["tabs"][0]["title"] == "One")
                # In Zen mode one edge brings everything, and the top edge has nothing to bring.
                seat.press("ctrl+alt+z")
                b.until("the whole window", lambda s: size(b) == (1280, 800))
                seat.move(640, 0)
                time.sleep(.35)
                assert not b.state["bar_visible"] and not b.state["side_visible"]
                seat.move(near, 400)
                b.until("sidebar", lambda s: s["side_visible"] and not s["bar_visible"])
                assert all(inside(b.where(p)[0]) for p in parts)
                seat.move(640, 400)
                b.until("gone", lambda s: not s["side_visible"])
                # The menu brings the bar it hangs from.
                seat.press("f10")
                b.until("menu in the sidebar", lambda s: s["side_visible"])
                time.sleep(.3)
                seat.press("esc")
                b.until("gone with the menu", lambda s: not s["side_visible"])
                seat.press("ctrl+alt+z")
                b.until("docked", lambda s: size(b) == (1050, 800))

                # Pull the edge: wider, narrower, almost shut, out again, and back to the usual width.
                edge = lambda w: 1280 - w + 2 if right else w - 3
                drag(seat, edge(230), edge(330))
                b.until("wider", lambda s: 325 <= s["width"] <= 335 and size(b)[0] == 1280 - s["width"])
                wide = b.state["width"]
                drag(seat, edge(wide), edge(210))
                b.until("narrower", lambda s: 205 <= s["width"] <= 215 and size(b)[0] == 1280 - s["width"])
                drag(seat, edge(b.state["width"]), edge(60))
                b.until("icons, with a top bar again", lambda s: s["sidebar"] == 1 and s["bar_visible"] and size(b) == (1224, 758))
                drag(seat, edge(56), edge(260))
                b.until("full again", lambda s: s["sidebar"] == 0 and not s["bar_visible"] and 255 <= s["width"] <= 265)
                seat.double(edge(b.state["width"]), 600)
                b.until("the usual width", lambda s: s["width"] == 0 and size(b) == (1050, 800))
            drag(seat, edge(230), edge(300))
            b.until("wider for next time", lambda s: 295 <= s["width"] <= 305)
            width = b.state["width"]
            seat.press("ctrl+w")
            b.until("nothing open", lambda s: not s["tabs"])
            seat.press("esc")
            assert inside(b.where("address")[0]), "a place to start typing"
            b.log.flush()
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
        prefs = json.loads(path.read_text())
        assert prefs["together"] and prefs["right"] and prefs["width"] == width
        with Ichor(url) as b:
            b.loaded()
            assert size(b) == (1280 - width, 800) and not b.state["bar_visible"]
    print("One bar on both sides, its buttons, Zen mode, menu, dragging to", width, "and restart passed")
