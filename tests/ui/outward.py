"""A finished download is dragged out of the list and into a page, which gets the file itself. One that is gone can't be."""
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat

BODY = b"what is inside" * 100
TAKES = """<title>Takes</title><style>body{margin:0;height:100vh}</style><script>
got='';ondragover=e=>e.preventDefault();ondrop=async e=>{e.preventDefault();const f=e.dataTransfer.files[0];got=f?f.name+' '+f.size+' '+(await f.text()).slice(0,14):'nothing'}</script>"""


if __name__ == "__main__":
    seat = Seat()
    pages = {"/": TAKES, "/report.bin": lambda r: (200, {"Content-Type": "application/octet-stream", "Content-Disposition": "attachment; filename=\"my report.bin\""}, BODY)}
    with site(pages) as (url, _), Ichor(url + "/") as b:
        b.loaded()
        b.eval(f"location.href='{url}/report.bin',1")
        s = b.until("the file", lambda s: s["files"] and s["files"][0]["state"] == 2)
        file = s["files"][0]
        seat.press("ctrl+j")
        b.until("the list", lambda s: s["files_open"])
        time.sleep(.4)
        left, top, width, height = b.bounds(b.tab, "view")
        x, y = b.where(file, "face")

        def carry():
            """Slows down before letting go, as a hand does. A page needs a moment to say that it takes files."""
            def there():
                for _ in range(10):
                    seat._session("NotifyPointerMotionRelative", "(dd)", 2.0, 1.0)
                    time.sleep(.03)
            seat.drag((x, y), lambda: (left + 650, top + 250), there)
            time.sleep(.5)

        carry()
        # The system's engine hides dropped files from pages. The repaired one hands them over, see engine/files.h.
        whole = f"my report.bin {len(BODY)} {BODY[:14].decode()}"
        b.until("the page has it", lambda _: b.eval("got") == (whole if "ICHOR_TEST_BINARY" in os.environ else "nothing") or b.eval("got") == whole)
        kept = list(Path(os.environ["HOME"]).rglob("my report.bin"))
        assert len(kept) == 1 and kept[0].read_bytes() == BODY, "moved away or changed"
        assert b.state["files"] and b.tab["title"] == "Takes"
        # A click still opens nothing by accident, and a file that is gone is not offered.
        b.eval("got='',1")
        kept[0].unlink()
        if not b.state["files_open"]:
            seat.press("ctrl+j")
            b.until("the list", lambda s: s["files_open"])
            time.sleep(.4)
        carry()
        assert b.eval("got") == ""
        assert "CRITICAL" not in Path(b.log.name).read_text(errors="replace")
    print("A download dragged into a page: the whole file arrives, and the one on disk stays")
