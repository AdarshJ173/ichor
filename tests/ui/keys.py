"""Keys that web apps need go to the page first. Ichor acts on them when the page has no use for them, or has stopped answering.
Keys for tabs, windows, back, forward and reload always stay with the person."""
import json
import time

from fixture import site
from ichor import Ichor, Seat

LISTEN = "<script>let got=[],seen=e=>{if(['Control','Shift','Alt'].includes(e.key))return;got.push(e.code+(e.shiftKey?' shift':''));if(window.greedy)e.preventDefault()};addEventListener('keydown',seen)</script>"
PAGES = {
    "/": "<title>plain</title>" + LISTEN + "<p style='margin-bottom:3000px'>text",
    "/app": "<title>app</title><script>greedy=true</script>" + LISTEN + "<p>text",
    "/write": "<title>write</title>" + LISTEN + "<textarea id=e autofocus rows=20 cols=80>words</textarea>",
    "/edit": "<title>edit</title>" + LISTEN + "<div contenteditable id=e style='font-size:40px'>words</div>",
    "/hang": "<title>hang</title><p>text",
    "/slow": lambda _: (time.sleep(6), (200, {}, b"late"))[1],
}
FIRST = {"ctrl+b": "KeyB", "ctrl+s": "KeyS", "ctrl+m": "KeyM", "ctrl+f": "KeyF", "ctrl+d": "KeyD", "ctrl+h": "KeyH", "ctrl+j": "KeyJ", "ctrl+g": "KeyG",
         "ctrl+p": "KeyP", "ctrl+l": "KeyL", "ctrl+shift+c": "KeyC shift", "ctrl+shift+k": "KeyK shift", "ctrl+shift+o": "KeyO shift",
         "ctrl+shift+d": "KeyD shift", "ctrl+shift+l": "KeyL shift", "ctrl+shift+e": "KeyE shift", "ctrl+=": "Equal", "ctrl+-": "Minus", "f2": "F2", "f3": "F3", "f10": "F10",
         "ctrl+k": "KeyK", "alt+d": "KeyD", "f6": "F6"}
# What these do can be seen in the state or the log.
SEEN = ["ctrl+s", "ctrl+m", "ctrl+d", "ctrl+h", "ctrl+j", "ctrl+b", "ctrl+shift+o", "ctrl+l", "ctrl+r", "ctrl+f", "ctrl+=", "ctrl+-", "ctrl+shift+d", "ctrl+shift+l", "ctrl+shift+e", "f5",
        "ctrl+k", "alt+d", "f6", "ctrl+f5", "shift+f5", "ctrl+n", "ctrl+f4", "ctrl+shift+delete"]

