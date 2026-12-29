"""The settings page: finding an option, changing it by mouse and keyboard, and that it lasts."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat


def gone(b, key):
    """The option isn't on screen."""
    try:
        b.bounds(0x50001000 + b.state["options"].index(key) * 16, seconds=.3)
        return False
    except AssertionError:
        return True


if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/preferences.json"
    saved = lambda: json.loads(path.read_text()) if path.exists() else {}
    with site({"/": "<title>Page</title><a href='ichor:settings'>in</a><script>open('ichor:settings')</script>", "/find": "<title>Found</title>"}) as (url, log):
        with Ichor(url) as b:
            b.loaded()
            assert not b.state["options"], "nothing is built before somebody asks for it"
            seat.press("ctrl+,")
            b.until("settings", lambda s: s["options"] and s["tabs"][s["active"]]["url"] == "ichor:settings")
            assert b.tab["title"] == "Settings"
            # There is only one of it in a space.
            seat.press("ctrl+tab")
            b.until("the page", lambda s: s["tabs"][s["active"]]["title"] == "Page")
            seat.press("ctrl+,")
            b.until("the same tab", lambda s: s["tabs"][s["active"]]["url"] == "ichor:settings" and len(s["tabs"]) == 2)

            # A section, a choice in it, and back to how it was.
            seat.click(*b.where("settings_section", 1))
            seat.click(*b.option("Side", "choice", 1))
            b.until("on the right", lambda s: s["right"] and saved().get("right"))
            seat.click(*b.option("Side", "back"))
            b.until("on the left", lambda s: not s["right"] and not saved()["right"])
            assert gone(b, "Theme")
            seat.click(*b.option("Reveal"))
            b.until("off", lambda s: not s["prefs"]["reveal"] and not saved()["reveal"])
            # A shortcut changes the page too.
            seat.press("ctrl+shift+s")
            b.until("icons", lambda s: s["sidebar"] == 1)
            seat.click(*b.option("Sidebar", "back"))
            b.until("full", lambda s: s["sidebar"] == 0)

            # Searching looks everywhere. Escape ends it.
            seat.click(*b.where("settings_find"))
            seat.type("oled")
            b.until("searched", lambda s: s["searched"] == "oled")
            assert gone(b, "Side") and b.option("Theme", "choice", 3)
            seat.press("esc")
            b.until("the section again", lambda s: s["searched"] == "")
            assert gone(b, "Theme") and b.option("Side")

            # Another search engine. Until its address is known the old one stays.
            seat.click(*b.where("settings_section", 3))
            assert gone(b, "Custom")
            seat.click(*b.option("Engine"))
            time.sleep(.35)
            seat.press("down")
            seat.press("down")
            seat.press("enter")
            b.until("DuckDuckGo", lambda s: s["prefs"]["engine"] == 2 and saved()["engine"] == 2)
            seat.click(*b.option("Engine"))
            time.sleep(.35)
            seat.press("end")
            seat.press("enter")
            assert b.option("Custom")
            assert b.state["prefs"]["engine"] == 2
            seat.type("ftp://nowhere")
            seat.press("enter")
            time.sleep(.1)
            assert b.state["prefs"]["engine"] == 2
            seat.press("ctrl+a")
            seat.type(url + "/find?q=%s")
            seat.press("enter")
            b.until("our own", lambda s: s["prefs"]["engine"] == 5 and saved()["custom"] == url + "/find?q=%s")
            seat.press("ctrl+t")
            b.until("field", lambda s: s["field_open"])
            seat.type("blue whale")
            seat.press("enter")
            b.until("found", lambda s: s["tabs"][s["active"]]["title"] == "Found")
            assert "/find?q=blue%20whale" in log
            assert sum(t["url"] == "ichor:settings" for t in b.state["tabs"]) == 1, "a page can't open it"

            # Everything back.
            seat.press("ctrl+,")
            b.until("settings", lambda s: s["tabs"][s["active"]]["url"] == "ichor:settings")
            seat.click(*b.where("settings_section", 5))
            seat.click(*b.option("Reset"))
            time.sleep(.5)
            seat.press("tab")
            seat.press("enter")
            b.until("as new", lambda s: s["prefs"]["engine"] == 0 and s["prefs"]["reveal"] and saved()["custom"] == "")
            b.log.flush()
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
        with Ichor() as b:
            b.until("still there after a restart", lambda s: s["tabs"][s["active"]]["url"] == "ichor:settings" and s["options"])
    print("Sections, choices, search, a search engine of one's own, reset and restart passed")
