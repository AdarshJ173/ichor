"""Where the person is, what they copied, and notifications: a site asks first, a page that waits for the clipboard can still
be left, and a notification comes to the desktop and leads back to its tab."""
import time

from asking import GLib, PAGES, asks, desktop, go, picture, quiet, said
from fixture import site
from ichor import Ichor, Seat

if __name__ == "__main__":
    seat = Seat()
    shown = []
    desktop(shown)
    with site(PAGES) as (url, log), site(PAGES, "127.0.0.2") as (other, _), Ichor(url + "/plain") as b:
        b.loaded()

        # Where I am. The computer doesn't tell here, and Ichor says so.
        go(b, url + "/place")
        asks(b, url, 4)
        seat.click(*b.where("want_yes"))
        picture(b, "permits-place")
        said(b, lambda v: v in ("code 2", "code 3"))

        # What was copied on another site. The page stands still while it waits, and still can be left.
        go(b, other + "/copy")
        seat.click(700, 500)
        said(b, "done")
        go(b, url + "/paste")
        seat.click(700, 500)
        asks(b, url, 16)
        seat.press("ctrl+r")
        b.until("loaded anew", lambda s: not s["want"] and log.count("/paste") == 2)
        b.loaded()
        time.sleep(.3)
        seat.click(700, 500)
        asks(b, url, 16)
        seat.click(*b.where("want_yes"))
        said(b, "from there")

        # A notification comes to the desktop, and a click on it back to the tab.
        go(b, url + "/notes")
        seat.click(700, 500)
        asks(b, url, 8)
        seat.click(*b.where("want_yes"))
        said(b, "granted")
        b.until("on the desktop", lambda _: shown)
        assert shown[0][:2] == ("Lunch", "In ten minutes"), shown[0][:2]
        at = b.state["active"]
        b.ask("show 0")
        shown[0][3].emit_signal(None, "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "ActionInvoked", GLib.Variant("(us)", (1, "default")))
        b.until("back on it", lambda s: s["active"] == at)
        seat.press("ctrl+r")
        b.until("again", lambda s: log.count("/notes") == 2)
        b.loaded()
        assert b.eval("Notification.permission") == "granted"

        quiet(b)
    print("Place, clipboard and leaving while it waits, notification, back to its tab and a reload passed")
