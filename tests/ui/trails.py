"""After a restart each tab still has its way back, closed tabs still come back, and the window has its size. What was typed
or sent in a form is in no file, a private tab leaves none, and with the history the ways go too."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat

CLEAR = 0x71000005
DATA = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
WORD, WRITTEN = "hunter-of-secrets", "a letter nobody finished"


def front(s):
    return s["tabs"][s["active"]]


def titled(b, title):
    b.until(title, lambda s: front(s)["title"] == title and not front(s)["loading"])


def go(b, url, title):
    b.eval(f"(location.href = '{url}', 1)")
    titled(b, title)


def trails():
    return sorted(p for p in (DATA / "trails").glob("*")) if (DATA / "trails").exists() else []


def page(name, more=""):
    return f"<title>{name}</title><body style='height:5000px'>{name}{more}"


if __name__ == "__main__":
    seat = Seat()
    form = f"<form method=post action=/wrong><input name=word type=password value='{WORD}'><input name=note id=note></form>"
    pages = {"/" + n: page(n) for n in ("one", "two", "three", "four", "plain", "hidden")} | {"/login": page("login", form), "/wrong": page("wrong", form)}
    with site(pages) as (url, log):
        with Ichor(url + "/one") as b:
            b.loaded()
            go(b, url + "/two", "two")
            b.eval("(history.pushState({step: 7}, '', '/two?in-app'), document.title = 'inside', 1)")
            titled(b, "inside")
            go(b, url + "/three", "three")
            # Another one fails to sign in, writes something, and goes on.
            b.ask(f"open {url}/login")
            titled(b, "login")
            b.eval(f"(document.getElementById('note').value = '{WRITTEN}', document.forms[0].submit(), 1)")
            titled(b, "wrong")
            b.eval(f"(document.getElementById('note').value = '{WRITTEN}', 1)")
            go(b, url + "/plain", "plain")
            # One that gets closed.
            b.ask(f"open {url}/one")
            titled(b, "one")
            go(b, url + "/four", "four")
            seat.press("ctrl+w")
            b.until("closed", lambda s: len(s["tabs"]) == 2)
            # A private one.
            seat.press("ctrl+shift+n")
            b.until("private field", lambda s: s["field_open"])
            seat.type(url + "/hidden")
            seat.press("enter")
            titled(b, "hidden")
            seat.press("ctrl+w")
            b.until("the private one closed", lambda s: len(s["tabs"]) == 2)
            # Also without an orderly end: everything is written a few seconds later.
            end = time.monotonic() + 10
            while len(trails()) < 3 and time.monotonic() < end:
                time.sleep(.2)
            assert len(trails()) == 3, trails()
        files = trails()
        assert len(files) == 3 and all(p.stat().st_mode & 0o077 == 0 for p in files), files
        everything = b"".join(p.read_bytes() for p in files + [DATA / "session.json"])
        for secret in (WORD, WRITTEN, "hidden"):
            assert secret.encode() not in everything and secret.replace(" ", "+").encode() not in everything, secret
        log.clear()

        with Ichor() as b:
            b.loaded()
            # Nothing but the page in front is asked for.
            assert len([p for p in log if p != "/favicon.ico"]) == 1, log
            there = {t["title"]: i for i, t in enumerate(b.state["tabs"])}
            seat.press(f"ctrl+{there['three'] + 1}")
            titled(b, "three")
            for step in ("two?in-app", "two", "one"):
                seat.press("alt+left")
                b.until(step, lambda s: front(s)["url"] == f"{url}/{step}")
            titled(b, "one")
            seat.press("alt+right")
            titled(b, "two")
            # The answer to a form is asked for again by its address alone.
            seat.press(f"ctrl+{there['plain'] + 1}")
            titled(b, "plain")
            # The tab closed before the restart.
            seat.press("ctrl+shift+t")
            b.until("the closed one", lambda s: len(s["tabs"]) == 3 and front(s)["title"] == "four")
            b.loaded()
            seat.press("alt+left")
            titled(b, "one")
            assert len(trails()) == 3, trails()
            # With the history the ways on disk go too, at once and for good. The open tabs still go back.
            b.ask("open ichor:history")
            seat.click(*b.where(CLEAR))
            time.sleep(.4)
            seat.press("down")
            seat.press("enter")
            b.until("no history", lambda s: s["past"] == [])
            b.until("no way on disk", lambda _: not trails())
            seat.press("ctrl+w")
            titled(b, "one")
            seat.press("alt+right")
            titled(b, "four")
            time.sleep(4.5)
            assert not trails(), trails()
        assert not trails() and b"/four" in (DATA / "session.json").read_bytes()
        # A window of another size.
        saved = json.loads((DATA / "session.json").read_text())
        assert saved["wide"] > 300 and saved["tall"] > 300, saved
        (DATA / "session.json").write_text(json.dumps(saved | {"wide": 900, "tall": 600, "full": False}))
        with Ichor() as b:
            b.loaded()
            b.until("a smaller window", lambda _: list(b.bounds("window")[2:]) == [900, 600])
    print("After a restart: the way back in every tab, also inside an app, closed tabs, and no secret on disk")
