"""What was typed on a page is there again after a restart, a crash and for a tab that was closed. No password, card number or
code gets to the disk, nothing from a private tab does, and what was sent is gone from there."""
import os
from pathlib import Path
import time

import psutil

from fixture import site
from ichor import Ichor, Seat

DATA = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
LOOK = "<style>body{margin:0}input,textarea,select,div,button{position:absolute;left:20px;width:300px;height:34px;box-sizing:border-box;margin:0}</style>"
# One field comes late, one is emptied when the page wakes up, and one only opens with a click.
FORM = "<!doctype html><title>Form</title>" + LOOK + """<form method=post action=/sent>
<input id=subject style='top:20px'><textarea name=note style='top:70px'></textarea><div contenteditable id=letter style='top:120px;outline:1px solid'></div>
<input type=checkbox name=agree style='top:170px;width:34px'><input type=password name=word style='top:220px'><input name=cardnumber autocomplete=cc-number style='top:270px'>
<input id=waking style='top:320px'><button type=button id=reply style='top:420px'>Reply</button><button style='top:470px'>Send</button></form>
<script>setTimeout(() => waking.value = '', 300);
const add = (id, top) => document.forms[0].insertAdjacentHTML('beforeend', `<input id=${id} style='top:${top}px'>`);
setTimeout(() => add('late', 370), 900);
reply.onclick = () => add('answer', 520);</script>"""
TEXTS = {"#subject": (37, "the subject"), "[name=note]": (87, "a letter nobody finished"), "#letter": (137, "words in an editor"),
         "#waking": (337, "emptied once"), "#late": (387, "came late"), "#answer": (537, "a reply")}
SECRETS = {"[name=word]": (237, "hunter-of-secrets"), "[name=cardnumber]": (287, "4111222233334444")}


def on_disk():
    return b"".join(p.read_bytes() for p in DATA.rglob("*") if p.is_file())


def typed():
    return [p for p in (DATA / "trails").glob("*.typed")] if (DATA / "trails").exists() else []


def soon(what, test, seconds=9):
    end = time.monotonic() + seconds
    while not test():
        assert time.monotonic() < end, what
        time.sleep(.1)


if __name__ == "__main__":
    seat = Seat()
    with site({"/": FORM, "/sent": "<title>Sent</title>", "/other": "<title>Other</title>"}) as (url, _):
        def front(b, title):
            b.until(title, lambda s: s["tabs"][s["active"]]["title"] == title and not s["tabs"][s["active"]]["loading"])

        def press(b, y, x=100):
            left, top, _, _ = b.bounds(b.tab, "view")
            seat.click(left + x, top + y)
            time.sleep(.05)

        def write(b):
            b.until("the late field", lambda _: b.eval("!!document.querySelector('#late')"))
            press(b, 437)
            b.until("the reply", lambda _: b.eval("!!document.querySelector('#answer')"))
            for y, text in [*TEXTS.values(), *SECRETS.values()]:
                press(b, y)
                seat.type(text)
            press(b, 187, 37)

        def holds(b, query):
            return b.eval(f"(e => e ? e.value ?? e.innerText : null)(document.querySelector('{query}'))")

        def check(b, how):
            for query, (_, text) in TEXTS.items():
                if query == "#answer":
                    assert holds(b, query) is None
                    press(b, 437)
                soon(f"{how}: {query} holds {holds(b, query)!r}", lambda: holds(b, query) == text)
            assert b.eval("document.querySelector('[name=agree]').checked"), how
            time.sleep(.6)
            for query, (_, text) in {**TEXTS, **{q: (y, "") for q, (y, _) in SECRETS.items()}}.items():
                assert holds(b, query) == text, (how, query, holds(b, query))

        def nothing_secret():
            disk = on_disk()
            assert not any(text.encode() in disk for _, text in SECRETS.values()), "A secret is on the disk"

        with Ichor(url + "/") as b:
            front(b, "Form")
            write(b)
            soon("nothing on the disk while it is typed", lambda: typed() and all(w in typed()[0].read_bytes() for w in (b"a reply", b"agree")))
            assert typed()[0].stat().st_mode & 0o777 == 0o600
            nothing_secret()
            # The page's process ends, as in a crash.
            renderers = [p for p in psutil.Process(b.process.pid).children(recursive=True) if p.name() == "WebKitWebProcess"]
            for p in renderers:
                p.kill()
            b.until("the crash", lambda s: "crashed" in s["tabs"][s["active"]]["title"])
            seat.press("ctrl+r")
            front(b, "Form")
            check(b, "after a crash")
        nothing_secret()
        print("Back after a crash, and no secret on the disk")

        with Ichor() as b:
            front(b, "Form")
            check(b, "after a restart")
            # Closed, and back again.
            seat.press("ctrl+t")
            time.sleep(.5)
            seat.type(url + "/other")
            seat.press("enter")
            front(b, "Other")
            seat.press("ctrl+tab")
            front(b, "Form")
            seat.press("ctrl+w")
            b.until("closed", lambda s: len(s["tabs"]) == 1)
            seat.press("ctrl+shift+t")
            front(b, "Form")
            check(b, "after it was closed")
            press(b, 487)
            front(b, "Sent")
            soon("still on the disk after it was sent", lambda: not any(b"a letter nobody" in p.read_bytes() for p in typed()))
        print("Back after a restart and in a closed tab, gone after it was sent")

        with Ichor("--private", url + "/") as b:
            front(b, "Form")
            write(b)
            time.sleep(5.5)
            assert not any(text.encode() in on_disk() for _, text in TEXTS.values()), "A private tab left something"
        assert not any(text.encode() in on_disk() for _, text in TEXTS.values()), "A private tab left something"
        print("Nothing from a private tab")
