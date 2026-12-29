"""Regression for closing new WebKit views before the first load completes."""
import os
import time

from fixture import site
from ichor import Ichor, Seat

HTML = """<!doctype html><title>Start</title>
<style>body{margin:0}button,a{display:block;width:400px;height:80px}</style>
<button onclick="window.open('/other')">Open</button>
<button onclick="window.open('')">Blank</button>
<button onclick="window.open('ichor:todo')">Refused</button>
<a href="ichor:settings" target="_blank">Also refused</a>"""


if __name__ == "__main__":
    seat = Seat()
    rounds = int(os.environ.get("ICHOR_POPUP_ROUNDS", "6"))
    with site({"/": HTML, "/other": "<title>Other</title>"}) as (url, log), Ichor(url) as b:
        b.loaded()
        x, y = b.bounds(b.tab, "view")[:2]
        for i in range(rounds):
            for j in range(4):
                seat.click(x + 180, y + 40 + 80 * j)
                if j < 2:
                    b.until("popup", lambda s: len(s["tabs"]) == 2)
                    seat.press("ctrl+w")
                    b.until("closed", lambda s: len(s["tabs"]) == 1)
                else:
                    time.sleep(.04)
                assert len(b.state["tabs"]) == 1 and b.eval("document.title") == "Start"
        assert not b.tab["crashed"]
    print(rounds * 4, "popup openings, rapid closes and rejected internal URLs passed")
