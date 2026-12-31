"""Type the internal address, use real controls and verify effects in web content."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat

FLAGS = 0x75000000
FIND, FILTER, COUNT, PREV, NEXT, RESET = range(FLAGS + 1, FLAGS + 7)
ROW, CHOICE = FLAGS + 256, FLAGS + 260
PROFILE = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "flags.json"
URL = "ichor://flags"
PAGE = """<title>Without scripts</title><script>document.title='With scripts'</script>
<a href='ichor://flags'>Flags</a>"""


def words(b, widget):
    return b.ask(f"words {widget}")["words"]


def saved():
    return {r["id"]: r["enabled"] for r in json.loads(PROFILE.read_text())["changes"]}


def open_flags(b, line=URL):
    seat.press("ctrl+t")
    b.until("address field", lambda s: s["field_open"])
    seat.type(line)
    seat.press("enter")
    b.until("native flags", lambda s: s["tabs"][s["active"]]["url"] == URL and "changed" in words(b, COUNT))


def find(b, text, expected):
    seat.click(*b.where(FIND))
    seat.press("ctrl+a")
    seat.type(text)
    b.until(text, lambda _: expected in words(b, ROW))


def choose(b, widget, index):
    seat.click(*b.where(widget))
    time.sleep(.15)
    seat.press("home")
    for _ in range(index):
        seat.press("down")
    seat.press("enter")


if __name__ == "__main__":
    seat = Seat()
    with site({"/": PAGE}) as (url, requests):
        with Ichor(url) as b:
            b.loaded()
            assert b.tab["title"] == "With scripts"
            original = b.tab
            open_flags(b)
            assert "1 to 24 of" in words(b, COUNT)
            assert len(b.state["tabs"]) == 2
            before = list(requests)
            seat.click(*b.where(NEXT))
            b.until("second page", lambda _: "25 to 48" in words(b, COUNT))
            seat.click(*b.where(PREV))
            b.until("first page", lambda _: "1 to 24" in words(b, COUNT))
            find(b, "websecurity", "#WebSecurity ")
            assert "Read-only" in words(b, ROW)
            find(b, "javascript", "#JavaScript ")
            choose(b, CHOICE, 2)
            b.until("disabled", lambda _: PROFILE.exists() and saved() == {"JavaScript": False})
            assert requests == before, "searching flags should not contact a site"
            seat.press("esc")
            b.until("cleared search", lambda _: "1 to 24" in words(b, COUNT))
            choose(b, FILTER, 1)
            b.until("only changed", lambda _: "1 to 1 of 1" in words(b, COUNT))
            assert "#JavaScript " in words(b, ROW) and "Disabled" in words(b, ROW)
            seat.click(*b.where(original, "row"))
            b.until("web page", lambda s: s["tabs"][s["active"]]["url"] != URL)
            seat.press("ctrl+r")
            b.until("script no longer ran", lambda s: s["tabs"][s["active"]]["title"] == "Without scripts")
        with Ichor(url) as b:
            b.loaded()
            assert b.tab["title"] == "Without scripts"
            open_flags(b, "/flags javascript")
            b.until("saved choice", lambda _: "Disabled" in words(b, ROW))
            assert sum(t["url"] == URL for t in b.state["tabs"]) == 1
            choose(b, CHOICE, 0)
            b.until("one default", lambda _: saved() == {})
            find(b, "requestidlecallback", "#RequestIdleCallback ")
            choose(b, CHOICE, 1)
            b.until("enabled", lambda _: saved() == {"RequestIdleCallback": True})
            seat.click(*b.where(RESET))
            time.sleep(.45)
            seat.press("esc")
            assert saved()
            time.sleep(.3)
            seat.click(*b.where(RESET))
            time.sleep(.45)
            seat.press("tab")
            seat.press("enter")
            b.until("reset all", lambda _: saved() == {})
            # The same pressure notification should only sleep an idle page if the
            # early threshold is enabled. Never pressure the real machine.
            b.ask("later 20")
            b.ask("short 18")
            time.sleep(.25)
            assert not any(t["rested"] for t in b.state["tabs"])
            find(b, "early memory", "#IchorEarlyMemorySaver ")
            choose(b, CHOICE, 1)
            b.until("memory saver on", lambda _: saved() == {"IchorEarlyMemorySaver": True})
            b.ask("short 18")
            b.until("sleep at 18 percent", lambda s: any(t["rested"] for t in s["tabs"]))
            b.ask("short 50")
            choose(b, CHOICE, 0)
            b.until("memory saver reset", lambda _: saved() == {})
            log = Path(b.log.name).read_text()
            assert "CRITICAL" not in log and "Gtk-WARNING" not in log and "bad interface" not in log, log
        with Ichor("--private", url) as b:
            b.loaded()
            assert b.tab["title"] == "With scripts"
            open_flags(b, "/flags javascript")
            b.until("private read-only", lambda _: "Read-only" in words(b, ROW))
            assert saved() == {}
    print("Native flags: paging, search, locks, live reload, persistence, defaults, reset and private mode")
