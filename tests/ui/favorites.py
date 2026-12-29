"""Pin and favorite pages with real clicks and keys, close them, bring them back, and restart."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import MIDDLE, RIGHT, Ichor, Seat

TAB, PIN, STAR = 0, 1, 2


def menu(seat, b, tab, steps):
    """Right-clicks a tab and walks down its menu, which starts on the first entry."""
    seat.click(*b.where(tab, "row"), RIGHT)
    time.sleep(.25)
    for _ in range(steps):
        seat.press("down")
    seat.press("enter")
    time.sleep(.2)


if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/session.json"
    pages = {"/" + x: f"<title>{x}</title><a href=/wander>away</a>" for x in ("mail", "notes", "news", "wander")}
    kinds = lambda s: {t["title"]: t["kind"] for t in s["tabs"]}
    with site(pages) as (url, log):
        with Ichor(url + "/mail", url + "/notes", url + "/news") as b:
            b.loaded()
            named = lambda name: next(t for t in b.state["tabs"] if t["url"].endswith("/" + name))
            # Pin the page on screen with the keyboard.
            seat.press("ctrl+shift+d")
            b.until("pinned", lambda s: kinds(s)["mail"] == PIN)
            assert named("mail")["home"] == url + "/mail"
            # Favorite another one from its menu: Pin, Add to favorites.
            seat.click(*b.where(named("notes"), "row"))
            b.until("notes", lambda s: s["tabs"][s["active"]]["title"] == "notes")
            menu(seat, b, named("notes"), 1)
            b.until("favorite", lambda s: kinds(s)["notes"] == STAR)
            time.sleep(.3)
            assert b.where(named("notes"), "row")[1] < b.where(named("mail"), "row")[1], "favorites sit above pins"
            assert b.eval("document.title") == "notes", "moving a tab must not reload it"
            assert log.count("/notes") == 1, log

            # A pin that wandered off says so, and one click takes it home.
            seat.click(*b.where(named("mail"), "row"))
            b.until("mail", lambda s: s["tabs"][s["active"]]["title"] == "mail")
            b.eval("location.href = '/wander'")
            b.until("wandered", lambda s: s["tabs"][s["active"]]["title"] == "wander" and not s["tabs"][s["active"]]["loading"])
            seat.click(*b.where(b.tab, "home"))
            b.until("home again", lambda s: s["tabs"][s["active"]]["title"] == "mail")

            # Closing a pin only puts it to sleep, on its own page. The second time it goes, and it can come back.
            b.eval("location.href = '/wander'")
            b.until("wandered again", lambda s: s["tabs"][s["active"]]["title"] == "wander")
            seat.press("ctrl+w")
            b.until("asleep", lambda s: kinds(s).get("mail") == PIN and not next(t for t in s["tabs"] if t["title"] == "mail")["live"])
            assert named("mail")["url"] == url + "/mail"
            seat.click(*b.where(named("mail"), "row"), MIDDLE)
            b.until("gone", lambda s: "mail" not in kinds(s))
            seat.press("ctrl+shift+t")
            b.until("back", lambda s: kinds(s).get("mail") == PIN and s["tabs"][s["active"]]["title"] == "mail")

            # Clear closes what is open and keeps the rest. Undo takes it back.
            b.ask(f"open {url}/news")
            b.until("two more", lambda s: sum(t["kind"] == TAB for t in s["tabs"]) == 2)
            seat.press("ctrl+shift+k")
            b.until("cleared", lambda s: sorted(t["kind"] for t in s["tabs"]) == [PIN, STAR])
            seat.press("ctrl+shift+t")
            b.until("all back", lambda s: len(s["tabs"]) == 4)

            # A name of your own.
            seat.click(*b.where(named("mail"), "row"))
            b.until("mail in front", lambda s: s["tabs"][s["active"]]["title"] == "mail")
            seat.press("f2")
            time.sleep(.3)
            seat.type("Post")
            seat.press("enter")
            b.until("renamed", lambda s: s["tabs"][s["active"]]["name"] == "Post")
            seat.press("ctrl+shift+k")
            b.until("only kept ones", lambda s: len(s["tabs"]) == 2)
            time.sleep(.3)
            b.log.flush()
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
        saved = json.loads(path.read_text())["tabs"]
        assert [(t["title"], t["kind"], t["name"]) for t in saved] == [("notes", STAR, ""), ("mail", PIN, "Post")] or \
            sorted((t["title"], t["kind"], t["name"]) for t in saved) == [("mail", PIN, "Post"), ("notes", STAR, "")], saved

        # After a restart both are there, and only the one in front has loaded. With "restore tabs" off they stay too.
        (path.parent / "preferences.json").write_text(json.dumps({"restore": False}))
        log.clear()
        with Ichor() as b:
            b.until("kept", lambda s: sorted(t["kind"] for t in s["tabs"]) == [PIN, STAR])
            b.loaded()
            assert log.count("/notes") + log.count("/mail") == 1, log
    print("Pin, favorite, sleep, home, undo, clear, rename and restart passed")
