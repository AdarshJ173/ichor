"""Make spaces, move between them every way there is, keep sign-ins apart, delete one and undo."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import RIGHT, Ichor, Seat

if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/session.json"
    front = lambda s: s["spaces"][s["space"]]["name"]
    title = lambda s: s["tabs"][s["active"]]["title"] if s["active"] < len(s["tabs"]) else None
    with site({"/" + x: f"<title>{x}</title>" for x in ("one", "two", "three")}) as (url, log):
        with Ichor(url + "/one") as b:
            b.loaded()
            b.eval("document.cookie = 'who=home; max-age=9999'")
            # The + button offers a new space as its third entry. It opens ready to be named.
            seat.click(*b.where("make"))
            time.sleep(.25)
            for _ in range(2):
                seat.press("down")
            seat.press("enter")
            b.until("a second space", lambda s: len(s["spaces"]) == 2 and s["space"] == 1)
            assert b.state["active"] == len(b.state["tabs"]), "a new space starts empty"
            time.sleep(.35)
            seat.press("ctrl+a")
            seat.type("Studio")
            b.until("named while typing", lambda s: front(s) == "Studio")
            seat.click(*b.where("edit_tint"))
            b.until("plain color", lambda s: s["spaces"][1]["tint"] == 0)
            seat.click(*b.where("edit_apart"))
            b.until("own sign-ins", lambda s: s["spaces"][1]["apart"])
            seat.press("esc")
            time.sleep(.3)

            # Its own cookies.
            seat.press("ctrl+t")
            time.sleep(.1)
            seat.type(url + "/two")
            seat.press("enter")
            b.until("two", lambda s: title(s) == "two" and not s["tabs"][s["active"]]["loading"])
            assert b.eval("document.cookie") == "", "sign-ins of another space leaked in"
            b.eval("document.cookie = 'who=studio; max-age=9999'")

            # Back and forth: number keys, arrows, dots.
            seat.press("alt+1")
            b.until("home by number", lambda s: s["space"] == 0 and title(s) == "one")
            assert b.eval("document.cookie") == "who=home"
            seat.press("ctrl+alt+pagedown")
            b.until("studio by page key", lambda s: s["space"] == 1 and title(s) == "two")
            seat.press("ctrl+alt+pagedown")
            b.until("around the end", lambda s: s["space"] == 0)
            time.sleep(.4)
            seat.click(*b.where(b.state["spaces"][1], "dot"))
            b.until("studio by its icon", lambda s: s["space"] == 1 and title(s) == "two")
            assert log.count("/one") == 1 and log.count("/two") == 1, "switching must not reload anything"

            # Send a tab to the other space through its menu: Pin, Add to favorites, Move to > Home.
            time.sleep(.3)
            seat.click(*b.where(b.tab, "row"), RIGHT)
            time.sleep(.25)
            for key in ("down", "down", "right"):
                seat.press(key)
            time.sleep(.3)
            seat.press("enter")
            b.until("sent home", lambda s: sum(t["space"] == s["spaces"][0]["id"] for t in s["tabs"]) == 2)
            assert front(b.state) == "Studio", "the person stays where they are"
            seat.press("alt+1")
            b.until("home", lambda s: s["space"] == 0)
            moved = next(i for i, t in enumerate(b.state["tabs"]) if t["title"] == "two")
            time.sleep(.4)
            seat.click(*b.where(b.state["tabs"][moved], "row"))
            b.until("two at home", lambda s: title(s) == "two" and not s["tabs"][s["active"]]["loading"])
            assert b.eval("document.cookie") == "who=home", "a moved tab uses the sign-ins of its new space"

            # Delete a space with a tab in it, then undo: the tab comes back in the space that is left.
            seat.press("alt+2")
            b.until("studio", lambda s: s["space"] == 1)
            seat.press("ctrl+t")
            time.sleep(.1)
            seat.type(url + "/three")
            seat.press("enter")
            b.until("three", lambda s: title(s) == "three" and not s["tabs"][s["active"]]["loading"])
            b.eval("history.pushState({}, '', '/sensitive'); history.pushState({}, '', '/three')")
            assert b.eval("history.length") >= 3
            jar = path.parent / "spaces" / str(b.state["spaces"][1]["id"])
            assert (jar / "cookies.sqlite").exists()
            assert (jar.stat().st_mode & 0o077) == 0
            time.sleep(.4)
            seat.click(*b.where(b.state["spaces"][1], "dot"), RIGHT)
            time.sleep(.25)
            seat.press("up")
            seat.press("enter")
            time.sleep(.5)
            seat.press("tab")
            seat.press("enter")
            b.until("deleted", lambda s: len(s["spaces"]) == 1 and s["space"] == 0)
            seat.press("ctrl+shift+t")
            b.until("its tab is back", lambda s: title(s) == "three")
            assert b.tab["space"] == b.state["spaces"][0]["id"]
            b.loaded()
            assert b.eval("history.length") == 1, "undo must not carry history across separate sign-ins"
            assert b.eval("document.cookie") == "who=home"
            b.log.flush()
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
        with Ichor() as b:
            b.loaded()
            assert not jar.exists(), "the deleted space's sign-ins are gone from disk"
            assert len(b.state["spaces"]) == 1 and len(json.loads(path.read_text())["tabs"]) == 3
    print("New, name, color, own sign-ins, switch by number, page keys and icon, move a tab, delete and undo passed")