if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (url, log), Ichor(url) as b:
        b.loaded()
        state = lambda: {k: v for k, v in b.state.items() if k in ("find", "sidebar", "side_visible", "field_open", "files_open", "marks", "past", "tabs", "active")}

        def visit(path, title):
            b.ask(f"open {url}{path}")
            b.until(title, lambda s: s["tabs"][s["active"]]["title"] == title)
            b.loaded()

        # A page that uses every key: it gets each one once, and Ichor does nothing.
        visit("/app", "app")
        seat.click(900, 500)
        before, visits = state(), len(log)
        for chord, code in FIRST.items():
            seat.press(chord)
            time.sleep(.12)
            got = b.eval("got.splice(0).join()")
            assert got == code, (chord, got)
        assert state() == before and len(log) == visits, (before, state())
        # Not even such a page can hold on to its tab.
        seat.press("ctrl+t")
        b.until("the field", lambda s: s["field_open"])
        seat.press("esc")
        # Without one, every key does what Ichor has for it, also while a person writes.
        lost = []
        for path, title in (("/", "plain"), ("/write", "write")):
            for chord in SEEN:
                visit(path, title)
                seat.click(900 if path == "/" else 500, 500 if path == "/" else 300)
                look = lambda: (json.dumps(b.state), b.words(), len(log))
                time.sleep(.15)
                before, end = look(), time.monotonic() + 1
                seat.press(chord)
                while time.monotonic() < end and look() == before:
                    time.sleep(.03)
                if time.monotonic() >= end:
                    lost.append((title, chord))
                seat.press("esc")
                if chord in ("ctrl+s", "ctrl+shift+l", "ctrl+shift+e", "ctrl+shift+d"):
                    seat.press(chord)
                b.ask(f"show {b.state['active']}")
        assert not lost, lost
        # What is left of a sign-in and of the past is one key away.
        visit("/", "plain")
        seat.press("ctrl+shift+delete")
        b.until("settings", lambda s: s["tabs"][s["active"]]["url"] == "ichor:settings")
        b.until("only what can be cleared", lambda s: s["searched"] == "clear")
        said = b.words()
        assert "Cached files" in said and "Cookies and site data" in said and "Page zoom" not in said, said
        seat.press("esc")
        # The two buttons at the thumb go back and forward, over a page that uses every key and over one that doesn't.
        for path, title in (("/app", "app"), ("/", "plain")):
            visit("/write", "write")
            b.eval(f"location.href = '{path}'")
            b.until(title, lambda s: s["tabs"][s["active"]]["title"] == title)
            for button, there in ((0x113, "write"), (0x114, title), (0x116, "write"), (0x115, title)):
                seat.click(900, 500, button)
                b.until(f"{there} after button {button:x}", lambda s: s["tabs"][s["active"]]["title"] == there)
                b.loaded()
        # Escape ends a load that takes too long.
        b.ask(f"open {url}/slow")
        b.until("it loads", lambda s: s["tabs"][s["active"]]["loading"])
        time.sleep(.2)
        seat.click(900, 500)
        seat.press("esc")
        b.until("it stopped", lambda s: not s["tabs"][s["active"]]["loading"], 2)
        for path, title in (("/", "plain"), ("/write", "write")):
            visit(path, title)
            seat.click(900 if path == "/" else 500, 500 if path == "/" else 300)
            seat.press("f2")
            time.sleep(.3)
            seat.type("mine")
            seat.press("enter")
            b.until("a name for the tab", lambda s: s["tabs"][s["active"]]["name"] == "mine", 3)
        # A page with no use for them hears them too, and Ichor acts, once.
        visit("/", "plain")
        seat.click(900, 500)
        seat.press("ctrl+f")
        b.until("the find bar", lambda s: s["find"]["open"])
        seat.press("esc")
        b.until("no find bar", lambda s: not s["find"]["open"])
        seat.click(900, 500)
        assert b.eval("got.join()") == "KeyF", b.eval("got.join()")
        visits = len(log)
        seat.press("f5")
        b.until("one more visit", lambda s: len(log) > visits)
        b.loaded()
        time.sleep(.3)
        assert len([x for x in log[visits:] if x[0] == "/" or x == "/"]) <= 1, log[visits:]
        # Bold where something is being written.
        visit("/edit", "edit")
        b.eval("(e.focus(), getSelection().selectAllChildren(e), 1)")
        seat.click(900, 500)
        b.eval("(e.focus(), getSelection().selectAllChildren(e), 1)")
        seat.press("ctrl+b")
        time.sleep(.2)
        assert "<b>words</b>" in b.eval("e.innerHTML"), b.eval("e.innerHTML")
        # A page that hangs can't keep the person from leaving it.
        visit("/hang", "hang")
        seat.click(900, 500)
        b.ask('eval setTimeout("for(;;);", 50), 1')
        time.sleep(.2)
        # WebKit notices it 3 seconds after the first key with no answer. From then on Ichor takes the keys itself.
        seat.press("ctrl+f")
        time.sleep(3.6)
        assert not b.state["find"]["open"]
        seat.press("ctrl+f")
        b.until("the find bar over a page that hangs", lambda s: s["find"]["open"], 2)
        open_tabs = len(b.state["tabs"])
        seat.press("esc")
        seat.press("ctrl+w")
        b.until("the page that hangs is gone", lambda s: len(s["tabs"]) == open_tabs - 1)
    print("Pages hear the keys web apps need first, Ichor keeps the ones for tabs")
