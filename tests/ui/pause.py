import json
import os
from pathlib import Path

from blocker import pages
from fixture import site
from ichor import Ichor, Seat

if __name__ == "__main__":
    keys = Seat()
    with site(pages(), host="127.0.0.2") as (url, log), site(pages()) as (other, log2), Ichor(url) as b:
        b.loaded()
        b.until("filters active", lambda s: s["tabs"][0]["blocked"] >= 4)
        keys.press("ctrl+shift+e")
        b.until("paused in this tab", lambda _: "/ads.bundle.js" in log and "/ads-native.js" in log)
        b.loaded()
        assert b.eval("ran") == ["ad", "tracker", "friend", "redirected"]
        assert b.eval("getComputedStyle(document.querySelector('p')).display") == "block"
        keys.press("ctrl+shift+e")
        b.until("blocking resumed", lambda _: log.count("/") == 3 and b.eval("window.ran || []") == ["friend"])
        keys.press("ctrl+shift+e")
        b.until("paused again", lambda _: log.count("/ads.bundle.js") == 2)
        keys.press("ctrl+l")
        b.until("field", lambda s: s["field_open"])
        keys.type(other)
        keys.press("enter")
        b.until("next site loaded", lambda s: s["tabs"][0]["url"].startswith(other) and not s["tabs"][0]["loading"] and "/" in log2)
        assert "/ads.bundle.js" not in log2 and b.eval("ran") == ["friend"], log2
        print("Pause, resume and automatic reactivation on a different host passed")
    # Off for everything stays off, also when a tab moves on to another site.
    saved = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "preferences.json"
    saved.write_text(json.dumps({"shield": False}))
    with site(pages(), host="127.0.0.2") as (url, _), site(pages(), host="127.0.0.3") as (other, _), Ichor(url) as b:
        for address in (url, other, url):
            b.eval(f"location='{address}/',1")
            b.until("nothing blocked on " + address, lambda s: s["tabs"][s["active"]]["url"] == address + "/" and not s["tabs"][s["active"]]["loading"] and b.eval("window.ran || []") == ["ad", "tracker", "friend", "redirected"])
        print("The switch for all sites passed")
