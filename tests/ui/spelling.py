"""Misspelled words are underlined without anything installed, in the languages of this computer, and a right click mends them."""
import json
import os
from pathlib import Path
import time

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

from fixture import site
from ichor import RIGHT, Ichor, Seat

PAGE = """<!doctype html><title>Letter</title><style>body{margin:20px}textarea,input{font:20px sans-serif;display:block;width:800px;height:60px;margin:0 0 30px;border:1px solid #888;background:#fff;color:#000}</style>
<textarea id=a></textarea><textarea id=b spellcheck=false></textarea>"""
PICTURE = os.environ["ICHOR_ROOT"] + "/spelling.png"


class Page:
    def __init__(self, b, seat):
        self.b, self.seat = b, seat
        b.loaded()
        self.x, self.y = b.bounds(b.tab, "view")[:2]

    def spot(self, field, word=""):
        """Where a field is, or a word in it, measured with a copy in the same type."""
        x, y = self.b.eval(f"(r => [r.x, r.y])({field}.getBoundingClientRect())")
        if not word:
            return self.x + x + 600, self.y + y + 45
        left, wide = self.b.eval(f"(() => {{ const c = document.createElement('canvas').getContext('2d'); c.font = '20px sans-serif'; const t = {field}.value, at = t.indexOf({json.dumps(word)});"
                                 f" return [c.measureText(t.slice(0, at)).width, c.measureText({json.dumps(word)}).width]; }})()")
        return self.x + x + 3 + left + wide / 2, self.y + y + 14

    def write(self, field, words):
        self.b.eval(f"{field}.value = ''; 0")
        self.seat.click(*self.spot(field))
        self.b.until("in the field", lambda s: self.b.eval(f"document.activeElement == {field}"))
        self.seat.type(words)
        self.b.until("typed", lambda s: self.b.eval(f"{field}.value") == words)

    def red(self, field, word):
        """Whether there is a red line under the word."""
        self.b.shot(PICTURE)
        p = GdkPixbuf.Pixbuf.new_from_file(PICTURE)
        data, line, step = p.get_pixels(), p.get_rowstride(), p.get_n_channels()
        x, y = (round(n) for n in self.spot(field, word))
        found = 0
        for row in range(y, y + 18):
            for column in range(x - 8, x + 8):
                r, g, b = data[row * line + column * step:][:3]
                found += r > 150 and r - g > 60 and r - b > 60
        return found > 3

    def wrong(self, field, words, wanted):
        end = time.monotonic() + 3
        while (found := {w for w in words if self.red(field, w)}) != set(wanted):
            assert time.monotonic() < end, f"underlined: {found}, wanted: {wanted}"
            time.sleep(.05)


def english(url, seat):
    with Ichor(url) as b:
        p = Page(b, seat)
        text = "I recieve colour color teh iPhone github.com NASA don't wrods. "
        p.write("a", text)
        p.wrong("a", ["recieve", "colour", "color", "teh", "iPhone", "github.com", "NASA", "don't", "wrods"], ["recieve", "teh", "wrods"])
        p.write("b", "a fieldd that wants no help ")
        p.wrong("b", ["fieldd"], [])
        seat.click(*p.spot("a", "recieve"), RIGHT)
        time.sleep(.5)
        # The best guess is on top.
        seat.press("enter")
        b.until("mended", lambda s: b.eval("a.value") == text.replace("recieve", "receive"))
        # Somebody's own word, for good. Nothing is like it, so the menu begins with "Ignore" and "Add".
        p.write("a", "Ask Xqzvkjq about it ")
        p.wrong("a", ["Xqzvkjq", "about"], ["Xqzvkjq"])
        seat.click(*p.spot("a", "Xqzvkjq"), RIGHT)
        time.sleep(.5)
        seat.press("down")
        seat.press("enter")
        words = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "words.txt"
        b.until("kept", lambda s: words.exists() and words.read_text() == "Xqzvkjq\n")
        p.wrong("a", ["Xqzvkjq", "about"], [])
        assert b.eval("a.value") == "Ask Xqzvkjq about it "
    with Ichor(url) as b:
        p = Page(b, seat)
        p.write("a", "my Xqzvkjq and your wordz ")
        p.wrong("a", ["Xqzvkjq", "wordz"], ["wordz"])


def german(url, seat):
    """With a dictionary of their own, people write their language and English. Without one, nothing is underlined."""
    os.environ["LANG"] = "de_AT.UTF-8"
    os.environ.pop("LC_ALL", None)
    os.environ.pop("LANGUAGE", None)
    with Ichor(url) as b:
        p = Page(b, seat)
        p.write("a", "das Huas the huose ")
        p.wrong("a", ["Huas", "huose"], [])
    folder = Path(os.environ["XDG_DATA_HOME"]) / "hunspell"
    folder.mkdir()
    (folder / "de_DE.aff").write_bytes(b"SET ISO8859-1\n")
    (folder / "de_DE.dic").write_bytes("4\ndas\nHaus\nStraße\nOfen\n".encode("latin-1"))
    with Ichor(url) as b:
        p = Page(b, seat)
        p.write("a", "das Huas Haus the huose house ")
        p.wrong("a", ["das", "Huas", "Haus", "huose", "house"], ["Huas", "huose"])


if __name__ == "__main__":
    seat = Seat()
    os.environ["LANG"] = "en_IN.UTF-8"
    with site({"/": PAGE}) as (url, _):
        english(url, seat)
        german(url, seat)
    print("Underlined, mended with a right click, own words kept, names and addresses left alone, two languages at once")
