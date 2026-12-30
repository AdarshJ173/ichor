"""Save a real page, edit its folder, search, delete, restart and guard private data."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat

BOOKS = 0x73000000
FIND, NAME, ADDRESS, PATH, SAVE = [BOOKS + n for n in (1, 10, 11, 12, 13)]
FIRST = BOOKS + 256
library = Path(os.environ["XDG_DATA_HOME"]) / "ichor/library.json"


def records():
    return json.loads(library.read_text())["items"]


if __name__ == "__main__":
    seat = Seat()
    library.parent.mkdir(parents=True, exist_ok=True)
    pages = {"/": "<title>Design &amp; typography</title>", "/private": "<title>Private</title>"}
    initial = [dict(title=t, url=u, folder=f) for t, u, f in [
        ("Typography on the web", "https://fonts.google.com/", "Design"),
        ("The WebKit project", "https://webkit.org/", "Development / Engines"),
        ("A guide to GTK", "https://docs.gtk.org/gtk4/", "Development"),
        ("The history of type", "https://en.wikipedia.org/wiki/Typeface", "Design"),
        ("Interface guidelines", "https://developer.gnome.org/hig/", "Design"),
    ]]
    library.write_text(json.dumps({"items": initial}))
    library.chmod(0o600)
    with site(pages) as (url, log):
        with Ichor(url + "/#part") as b:
            b.loaded()
            time.sleep(.4)
            seat.press("ctrl+d")
            b.until("the saved page", lambda s: len(records()) == 6)
            assert records()[-1]["url"] == url + "/#part"
            seat.press("ctrl+d")
            b.until("the bookmark page", lambda s: b.tab["title"] == "Bookmarks")
            time.sleep(.3)
            for widget, value in [(NAME, "Bookbinding at home"), (PATH, "Reading / Craft")]:
                seat.click(*b.where(widget))
                seat.press("ctrl+a")
                seat.type(value)
            seat.press("enter")
            b.until("edited", lambda s: records()[-1]["folder"] == "Reading / Craft")
            assert records()[-1]["title"] == "Bookbinding at home"
            assert library.stat().st_mode & 0o077 == 0
            seat.press("ctrl+w")
            seat.press("ctrl+w")
            seat.press("ctrl+t")
            time.sleep(.2)
            seat.type("bookbinding")
            s = b.until("one bookmark hit", lambda s: any(h["note"] == "Bookmark" for h in s["hits"]))
            assert sum(h["note"] == "Bookmark" for h in s["hits"]) == 1
            seat.press("esc")
            seat.press("ctrl+shift+n")
            time.sleep(.25)
            seat.type("bookbinding")
            assert not b.state["hits"]
            seat.press("ctrl+a")
            seat.type(url + "/private")
            seat.press("enter")
            b.until("private page", lambda s: b.tab["title"] == "Private")
            seat.press("ctrl+d")
            time.sleep(.15)
            assert len(records()) == 6 and "/private" not in library.read_text()
        with Ichor() as b:
            time.sleep(.4)
            seat.press("ctrl+shift+o")
            b.until("open bookmarks", lambda s: b.tab["title"] == "Bookmarks")
            time.sleep(.35)
            if os.environ.get("PICTURES"):
                b.shot(os.environ["PICTURES"] + "/bookmarks.png")
            seat.click(*b.where(FIND))
            seat.type("craft")
            time.sleep(.25)
            seat.press("enter")
            b.until("reopened the right page", lambda s: b.tab["url"] == url + "/#part")
            seat.press("ctrl+b")
            time.sleep(.25)
            seat.move(*b.where(FIRST))
            seat.click(*b.where(FIRST + 3))
            b.until("deleted", lambda s: len(records()) == 5)
        for bad in (b"{", b"", b"\xff", b"x" * (8 * 1024 * 1024 + 1)):
            library.write_bytes(bad)
            with Ichor(url) as b:
                b.loaded()
                seat.press("ctrl+d")
                time.sleep(.15)
                assert library.read_bytes() == bad
    print("Bookmarks save, edit, search, reopen and delete. Private and damaged profiles stay untouched.")
