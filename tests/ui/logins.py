"""Passwords: a real keyring takes them, one of its own for this test. A sign-in that worked is followed by a question, one
that failed is not; a field offers what fits its site, and only a click fills it in."""
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qs

from asking import go, kept, picture, quiet
from fixture import site
from ichor import Ichor, Seat

LOOK = "<style>body{margin:0;font:15px sans-serif}input,button,login-field{position:absolute;left:60px;width:260px;height:34px;box-sizing:border-box}</style>"
FORM = """<!doctype html><title>%s</title>""" + LOOK + """<form method=post action=%s>
<input name=email autocomplete=username style='top:60px'><input name=word type=password style='top:110px'>
<button style='top:160px'>Sign in</button></form><script>window.heard=0;addEventListener('input',()=>heard++)</script>"""
# Without a form, each field in a shadow root, and nothing loads: the app just takes them away when it likes the password.
APP = """<!doctype html><title>App</title>""" + LOOK + """<login-field style='top:60px' kind=text></login-field><login-field style='top:110px' kind=password></login-field>
<button style='top:160px'>Go on</button><p id=no></p><script>customElements.define('login-field',class extends HTMLElement{connectedCallback(){
const r=this.attachShadow({mode:'open'});r.innerHTML=`<style>input{width:260px;height:34px;box-sizing:border-box}</style><input id=user type=${this.getAttribute('kind')}>`}});
document.querySelector('button').onclick=()=>setTimeout(()=>{const f=[...document.querySelectorAll('login-field')];
if(f[1].shadowRoot.querySelector('input').value=='blue-door'){f.forEach(x=>x.remove());document.title='In'}else no.textContent='Wrong'},150)</script>"""
CHANGE = """<!doctype html><title>Change</title>""" + LOOK + """<form method=post action=/changed><input type=password name=old style='top:60px'>
<input type=password name=new autocomplete=new-password style='top:110px'><input type=password name=again style='top:160px'><button style='top:210px'>Change</button></form>"""


def signed(request):
    sent = parse_qs(getattr(request, "sent", ""))
    if sent.get("word") not in (["green-tree"], ["tall-ship"]):
        return FORM % ("Wrong", "/hello")
    return 303, {"Location": "/home"}, ""


PAGES = {"/": FORM % ("Sign in", "/hello"), "/hello": signed, "/home": "<title>Welcome</title><h1>Welcome</h1>", "/app": APP,
         "/name": """<!doctype html><title>Name</title>""" + LOOK + "<form action=/word><input name=user autocomplete=username style='top:60px'><button style='top:110px'>Next</button></form>",
         "/word": """<!doctype html><title>Word</title>""" + LOOK + "<form method=post action=/hello><input name=word type=password style='top:60px'><button style='top:110px'>Next</button></form>",
         "/change": CHANGE, "/changed": "<title>Changed</title>"}


