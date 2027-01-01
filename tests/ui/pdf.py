"""A PDF as the whole page: Ichor finds words on pages nobody has looked at yet, and the printer gets the file itself."""
import io
import os
from pathlib import Path
import subprocess
import time

import cairo

from fixture import site
from ichor import Ichor, Seat

PAPER = {"Content-Type": "application/pdf"}


def make(pages):
    """Every page names itself, and the one before the last has an animal."""
    out = io.BytesIO()
    sheet = cairo.PDFSurface(out, 595, 842)
    pen = cairo.Context(sheet)
    pen.select_font_face("sans")
    pen.set_font_size(30)
    for n in range(1, pages + 1):
        pen.move_to(60, 100)
        pen.show_text(f"Sheet {n}")
        if n == pages - 1:
            pen.move_to(60, 200)
            pen.show_text("a zebra lives here")
        pen.show_page()
    sheet.finish()
    return out.getvalue()


if __name__ == "__main__":
    os.chdir(os.environ["ICHOR_ROOT"])  # What is printed to a file lands where Ichor was started.
    seat, file = Seat(), make(12)

    def late(_):
        time.sleep(1.2)
        return 200, PAPER, file

    with site({"/My%20trip.pdf": (200, PAPER, file), "/late.pdf": late, "/": "<title>plain</title>sheet"}) as (url, _), Ichor(url + "/My%20trip.pdf") as b:
        b.loaded()
        b.until("the file's name", lambda _: "My trip.pdf" in b.words() and "http" not in b.words())
        time.sleep(1)
        # The word is ten pages further down.
        seat.press("ctrl+f")
        b.until("the find bar", lambda s: s["find"]["open"])
        seat.type("zebra")
        b.until("one place", lambda s: s["find"]["count"] == 1)
        for _ in range(5):
            seat.press("backspace")
        seat.type("sheet")
        b.until("twelve places", lambda s: s["find"]["count"] == 12)
        seat.press("enter")
        time.sleep(.3)
        seat.type("x")
        b.until("nowhere", lambda s: s["find"]["count"] == 0 and "None" in b.words())
        seat.press("esc")
        b.until("no find bar", lambda s: not s["find"]["open"])
        # The printer gets every page, as text, though most were never drawn. Also from the keys of the viewer itself.
        seat.click(700, 400)
        seat.press("ctrl+p")
        time.sleep(1)
        b.ask(f"open {url}/")
        b.until("a page loads meanwhile", lambda s: s["tabs"][s["active"]]["title"] == "plain")
        for key in ("down", "space"):
            seat.press(key)
            time.sleep(.25)
        seat.click(930, 128)
        paper, end = Path("output.pdf"), time.monotonic() + 8
        while not (paper.exists() and paper.stat().st_size >= len(file)) and time.monotonic() < end:
            time.sleep(.1)
        assert paper.read_bytes() == file, (paper.exists() and paper.stat().st_size, len(file))
        # A PDF that comes late leaves the address field alone.
        b.ask(f"open {url}/late.pdf")
        seat.press("ctrl+l")
        b.until("the field", lambda s: s["field_open"])
        seat.type(url[:10])
        b.until("the PDF is there", lambda s: not s["tabs"][s["active"]]["loading"])
        time.sleep(.5)
        seat.type(url[10:] + "/")
        seat.press("enter")
        b.until("what was typed", lambda s: s["tabs"][s["active"]]["title"] == "plain")
    print("PDF: words on every page, the whole file on paper, and its own name on the tab")
