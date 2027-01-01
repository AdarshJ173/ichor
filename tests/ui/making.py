"""A strong password for a new account: offered only where one is made, filled into both fields with a click, kept as soon as
it is sent, and never offered where it would be lost."""
import re
import time
from pathlib import Path

from asking import go, picture
from fixture import site
from ichor import Ichor, Seat
from logins import LOOK, FORM, CHANGE, keyring, known

JOIN = """<!doctype html><title>Join</title>""" + LOOK + """<form method=post action=/done><input name=email type=email autocomplete=username style='top:60px'>
<input name=one type=password autocomplete=new-password %s style='top:110px'><input name=two type=password autocomplete=new-password %s style='top:160px'>
<button style='top:210px'>Create account</button></form><script>window.heard=0;addEventListener('input',()=>heard++)</script>"""
# Says nothing about its field, but its address and its button do.
PLAIN = """<!doctype html><title>Register</title>""" + LOOK + """<form method=post action=/done><input name=user style='top:60px'><input name=pw type=password style='top:110px'><button style='top:160px'>Register</button></form>"""
PAGES = {"/": FORM % ("Sign in", "/done"), "/join": JOIN % ("", ""), "/short": JOIN % ("maxlength=12", "maxlength=12"), "/register": PLAIN,
         "/change": CHANGE, "/changed": "<title>Changed</title>", "/done": "<title>Welcome</title><h1>Welcome</h1>"}
STRONG = re.compile(r"[a-zA-Z2-9]{6}-[a-zA-Z2-9]{6}-[a-zA-Z2-9]{6}")
OFFER = ["Use a strong password Ichor keeps it"]


if __name__ == "__main__":
    daemon = keyring()
    seat = Seat()
    with site(PAGES) as (url, log), Ichor(url + "/") as b:
        b.loaded()

        def press(y):
            left, top, _, _ = b.bounds(b.tab, "view")
            seat.click(left + 180, top + y)

        def values():
            return b.eval("[...document.querySelectorAll('[type=password]')].map(x=>x.value).join(' ')").split(" ")

        def offered(y):
            press(y)
            b.until("the offer", lambda s: s["logins"] == OFFER)
            time.sleep(.45)

        def keep(name):
            end = time.monotonic() + 3
            while not known(name) and time.monotonic() < end:
                time.sleep(.05)
            return known(name)

        # A place to sign in is not one to make a password.
        press(127)
        time.sleep(.4)
        assert b.state["logins"] == []

        go(b, url + "/join")
        press(77)
        seat.type("ada@example.org")
        offered(127)
        picture(b, "making")
        assert values() == ["", ""], "filled in without a click"
        seat.click(*b.where("login", 0))
        b.until("gone", lambda s: s["logins"] == [])
        time.sleep(.3)
        one, two = values()
        assert one == two and STRONG.fullmatch(one) and b.eval("heard") >= 17, (one, two)
        assert not known("ada@example.org"), "kept before it was sent"
        seat.press("enter")
        b.until("in", lambda s: s["tabs"][s["active"]]["title"] == "Welcome")
        assert keep("ada@example.org") == one
        time.sleep(1.8)
        assert not b.state["want"], "asked about one it has just kept"

        # A field that takes less, and another password than before. This name has one, so the person is asked.
        go(b, url + "/short")
        press(77)
        seat.type("ada@example.org")
        offered(127)
        seat.click(*b.where("login", 0))
        time.sleep(.4)
        short = values()[0]
        assert len(short) == 12 and re.search("[a-z]", short) and re.search("[A-Z]", short) and re.search("[2-9]", short) and short == values()[1], short
        seat.press("enter")
        b.until("the question", lambda s: s["want"] == f"{url} 128 ada@example.org")
        time.sleep(.55)
        assert known("ada@example.org") == one, "replaced without a yes"
        seat.press("esc")
        b.until("not now", lambda s: not s["want"])

        # With the keyboard alone, on a page that doesn't say what its field is for.
        go(b, url + "/register")
        press(77)
        seat.type("bo")
        seat.press("tab")
        b.until("the offer", lambda s: s["logins"] == OFFER)
        time.sleep(.45)
        seat.press("down")
        time.sleep(.1)
        seat.press("enter")
        time.sleep(.4)
        made = values()[0]
        assert STRONG.fullmatch(made) and made != one
        # Changed by hand, it is the person's own: Ichor asks as always.
        seat.type("x")
        seat.press("enter")
        b.until("the question", lambda s: s["want"] == f"{url} 64 bo")
        time.sleep(.55)
        assert not known("bo")
        seat.press("esc")
        b.until("not now", lambda s: not s["want"])

        # The change of a password: the old field is left alone.
        go(b, url + "/change")
        press(77)
        time.sleep(.4)
        assert b.state["logins"] != OFFER
        seat.press("esc")
        press(77)
        seat.press("ctrl+a")
        seat.type("old-one")
        offered(127)
        seat.click(*b.where("login", 0))
        time.sleep(.4)
        old, new, again = values()
        assert old == "old-one" and new == again and STRONG.fullmatch(new), (old, new, again)

        # Writing one's own sends the offer away.
        go(b, url + "/join")
        offered(127)
        seat.type("m")
        b.until("gone", lambda s: s["logins"] == [])
        assert values()[0] == "m"

        # Nothing is kept in a private tab, so nothing is made up there.
        seat.press("ctrl+shift+n")
        b.until("field", lambda s: s["field_open"])
        seat.type(url + "/join")
        seat.press("enter")
        b.until("there", lambda s: s["tabs"][s["active"]]["ephemeral"] and s["tabs"][s["active"]]["title"] == "Join" and not s["tabs"][s["active"]]["loading"])
        time.sleep(.3)
        press(127)
        time.sleep(.4)
        assert b.state["logins"] == []
        text = Path(b.log.name).read_text(errors="replace")
        assert one not in text and made not in text and "CRITICAL" not in text
    daemon.kill()
    print("A strong password: offered where one is made, in both fields, kept once sent, shorter where it must be, and never in private")
