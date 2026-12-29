"""What a page may use: a card asks, the answer is kept for that site and can be turned over under the shield. A page behind
another waits, one that goes on asking isn't heard, and private tabs keep nothing. The camera is WebKit's own pretend one."""
import time

from asking import PAGES, asks, go, kept, picture, quiet, said
from fixture import site
from ichor import Ichor, Seat

if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (url, _), site(PAGES, "127.0.0.2") as (other, _), Ichor(url + "/plain") as b:
        b.loaded()
        b.ask("pretend")
        time.sleep(.3)

        # Not now: the page hears no, and nothing is remembered.
        go(b, url + "/camera")
        seat.click(700, 500)
        b.until("the card", lambda s: s["want"] == f"{url} 1")
        seat.press("esc")
        assert b.state["want"], "too early for an answer"
        time.sleep(.55)
        picture(b, "permits-card")
        seat.press("esc")
        said(b, "NotAllowedError")
        assert b.state["prefs"]["sites"] == []
        b.eval("say(navigator.permissions.query({name:'camera'}).then(p=>p.state)),1")
        said(b, "prompt")

        # Blocked: remembered, and not asked again.
        seat.click(700, 500)
        asks(b, url, 1)
        seat.click(*b.where("want_no"))
        said(b, "NotAllowedError")
        b.until("kept", lambda s: kept() == {url: (0, 1)})
        seat.click(700, 500)
        said(b, "NotAllowedError")
        assert not b.state["wants"]

        # Turned over under the shield, and forgotten.
        seat.click(*b.where("shield"))
        seat.click(*b.where("right", 0))
        b.until("allowed", lambda s: kept() == {url: (1, 0)})
        picture(b, "permits-shield")
        seat.click(*b.where("rights_reset"))
        b.until("forgotten", lambda s: s["prefs"]["sites"] == [])
        seat.press("esc")

        # Asked while loading: a camera may, but behind another tab it waits, and a page that leaves takes its question along.
        go(b, url + "/early")
        asks(b, url, 2)
        early = b.state["active"]
        b.ask("show 0")
        b.until("put away", lambda s: not s["want"] and s["wants"] == 1)
        b.ask(f"show {early}")
        b.until("back", lambda s: s["want"])
        seat.press("ctrl+l")
        b.until("field", lambda s: s["field_open"])
        seat.type(url + "/plain")
        seat.press("enter")
        b.until("gone", lambda s: not s["wants"] and not s["want"])

        # A page that asks over and over is heard once. After that it needs a click.
        go(b, url + "/pushy")
        asks(b, url, 2)
        seat.press("esc")
        time.sleep(.6)
        assert not b.state["wants"] and b.eval("times") > 3, "it goes on asking, and nobody sees it"
        seat.click(700, 500)
        asks(b, url, 2)
        seat.press("esc")

        # In private nothing is kept.
        seat.press("ctrl+shift+n")
        b.until("field", lambda s: s["field_open"])
        seat.type(other + "/camera")
        seat.press("enter")
        b.until("private", lambda s: s["tabs"][s["active"]]["ephemeral"] and s["tabs"][s["active"]]["title"] == "Camera")
        time.sleep(.4)
        seat.click(700, 500)
        asks(b, other, 1)
        before = kept()
        seat.click(*b.where("want_yes"))
        said(b, "got it")
        time.sleep(.6)
        assert kept() == before, "private stays private"
        quiet(b)
    print("Not now, block, turn over, forget, waiting behind, leaving, asking over and over, and private passed")
