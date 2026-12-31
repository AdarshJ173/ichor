"""A page fills the screen, and then goes away without a word: closed by a key, closed by itself, broken down, or behind
another tab. The bars are back each time, and a page that is still there knows that it's small again."""
import signal
import time

import psutil
from fixture import site
from ichor import Ichor, Seat

BUTTON = "<button style='position:absolute;left:0;top:0;width:300px;height:60px' onclick='%s'>go</button>"
PAGE = "<!doctype html><title>%s</title><body style='margin:0;background:%s'>" + BUTTON
WHOLE = "document.documentElement.requestFullscreen()"
PAGES = {"/": PAGE % ("one", "#fee", "window.open(\"/pop\")"), "/two": PAGE % ("two", "#eef", WHOLE),
         "/pop": PAGE % ("pop", "#dfd", WHOLE + ";setTimeout(()=>window.close(),900)")}
VIEW = lambda s: s["tabs"][s["active"]]["key"] * 16


def look(b):
    s = b.state
    return s["side_visible"], s["bar_visible"], b.bounds(VIEW(s))


def fill(b, seat):
    box = b.bounds(VIEW(b.state))
    seat.click(box[0] + 100, box[1] + 30)
    b.until("the whole screen", lambda s: not s["side_visible"] and b.bounds(VIEW(s))[2] == 1280)


def back(b, before, how):
    """The bars and the page are where they were."""
    for _ in range(40):
        now = look(b)
        if now == before:
            return
        time.sleep(.05)
    raise AssertionError(f"after {how}: {now}, before it was {before}")


if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (url, log), Ichor(url + "/") as b:
        b.loaded()
        time.sleep(.3)
        before = look(b)
        assert before[0] and before[1]
        # The page behind another one. It is small when somebody comes back.
        b.ask(f"open {url}/two")
        b.loaded()
        fill(b, seat)
        seat.press("ctrl+tab")
        b.until("the other tab", lambda s: s["active"] == 0)
        back(b, before, "another tab")
        seat.press("ctrl+tab")
        b.until("the page again", lambda s: s["active"] == 1)
        back(b, before, "coming back")
        for _ in range(40):
            if b.eval("String(document.fullscreenElement)") == "null": break
            time.sleep(.05)
        assert b.eval("String(document.fullscreenElement)") == "null"
        # Again, and Escape does it as ever.
        fill(b, seat)
        seat.press("esc")
        back(b, before, "Escape")
        # Closed by a key.
        fill(b, seat)
        seat.press("ctrl+w")
        b.until("closed", lambda s: len(s["tabs"]) == 1)
        back(b, before, "Ctrl+W")
        # Closed by itself.
        box = b.bounds(VIEW(b.state))
        seat.click(box[0] + 100, box[1] + 30)
        b.until("the window it opened", lambda s: s["tabs"][s["active"]]["title"] == "pop" and not s["tabs"][s["active"]]["loading"])
        time.sleep(.3)
        fill(b, seat)
        b.until("gone by itself", lambda s: len(s["tabs"]) == 1)
        back(b, before, "closing itself")
        # Broken down.
        b.ask(f"open {url}/two")
        b.loaded()
        fill(b, seat)
        for p in psutil.Process(b.process.pid).children(recursive=True):
            if p.name() == "WebKitWebProcess":
                p.send_signal(signal.SIGKILL)
        b.until("broken down", lambda s: s["tabs"][s["active"]]["crashed"])
        back(b, before, "breaking down")
    print("Another tab, Escape, Ctrl+W, a page that closes itself and one that breaks down: the bars are back each time")
