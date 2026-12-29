"""The history page: days, searching, opening, forgetting one page, a day and all of it."""
import io
import os
import time
from pathlib import Path

from PIL import Image

from fixture import site
from ichor import Ichor, Seat

PAGE, FIND, HOLD, LIST, MORE, CLEAR, NONE = range(0x71000000, 0x71000007)
row = lambda i, part=0: 0x71000100 + i * 4 + part
ICON, GONE = 1, 2

if __name__ == "__main__":
    seat = Seat()
    now = int(time.time())
    midnight = int(time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1)))
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/history.tsv"
    path.parent.mkdir(parents=True, exist_ok=True)
    red = io.BytesIO()
    Image.new("RGB", (32, 32), "red").save(red, "PNG")
    pages = {"/today": "<title>Fresh bread</title><link rel=icon href=/red.png>", "/red.png": (200, {"Content-Type": "image/png"}, red.getvalue())}
    with site(pages) as (url, log):
        # A hundred and twenty old pages, two of yesterday, and one of a moment ago with a name that isn't harmless.
        lines = [f"{midnight - 86400 * 9 + i}\t1\t0\thttps://old{i}.example/\tOld page {i}\n" for i in range(120)]
        lines += [f"{midnight - 7200}\t3\t1\thttps://music.example/\tMusic for baking\n", f"{midnight - 3600}\t1\t0\thttps://notes.example/a?b=1&c=2\tNotes\n"]
        lines += [f"{max(now - 5, midnight)}\t1\t0\t{url}/today\t<b>Fresh & 'warm'</b>\n"]
        path.write_text("".join(lines))
        with Ichor() as b:
            b.until("ready", lambda s: s["field_open"])
            time.sleep(.4)
            urls = lambda s: [line.split(" ", 3)[2] for line in s["past"]]
            seat.press("ctrl+h")
            b.until("the page", lambda s: s["active"] < len(s["tabs"]) and s["tabs"][s["active"]]["title"] == "History")
            time.sleep(.4)
            b.where(row(0)), b.where(row(2))
            if os.environ.get("PICTURES"):
                b.shot(os.environ["PICTURES"] + "/history.png")

            # Searching, and opening what was found. The search stays for when one comes back.
            seat.type("bak")
            time.sleep(.3)
            b.where(row(0))
            seat.press("ctrl+a")
            seat.type("fresh")
            time.sleep(.3)
            seat.click(*b.where(row(0)))
            b.until("opened", lambda s: s["tabs"][s["active"]]["title"] == "Fresh bread")

            # The page has its own icon now.
            time.sleep(.5)
            seat.press("ctrl+h")
            time.sleep(.4)
            x, y = b.where(row(0, ICON))
            shot = str(path.with_name("icon.png"))
            b.shot(shot)
            assert Image.open(shot).convert("RGB").getpixel((int(x), int(y))) == (255, 0, 0)

            # Forgetting one page.
            seat.press("ctrl+a")
            seat.type("music")
            time.sleep(.3)
            seat.move(*b.where(row(0)))
            time.sleep(.2)
            seat.click(*b.where(row(0, GONE)))
            s = b.until("music gone", lambda s: "https://music.example/" not in urls(s))
            assert len(s["past"]) == 122 and "music" not in path.read_text()

            # Today, then everything.
            seat.click(*b.where(CLEAR))
            time.sleep(.4)
            seat.press("down")
            seat.press("enter")
            s = b.until("today gone", lambda s: len(s["past"]) == 121)
            assert not any("/today" in u for u in urls(s))
            seat.click(*b.where(CLEAR))
            time.sleep(.4)
            for _ in range(2):
                seat.press("down")
            seat.press("enter")
            time.sleep(.5)
            seat.press("tab")
            seat.press("enter")
            b.until("all gone", lambda s: s["past"] == [])
            b.log.flush()
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
    print("Days, search, opening, one page, a day and everything forgotten passed")
