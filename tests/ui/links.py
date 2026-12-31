"""Links that want a new tab, windows a script opens, the page menu, and links that lead out of the browser."""
import json
import os
from pathlib import Path
import time

from fixture import CLEAN, site
from ichor import LEFT, MIDDLE, RIGHT, Ichor, Seat

START = """<!doctype html><title>Start</title><style>body{margin:0;font:16px sans-serif}
a,button,p{position:absolute;left:0;width:300px;height:40px;display:block;margin:0;padding:0;border:0;background:#ddd}</style>
<a href=/blank target=_blank style='top:0'>new tab</a>
<a href=/plain style='top:50px'>plain</a>
<button style='top:100px' onclick="w=window.open('/popup','','width=300,height=200')">window</button>
<a href='mailto:someone@example.org' style='top:150px'>mail</a>
<button style='top:200px' onclick="for (let i = 0; i < 5; i++) window.open('/many' + i)">five windows</button>
<p style='top:250px' id=words>heliotrope (a flower)</p>
<a href='nothere:x' style='top:300px'>unknown app</a>
<script>setTimeout(() => open('/unasked'), 50); addEventListener('message', e => document.title = e.data)</script>"""
POPUP = """<title>Popup</title><script src=/ads.bundle.js></script><script src=/ok.js></script>
<script>opener.postMessage('Signed in as ' + document.cookie, '*'); setTimeout(() => close(), 900)</script>"""
PAGES = {"/": START, "/popup": POPUP, "/ok.js": "", "/ads.bundle.js": "", "/search": "<title>Results</title>",
         **{"/" + n: f"<title>{n}</title>{n}" for n in ("blank", "plain", "unasked", *[f"many{i}" for i in range(5)])}}


def handler():
    """A mail program for this hidden desktop. It only writes down what it was given."""
    apps = Path(os.environ["XDG_DATA_HOME"]) / "applications"
    apps.mkdir(parents=True)
    note = Path(os.environ["ICHOR_ROOT"]) / "mail"
    script = Path(os.environ["ICHOR_ROOT"]) / "mail.sh"
    script.write_text(f'#!/bin/sh\n{CLEAN}echo "$1" > {note}\n')
    script.chmod(0o755)
    (apps / "pen.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=Pen & Paper\nExec={script} %u\nMimeType=x-scheme-handler/mailto;\n")
    config = Path(os.environ["XDG_CONFIG_HOME"])
    config.mkdir(parents=True, exist_ok=True)
    (config / "mimeapps.list").write_text("[Default Applications]\nx-scheme-handler/mailto=pen.desktop\n")
    return note


X, Y = 230 + 100, 42 + 20
titles = lambda s: [t["title"] for t in s["tabs"]]
front = lambda s: s["tabs"][s["active"]]["title"]


def run(b, url, log, searches):
    b.loaded()
    b.eval("document.cookie = 'me'")
    time.sleep(.3)
    assert titles(b.state) == ["Start"] and "/unasked" not in log, "a page may not open windows by itself"

    seat.click(X, Y)
    b.until("new tab in front", lambda s: titles(s) == ["Start", "blank"] and front(s) == "blank")
    seat.press("ctrl+w")
    b.until("back where the link was", lambda s: titles(s) == ["Start"])

    # Behind: the page stays, the new ones load and line up in the order of the clicks.
    seat.click(X, Y + 50, MIDDLE)
    b.until("behind", lambda s: titles(s) == ["Start", "plain"] and front(s) == "Start")
    seat.key(0xFFE3, True)
    seat.click(X, Y, LEFT)
    seat.key(0xFFE3, False)
    b.until("in order", lambda s: titles(s) == ["Start", "plain", "blank"] and front(s) == "Start" and not s["tabs"][2]["loading"])
    seat.press("ctrl+2")
    b.until("the one behind", lambda s: front(s) == "plain")
    assert b.eval("innerWidth") == 1050
    seat.press("ctrl+1")
    seat.press("ctrl+shift+k")
    b.until("cleared", lambda s: not s["tabs"])
    seat.press("ctrl+shift+t")
    b.until("restored", lambda s: len(s["tabs"]) == 3)
    for _ in range(2):
        seat.press("ctrl+9")
        seat.press("ctrl+w")
    b.until("alone", lambda s: titles(s) == ["Start"])

    # A sign-in window: it talks to the page that opened it, the ad blocker watches it, and it closes itself.
    closed = b.state["closed"]
    b.eval("document.cookie = 'me'")
    seat.click(X, Y + 100)
    b.until("window as a tab", lambda s: len(s["tabs"]) == 2 and front(s) == "Popup")
    b.until("closed itself", lambda s: titles(s) == ["Signed in as me"])
    assert "/ok.js" in log and "/ads.bundle.js" not in log
    assert b.state["closed"] == closed, "nothing to bring back"
    seat.click(X, Y + 200)
    time.sleep(.8)
    assert titles(b.state) == ["Signed in as me", "many0"], "one click opens one window"
    seat.press("ctrl+w")
    b.until("alone again", lambda s: len(s["tabs"]) == 1)

    # Another program: only after a yes.
    seat.click(X, Y + 150)
    time.sleep(.5)
    b.shot(os.environ.get("SHOT", "/dev/null")) if "SHOT" in os.environ else None
    seat.press("esc")
    time.sleep(.3)
    assert not mail.exists() and len(b.state["tabs"]) == 1
    seat.click(X, Y + 150)
    time.sleep(.5)
    # Enter alone means no.
    seat.press("tab")
    seat.press("enter")
    end = time.monotonic() + 5
    while not mail.exists() and time.monotonic() < end:
        time.sleep(.05)
    assert mail.read_text().strip() == "mailto:someone@example.org"
    seat.click(X, Y + 300)
    time.sleep(.3)
    assert len(b.state["tabs"]) == 1

    # The menu of a page: ours come first.
    seat.click(X, Y + 50, RIGHT)
    time.sleep(.4)
    if "SHOT" in os.environ:
        b.shot(os.environ["SHOT"].replace(".png", "-menu.png"))
    seat.press("enter")
    b.until("from the menu", lambda s: len(s["tabs"]) == 2 and s["active"] == 0 and s["tabs"][1]["title"] == "plain")
    seat.double(X - 70, Y + 240)
    b.until("a marked word", lambda s: b.eval("getSelection().toString()") == "heliotrope")
    seat.click(X - 70, Y + 240, RIGHT)
    time.sleep(.4)
    if "SHOT" in os.environ:
        b.shot(os.environ["SHOT"].replace(".png", "-words.png"))
    seat.press("enter")
    b.until("a search, after the link opened before it", lambda s: len(s["tabs"]) == 3 and s["active"] == 2 and front(s) == "Results")
    assert "/search?q=heliotrope" in searches
    b.log.flush()
    text = Path(b.log.name).read_text()
    assert "CRITICAL" not in text, text
    print("New tabs, order, sign-in windows, blocked pop-ups, mail program and page menu passed")


if __name__ == "__main__":
    seat, mail = Seat(), handler()
    data = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    with site(PAGES, host="127.0.0.2") as (url, log), site(PAGES) as (engine, log2):
        data.mkdir(parents=True, mode=0o700)
        (data / "preferences.json").write_text(json.dumps({"engine": 5, "custom": engine + "/search?q=%s"}))
        with Ichor(url) as b:
            run(b, url, log, log2)
