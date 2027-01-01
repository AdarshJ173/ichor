"""Typed words are not lost without a question: closing a tab, closing all of them and quitting ask when the page minds, once
for all pages. Every other page goes at once, and one that hangs is no obstacle."""
import os
import time

from fixture import site
from ichor import Ichor, Seat

MINDS = "<script>addEventListener('beforeunload', e => { if (document.querySelector('textarea').value) e.preventDefault(); });</script>"
PAGE = "<!doctype html><title>%s</title><body style='margin:0'><textarea style='width:600px;height:300px' autofocus></textarea>%s"
PAGES = {"/mail": PAGE % ("mail", MINDS), "/form": PAGE % ("form", MINDS), "/plain": (200, {"Content-Type": "text/html", "Cache-Control": "max-age=60"}, PAGE % ("plain", "")),
         "/hang": PAGE % ("hang", MINDS + "<script>onkeydown = e => { if (e.key == 'h') setTimeout(() => { for (;;); }, 50); }</script>")}
titles = lambda s: [t["title"] for t in s["tabs"]]


def write(b, seat, words):
    seat.click(500, 250)
    seat.type(words)
    b.until("written " + words, lambda s: b.eval("document.querySelector('textarea').value").endswith(words))


def asked(b):
    for _ in range(60):
        words = b.words("window").split("\n")
        if any("unsaved work" in w or "isn’t saved" in w for w in words):
            return words
        time.sleep(.05)
    raise AssertionError(f"no question, but {words}")


def quiet(b):
    time.sleep(.4)
    words = b.words("window").split("\n")
    assert not any("unsaved work" in w or "isn’t saved" in w for w in words), words


if __name__ == "__main__":
    seat = Seat()
    # The page that hangs is on a site of its own: pages of one site can share a process, and would hang with it.
    with site(PAGES) as (url, log), site(PAGES, host="127.0.0.3") as (other, _), Ichor(url + "/mail") as b:
        b.loaded()
        # Nothing typed: it goes without a word.
        seat.press("ctrl+w")
        b.until("gone at once", lambda s: not s["tabs"])
        seat.press("ctrl+shift+t")
        b.loaded()
        write(b, seat, "dear")
        seat.press("ctrl+w")
        assert "Lose what isn’t saved?" in asked(b)
        seat.press("esc")
        quiet(b)
        assert titles(b.state) == ["mail"] and b.eval("document.querySelector('textarea').value") == "dear"
        write(b, seat, " you")
        seat.press("ctrl+w")
        asked(b)
        seat.press("tab")
        seat.press("enter")
        b.until("gone after a yes", lambda s: not s["tabs"])

        # A page that doesn't mind closes at once.
        b.ask("open " + url + "/plain")
        b.until("plain", lambda s: titles(s) == ["plain"] and not s["tabs"][0]["loading"])
        write(b, seat, "a long answer")
        start = time.monotonic()
        seat.press("ctrl+w")
        b.until("closed", lambda s: not s["tabs"])
        print("closed in", round((time.monotonic() - start) * 1000), "ms")
        seat.press("ctrl+shift+t")
        b.until("back", lambda s: titles(s) == ["plain"] and not s["tabs"][0]["loading"])

        # A page that hangs can't object, so what was typed in it does. Without that it goes.
        b.ask("open " + other + "/hang")
        b.until("hang", lambda s: "hang" in titles(s) and not s["tabs"][s["active"]]["loading"])
        write(b, seat, "x")
        seat.type("h")
        time.sleep(.3)
        seat.press("ctrl+w")
        assert any("doesn’t answer" in w for w in asked(b))
        seat.press("tab")
        seat.press("enter")
        b.until("gone after a yes", lambda s: titles(s) == ["plain"])
        b.ask("open " + other + "/hang")
        b.until("hang", lambda s: "hang" in titles(s) and not s["tabs"][s["active"]]["loading"])
        seat.click(900, 700)
        seat.press("h")
        time.sleep(.3)
        start = time.monotonic()
        seat.press("ctrl+w")
        b.until("the hanging one is gone", lambda s: titles(s) == ["plain"])
        took = time.monotonic() - start
        assert took < 1, took

        # Several that mind: one question, and no means no for all of them.
        for name in ("mail", "form"):
            b.ask("open " + url + "/" + name)
            b.until(name, lambda s: s["tabs"][s["active"]]["title"] == name and not s["tabs"][s["active"]]["loading"])
            write(b, seat, "draft")
        before = titles(b.state)
        for keys in ("ctrl+shift+k", "ctrl+q"):
            seat.press(keys)
            words = asked(b)
            assert any("2 pages have unsaved work" in w for w in words), words
            if "SHOT" in os.environ:
                time.sleep(.5)
                b.shot(os.environ["SHOT"])
            seat.press("esc")
            quiet(b)
            assert titles(b.state) == before and b.process.poll() is None
        seat.press("ctrl+q")
        asked(b)
        seat.press("tab")
        seat.press("enter")
        assert b.process.wait(5) == 0
        print("took", round(took * 1000), "ms to close a page that hangs")
