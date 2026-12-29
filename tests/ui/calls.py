"""Video calls: a site that may use the camera reaches the other end, the tab shows that it records and can pause that, and
no other site learns this computer's addresses. Camera and microphone are WebKit's own pretend ones."""
import time

from asking import PAGES, asks, go, picture, quiet, said
from fixture import site
from ichor import Ichor, Seat

if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (url, _), site(PAGES, "127.0.0.2") as (other, _):
        with Ichor(url + "/ways") as b:
            b.loaded()
            b.ask("pretend")

            # Nobody learns this computer's addresses, whatever way they try.
            said(b, "0,0,0,0,0,0,0")

            # A real call between two ends in one page.
            go(b, other + "/call")
            seat.click(700, 500)
            asks(b, other, 3)
            seat.click(*b.where("want_yes"))
            said(b, "640 true", 15)
            uses = lambda s: s["tabs"][s["active"]]["uses"]
            b.until("the mark", lambda s: uses(s) == 3)
            picture(b, "permits-call")
            seat.click(*b.where(b.tab, "sound"))
            b.until("paused", lambda s: s["tabs"][s["active"]]["paused"])
            seat.click(*b.where(b.tab, "sound"))
            b.until("going on", lambda s: uses(s) and not s["tabs"][s["active"]]["paused"])

            # Blocking it under the shield ends what runs.
            seat.click(*b.where("shield"))
            seat.click(*b.where("right", 0))
            b.until("ended", lambda s: not uses(s))
            seat.click(*b.where("right", 0))
            seat.press("esc")

            # A site that may call reaches others directly.
            go(b, other + "/ways")
            said(b, lambda ways: all(int(n) > 0 for n in ways.split(",")))
            quiet(b)

        # The next day it still may, also when a tab comes there from another site.
        with Ichor(other + "/call") as b:
            b.loaded()
            b.ask("pretend")
            time.sleep(.4)
            seat.click(700, 500)
            said(b, "640 true", 15)
            b.ask("open ichor:settings")
            b.until("settings", lambda s: s["options"])
            seat.click(*b.section("Privacy"))
            picture(b, "permits-settings")
            go(b, url + "/plain")
            b.eval(f"location='{other}/ways',1")
            b.until("there", lambda s: s["tabs"][s["active"]]["url"] == other + "/ways" and not s["tabs"][s["active"]]["loading"])
            said(b, lambda ways: all(int(n) > 0 for n in ways.split(",")))
            quiet(b)
    print("No addresses before, a call after, the mark, pause, ending under the shield and a restart passed")
