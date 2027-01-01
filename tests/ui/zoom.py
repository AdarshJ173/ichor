"""A site keeps the size it was given, in every tab and after a restart. Ctrl and the wheel change it, unless the page wants them."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat

LONG = "<p style='margin-bottom:4000px'>text"
PAGES = {
    "/": "<title>plain</title>" + LONG,
    "/map": "<title>map</title><script>n=0;addEventListener('wheel',e=>{n++;if(e.ctrlKey)e.preventDefault()},{passive:false})</script>" + LONG,
    "/frame": "<title>frame</title><iframe src='/' style='position:fixed;inset:0;width:100%;height:100%;border:0'></iframe>",
    "/button": "<title>button</title><body onkeydown='0'>" + LONG,
}
FILE = Path(os.environ["XDG_DATA_HOME"]) / "ichor/preferences.json"
ICHOR = Path(os.environ["ICHOR_ROOT"])


def sizes():
    return {s["site"]: s["percent"] for s in json.loads(FILE.read_text()).get("sizes", [])} if FILE.exists() else {}


if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (one, _), site(PAGES) as (two, _):
        name = one.split("//")[1]
        with Ichor(one) as b:
            b.loaded()
            wide = b.eval("innerWidth")

            def shows(percent):
                b.until(f"{percent}%", lambda s: s["tabs"][s["active"]]["zoom"] == percent and abs(b.eval("innerWidth") - wide * 100 / percent) < 2, 4)

            def go(url, title):
                b.eval(f"location.href = '{url}'")
                b.until(title, lambda s: s["tabs"][s["active"]]["url"].rstrip("/") == url and s["tabs"][s["active"]]["title"] == title)
                b.loaded()

            def turn(steps):
                seat.key(0xFFE3, True)
                for _ in range(abs(steps)):
                    seat.wheel(1 if steps > 0 else -1)
                    time.sleep(.1)
                seat.key(0xFFE3, False)

            # Two steps with the keys. The other site keeps the usual size, in the same tab.
            seat.click(900, 500)
            seat.press("ctrl+=")
            seat.press("ctrl+=")
            shows(120)
            go(two, "plain")
            shows(100)
            go(one + "/button", "button")
            shows(120)
            # So does a second tab, and one that is open already follows.
            b.ask(f"open {one}")
            b.until("a second tab", lambda s: len(s["tabs"]) == 2 and s["tabs"][1]["title"] == "plain")
            b.loaded()
            shows(120)
            seat.click(900, 500)
            seat.press("ctrl+-")
            shows(110)
            assert b.state["tabs"][0]["zoom"] == 110
            # The wheel, over a plain page and over a frame in it. The page stays where it is.
            turn(-2)
            shows(130)
            turn(1)
            shows(120)
            assert b.eval("scrollY") == 0, b.eval("scrollY")
            go(one + "/frame", "frame")
            b.until("the page in the frame", lambda _: b.eval("frames[0].document.readyState + frames[0].document.title") == "completeplain")
            time.sleep(.3)
            turn(-1)
            shows(130)
            # A map has its own use for it.
            go(one + "/map", "map")
            turn(-3)
            time.sleep(.3)
            shows(130)
            assert b.eval("n") >= 3
            # Without Ctrl it scrolls, and nothing else.
            seat.wheel(3)
            b.until("scrolled", lambda s: b.eval("scrollY") > 50)
            shows(130)
            assert sizes() == {name: 130}, sizes()
        # After a restart, and a private tab leaves nothing behind.
        with Ichor("--private", one) as b:
            b.loaded()
            shows(130)
            seat.click(900, 500)
            seat.press("ctrl+=")
            shows(140)
        assert sizes() == {name: 130}, sizes()
        with Ichor(one) as b:
            b.loaded()
            shows(130)
            seat.click(900, 500)
            seat.press("ctrl+0")
            shows(100)
        assert sizes() == {}, sizes()
    print("Each site keeps its size; the wheel with Ctrl changes it, and maps still get the wheel")