def keyring():
    daemon = subprocess.Popen(["gnome-keyring-daemon", "--unlock", "--components=secrets", "--foreground"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    daemon.stdin.write(b"only for this test")
    daemon.stdin.close()
    end = time.monotonic() + 5
    while subprocess.run(["secret-tool", "lookup", "is", "there"], capture_output=True).stderr and time.monotonic() < end:
        time.sleep(.05)
    return daemon


def known(name):
    return subprocess.run(["secret-tool", "lookup", "xdg:schema", "io.github.AdarshJ173.Ichor.Login", "name", name], capture_output=True, text=True).stdout


if __name__ == "__main__":
    daemon = keyring()
    seat = Seat()
    with site(PAGES) as (url, log), site({**PAGES, "/around": ""}, "127.0.0.2") as (other, _), Ichor(url + "/") as b:
        b.loaded()

        def at(x, y):
            left, top, _, _ = b.bounds(b.tab, "view")
            return left + x, top + y

        def fill(name, word, ys=(77, 127), end="enter"):
            for text, y in ((name, ys[0]), (word, ys[1])):
                if text is not None:
                    seat.click(*at(180, y))
                    seat.press("ctrl+a")
                    seat.type(text)
            if end:
                seat.press(end)

        def asks(name, what=64):
            b.until("the question", lambda s: s["want"] == f"{url} {what} {name}".strip())
            time.sleep(.55)

        # Nothing is known yet: no list, and a wrong password is nobody's to keep.
        seat.click(*at(180, 77))
        time.sleep(.3)
        assert b.state["logins"] == []
        fill("ada@example.org", "wrong")
        b.until("refused", lambda s: s["tabs"][s["active"]]["title"] == "Wrong" and not s["tabs"][s["active"]]["loading"])
        time.sleep(1.6)
        assert not b.state["want"], "asked about a wrong one"

        # The right one leads on, and then the question comes.
        fill("ada@example.org", "green-tree")
        asks("ada@example.org")
        picture(b, "logins-question")
        assert not known("ada@example.org"), "kept without a yes"
        seat.click(*b.where("want_yes"))
        end = time.monotonic() + 3
        while not known("ada@example.org") and time.monotonic() < end:
            time.sleep(.05)
        assert known("ada@example.org") == "green-tree"

        # Back at the form, one click under the field fills both, and the page hears of it. Nothing happens without that click.
        go(b, url + "/")
        assert b.eval("document.querySelector('[name=word]').value") == ""
        seat.click(*at(180, 127))
        b.until("the list", lambda s: s["logins"] == ["ada@example.org "])
        picture(b, "logins-list")
        assert b.eval("document.querySelector('[name=word]').value") == ""
        time.sleep(.45)
        seat.click(*b.where("login", 0))
        b.until("gone", lambda s: s["logins"] == [])
        time.sleep(.3)
        assert b.eval("[email.value,word.value,heard].join()".replace("email", "document.forms[0].email").replace("word", "document.forms[0].word")) == "ada@example.org,green-tree,2"
        # Sent again as it is: Ichor knows it, so it asks nothing.
        seat.press("enter")
        b.until("in", lambda s: s["tabs"][s["active"]]["title"] == "Welcome")
        time.sleep(1.8)
        assert not b.state["want"], "asked about one it knows"

        # With the keyboard alone, and Escape sends the list away.
        go(b, url + "/")
        seat.click(*at(180, 77))
        b.until("the list", lambda s: s["logins"])
        seat.press("esc")
        b.until("gone", lambda s: s["logins"] == [])
        seat.press("tab")
        b.until("the list", lambda s: s["logins"])
        time.sleep(.45)
        seat.press("down")
        time.sleep(.1)
        seat.press("enter")
        b.until("gone", lambda s: s["logins"] == [])
        time.sleep(.3)
        assert b.eval("document.forms[0].word.value") == "green-tree"
        # Typing means one doesn't need it.
        seat.click(*at(180, 77))
        b.until("the list", lambda s: s["logins"])
        seat.type("x")
        b.until("gone", lambda s: s["logins"] == [])

        # A new password for the same name.
        go(b, url + "/")
        fill("ada@example.org", "tall-ship")
        asks("ada@example.org", 128)
        seat.click(*b.where("want_yes"))
        time.sleep(.3)
        assert known("ada@example.org") == "tall-ship"

        # First the name, then the password on the next page.
        go(b, url + "/name")
        fill("bo", None, (77, 0))
        b.until("the next", lambda s: s["tabs"][s["active"]]["title"] == "Word")
        time.sleep(.3)
        fill(None, "green-tree", (0, 77))
        asks("bo")
        seat.press("esc")
        b.until("not now", lambda s: not s["want"])
        assert not known("bo")

        # An app that goes nowhere, with its fields in shadow roots.
        go(b, url + "/app")
        fill("cy", "red", (77, 127), None)
        seat.click(*at(180, 177))
        time.sleep(1.2)
        assert b.eval("no.textContent") == "Wrong" and not b.state["want"]
        fill("cy", "blue-door", (77, 127), None)
        seat.click(*at(180, 177))
        asks("cy")
        seat.click(*b.where("want_yes"))
        time.sleep(.3)
        assert known("cy") == "blue-door"

        # The change of a password: the new one counts, not the old one.
        go(b, url + "/change")
        for y, word in ((77, "tall-ship"), (127, "new-moon"), (177, "new-moon")):
            seat.click(*at(180, y))
            seat.type(word)
        seat.press("enter")
        asks("", 128)
        seat.press("esc")
        b.until("not now", lambda s: not s["want"])

        # Another site gets nothing, not even as the page around this one, and neither does a click somewhere else.
        go(b, other + "/")
        seat.click(*at(180, 127))
        time.sleep(.4)
        assert b.state["logins"] == []
        b.eval(f"document.body.innerHTML='<iframe src=\"{url}/\" style=\"position:absolute;inset:0;width:600px;height:400px;border:0\"></iframe>',1")
        time.sleep(.6)
        seat.click(*at(180, 127))
        time.sleep(.4)
        assert b.state["logins"] == [], "offered inside a frame"

        # Never here: remembered for this site.
        go(b, other + "/")
        fill("dee", "green-tree")
        b.until("the question", lambda s: s["want"] == f"{other} 64 dee")
        time.sleep(.55)
        seat.click(*b.where("want_no"))
        b.until("kept", lambda s: kept() == {other: (0, 64)})
        go(b, other + "/")
        fill("dee", "green-tree")
        b.until("in", lambda s: s["tabs"][s["active"]]["title"] == "Welcome")
        time.sleep(1.8)
        assert not b.state["want"] and not known("dee")

        # A private tab keeps nothing, and still gets what one clicks.
        seat.press("ctrl+shift+n")
        b.until("field", lambda s: s["field_open"])
        seat.type(url + "/")
        seat.press("enter")
        b.until("there", lambda s: s["tabs"][s["active"]]["ephemeral"] and s["tabs"][s["active"]]["title"] == "Sign in" and not s["tabs"][s["active"]]["loading"])
        time.sleep(.3)
        fill("eve", "green-tree")
        b.until("in", lambda s: s["tabs"][s["active"]]["title"] == "Welcome")
        time.sleep(1.8)
        assert not b.state["want"] and not known("eve")

        # All of them in the settings: copied, and forgotten after a question.
        seat.press("ctrl+,")
        time.sleep(.4)
        seat.click(*b.section("Privacy"))
        b.until("the names", lambda s: sorted(k.split()[0] for k in s["keys"]) == ["ada@example.org", "cy"])
        time.sleep(.3)
        picture(b, "logins-settings")
        which = [k.split()[0] for k in b.state["keys"]].index("cy")
        seat.click(*b.where("key_copy", which * 4))
        time.sleep(.4)
        picture(b, "logins-copied")
        for answer, left in (("esc", "blue-door"), ("enter", "")):
            seat.click(*b.where("key_forget", which * 4))
            time.sleep(.4)
            seat.press("tab")
            seat.press(answer)
            time.sleep(.4)
            assert known("cy") == left, "forgotten without a yes" if left else "still there"
        b.until("one less", lambda s: [k.split()[0] for k in s["keys"]] == ["ada@example.org"])
        # What was copied, pasted into the line that searches the settings.
        seat.click(*b.where("settings_find"))
        seat.press("ctrl+v")
        b.until("the password", lambda s: s["searched"] == "blue-door")
        assert known("ada@example.org") == "tall-ship"
        quiet(b)
    saved = "".join(p.read_text(errors="replace") for p in (Path(os.environ["XDG_DATA_HOME"]) / "ichor").rglob("*.json*"))
    assert not any(word in saved for word in ("green-tree", "tall-ship", "blue-door", "new-moon")), "a password in the profile"
    daemon.terminate()
    print("logins ok: asked after 4 that worked and none of 3 that failed, were known or private; filled with a click and with keys")
