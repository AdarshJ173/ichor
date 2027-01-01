"""Use the real clipboard inside a private compositor."""
import os

from fixture import site
from ichor import Ichor, Seat


if __name__ == "__main__":
    keys = Seat()
    with site({"/": "<title>Links</title><p>Zoom the page</p>"}) as (url, log), Ichor(
            url + "/?utm_medium=mail&keep=a%2Fb#here", "about:blank") as b:
        b.loaded()
        if os.getenv("GDK_BACKEND") == "x11" and not b.state["awake"]:
            keys.click(520, 430)
            b.until("window focused", lambda s: s["awake"])
        width = b.eval("innerWidth")
        keys.press("ctrl+=")
        b.until("zoom in", lambda s: s["tabs"][0]["zoom"] == 110 and b.eval("innerWidth") < width)
        keys.press("ctrl+2")
        b.until("second tab", lambda s: s["active"] == 1)
        assert b.tab["zoom"] == 100
        keys.press("ctrl+1")
        b.until("first tab", lambda s: s["active"] == 0)
        keys.press("ctrl+0")
        b.until("actual size", lambda s: s["tabs"][0]["zoom"] == 100)
        keys.press("ctrl+shift+c")
        keys.press("ctrl+t")
        keys.press("ctrl+v")
        keys.press("enter")
        b.until("pasted link", lambda s: len(s["tabs"]) == 3 and s["tabs"][0]["url"] == url + "/?keep=a%2Fb#here")
        assert "/?utm_medium=mail&keep=a%2Fb" in log
        print("Real page zoom, per-tab state and round-trip through the", os.getenv("GDK_BACKEND"), "clipboard passed")
