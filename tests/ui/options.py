"""Every option does what it says, on a page that is open already and on the next one."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat

PAGE = """<!doctype html><title>Page</title><style>small { font-size: 5px } </style>
<p id=plain>Text</p><small id=small>Small</small><div style='width:100%' id=wide>.</div>"""


class Settings:
    """Changes options on the settings page, then goes back to the page before."""

    def __init__(self, b, seat):
        self.b, self.seat = b, seat

    def __enter__(self):
        self.before = self.b.tab["key"]
        self.seat.press("ctrl+,")
        self.b.until("settings", lambda s: s["options"] and s["tabs"][s["active"]]["url"] == "ichor:settings")
        return self

    def __exit__(self, *_):
        self.seat.press("ctrl+w")
        self.b.until("the page again", lambda s: s["tabs"][s["active"]]["key"] == self.before)

    def section(self, name):
        self.seat.click(*self.b.section(name))

    def click(self, key, part="main", choice=0):
        """Scrolls down to it first when a section is longer than the window."""
        for left in range(8, -1, -1):
            try:
                return self.seat.click(*self.b.option(key, part, choice, .6 if left else 3))
            except AssertionError:
                if not left:
                    raise
            x, y = self.b.where("settings_find")
            self.seat.move(x, y + 200)
            self.seat.wheel(3)


def look(b, seat):
    size = lambda what: b.eval(f"getComputedStyle({what}).fontSize")
    width = b.eval("innerWidth")
    row = b.bounds(b.state["tabs"][0], "row")[3]
    assert size("plain") == "16px" and size("small") == "5px"
    assert not b.eval("matchMedia('(prefers-reduced-motion: reduce)').matches")
    with Settings(b, seat) as s:
        s.section("Look")
        s.click("Zoom", "more")
        s.click("Zoom", "more")
        s.click("Text", "more")
        s.click("Text", "more")
        for _ in range(5):
            s.click("Smallest", "more")
        s.click("Calm")
        s.section("Layout")
        s.click("Dense")
        b.until("changed", lambda st: st["prefs"]["dense"] and st["prefs"]["zoom"] == 125 and st["prefs"]["text"] == 18 and st["prefs"]["smallest"] == 12)
    # The page that was open all along.
    b.until("zoomed", lambda s: abs(b.eval("innerWidth") - width / 1.25) < 2)
    assert size("plain") == "18px", size("plain")
    # WebKit applies the minimum after page zoom. A glyph's box also depends
    # on the system font, so its height isn't the text size.
    assert b.tab["zoom"] == 125
    minimum = b.eval("parseFloat(getComputedStyle(small).fontSize)") * b.tab["zoom"] / 100
    assert abs(minimum - 12) < .01, minimum
    assert b.eval("matchMedia('(prefers-reduced-motion: reduce)').matches")
    assert b.bounds(b.state["tabs"][0], "row")[3] < row - 4
    # Its own zoom wins until it is put back.
    seat.press("ctrl+=")
    b.until("bigger", lambda s: s["tabs"][0]["zoom"] == 135)
    seat.press("ctrl+0")
    b.until("the usual", lambda s: s["tabs"][0]["zoom"] == 125 and abs(b.eval("innerWidth") - width / 1.25) < 2)


def by_words(b, seat):
    """`/settings` and a few words change anything without the settings page."""
    seat.press("ctrl+l")
    seat.type("/settings side")
    b.until("the guesses", lambda s: s["field_open"] and len(s["hits"]) > 2)
    seat.type(" right")
    s = b.until("one guess", lambda s: len(s["hits"]) == 1 and s["hits"][0]["title"] == "Side: Right")
    assert s["hits"][0]["note"] == ""
    seat.press("enter")
    b.until("on the right", lambda s: s["right"] and not s["field_open"])
    seat.press("ctrl+l")
    seat.type("/settings side left")
    b.until("back", lambda s: s["hits"] and s["hits"][0]["title"] == "Side: Left")
    seat.press("enter")
    b.until("on the left", lambda s: not s["right"])


if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/preferences.json"
    with site({"/": PAGE, "/next": PAGE}) as (url, log):
        with Ichor(url) as b:
            b.loaded()
            look(b, seat)
            by_words(b, seat)
        saved = json.loads(path.read_text())
        assert saved["zoom"] == 125 and saved["calm"]
        with Ichor(url + "/next") as b:
            b.loaded()
            assert b.tab["zoom"] == 125 and b.eval("getComputedStyle(plain).fontSize") == "18px"
            assert b.eval("matchMedia('(prefers-reduced-motion: reduce)').matches")
    print("Look, layout and changes by words passed")
