"""Verify adaptive widths, persistence and pointer-only hidden tab access."""
import os
from pathlib import Path
import time
from fixture import site
from ichor import Ichor, Seat

if __name__ == "__main__":
    seat = Seat()
    with site({"/": "<title>Notes</title>", "/second": "<title>Reading</title>"}) as (url, log):
        with Ichor(url, url + "/second") as b:
            b.loaded()
            time.sleep(.35)
            full = b.eval("innerWidth")
            seat.press("ctrl+shift+s")
            b.until("compact", lambda s: s["sidebar"] == 1 and b.eval("innerWidth") >= full + 120)
            compact = b.eval("innerWidth")
            if os.getenv("SHOTS"):
                time.sleep(.3)
                b.shot("build/compact.png")
            assert "/second" not in log
            time.sleep(.1)  # Input sent within a frame of a layout change can still hit the old layout.
            seat.click(*b.where(b.state["tabs"][1], "row"))
            b.until("select icon", lambda s: s["active"] == 1 and s["tabs"][1]["title"] == "Reading")
            seat.press("ctrl+s")
            b.until("hidden", lambda s: not s["side_visible"] and b.eval("innerWidth") > compact)
            time.sleep(.4)
            wide = b.eval("innerWidth")
            seat.move(2, 300)
            b.until("edge reveal", lambda s: s["side_visible"])
            time.sleep(.35)
            if os.getenv("SHOTS"):
                b.shot("build/edge.png")
            assert b.eval("innerWidth") == wide
            seat.move(540, 300)
            b.until("edge hide", lambda s: not s["side_visible"])
            seat.press("ctrl+s")
            b.until("back to compact", lambda s: s["side_visible"] and s["sidebar"] == 1)
            print("Full, compact and hidden viewport widths", full, compact, wide)
            b.log.flush()
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
        with Ichor() as b:
            b.loaded()
            assert b.state["sidebar"] == 1 and b.state["active"] == 1
            seat.press("ctrl+shift+s")
            b.until("cycle to hidden", lambda s: s["sidebar"] == 2)
            seat.press("ctrl+shift+s")
            b.until("cycle to full", lambda s: s["sidebar"] == 0)
            print("Compact icons, pointer overlay, hidden tabs, mode memory and restore passed")
