"""Where the person has been: written down, offered while typing, switched off and forgotten."""
import os
import time
from pathlib import Path

from fixture import site
from ichor import Ichor, Seat

if __name__ == "__main__":
    seat = Seat()
    pages = {"/" + x: f"<title>{t}</title><h1>{t}</h1>" for x, t in {
        "bread": "How to bake bread", "news": "Morning news", "secret": "Nobody saw this", "": "The front page", "old": "x"}.items()}
    pages["/app"] = "<title>App</title><script>setTimeout(() => { history.pushState(0, '', '/app/inbox'); document.title = 'Inbox' }, 300)</script>"
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/history.tsv"
    with site(pages) as (url, log):
        host = url.removeprefix("http://")
        with Ichor() as b:
            b.until("ready", lambda s: s["field_open"])
            time.sleep(.3)
            seen = lambda s: {line.split(" ", 3)[2].removeprefix(url): line.split(" ", 3) for line in s["past"]}

            def go(words, title):
                seat.press("ctrl+t")
                time.sleep(.15)
                seat.type(words)
                seat.press("enter")
                b.until(title, lambda s: s["active"] < len(s["tabs"]) and s["tabs"][s["active"]]["title"] == title)

            # Nothing is offered for a word nobody has met.
            go(host + "/bread", "How to bake bread")
            s = b.until("bread is written down", lambda s: seen(s).get("/bread", [0] * 4)[3] == "How to bake bread")
            assert seen(s)["/bread"][:2] == ["1", "1"], s["past"]
            go(host + "/app", "Inbox")
            b.until("the app's own step", lambda s: "/app/inbox" in seen(s) and seen(s)["/app/inbox"][3] == "Inbox")
            go(host + "/news", "Morning news")

            # A word from a title. The first line is what was typed, the second the tab that has it.
            seat.press("ctrl+t")
            time.sleep(.15)
            seat.type("bread")
            s = b.until("bread offered", lambda s: len(s["hits"]) == 2)
            assert [h["note"] for h in s["hits"]] == ["Google", "Switch to tab"] and s["hit"] == 0, s["hits"]
            time.sleep(.2)
            if os.environ.get("PICTURES"):
                b.shot(os.environ["PICTURES"] + "/typed.png")
            seat.press("down")
            seat.press("enter")
            s = b.until("back at bread", lambda s: s["tabs"][s["active"]]["title"] == "How to bake bread")
            assert len(s["tabs"]) == 3 and log.count("/bread") == 1

            # Closed, it is a page seen before, and opens again.
            seat.press("ctrl+w")
            seat.press("ctrl+t")
            time.sleep(.15)
            seat.type("bake br")
            s = b.until("bread from memory", lambda s: len(s["hits"]) == 2 and s["hits"][1]["note"] == "")
            seat.press("down")
            seat.press("enter")
            b.until("bread again", lambda s: seen(s)["/bread"][0] == "2")

            # The first letters of a site that was asked for by name are enough.
            seat.press("ctrl+t")
            time.sleep(.15)
            seat.type("127.0")
            s = b.until("the site first", lambda s: s["hits"] and s["hits"][0]["title"] == host)
            seat.press("enter")
            b.until("front page", lambda s: s["tabs"][s["active"]]["title"] == "The front page")

            # A page that isn't there is no place somebody was.
            seat.press("ctrl+t")
            time.sleep(.15)
            seat.type("http://127.0.0.1:9/nothing")
            seat.press("enter")
            b.until("sorry", lambda s: s["tabs"][s["active"]]["title"] == "127.0.0.1 didn’t open")
            time.sleep(.3)
            if os.environ.get("PICTURES"):
                b.shot(os.environ["PICTURES"] + "/trouble.png")
            assert not any(":9/" in line for line in b.state["past"]), b.state["past"]

            # A private tab leaves nothing, and neither does anything once this is off.
            seat.press("ctrl+shift+n")
            time.sleep(.2)
            seat.type(host + "/secret")
            seat.press("enter")
            b.until("secret", lambda s: s["tabs"][s["active"]]["title"] == "Nobody saw this")
            time.sleep(.3)
            assert "/secret" not in seen(b.state)
        with Ichor() as b:
            b.until("ready again", lambda s: len(s["tabs"]) == 5)
            seat.press("ctrl+t")
            time.sleep(.3)
            seat.type("news")
            s = b.until("news after a restart", lambda s: any(h["title"] == "Morning news" for h in s["hits"]))
            assert not any("secret" in line for line in s["past"]) and seen(s)["/bread"][0] == "2"
            assert path.stat().st_mode & 0o77 == 0
            seat.press("esc")
            # Switched off, nothing new comes. Forgotten, nothing old is left either.
            seat.press("ctrl+,")
            time.sleep(.3)
            seat.click(*b.section("Privacy"))
            time.sleep(.2)
            seat.click(*b.option("History"))
            b.until("off", lambda s: not s["prefs"]["history"])
            seat.press("ctrl+t")
            time.sleep(.15)
            seat.type(host + "/old")
            seat.press("enter")
            b.until("old", lambda s: s["tabs"][s["active"]]["title"] == "x")
            time.sleep(.3)
            assert "/old" not in seen(b.state)
            seat.press("ctrl+,")
            time.sleep(.2)
            seat.click(*b.option("Forget"))
            time.sleep(.5)
            seat.press("tab")
            seat.press("enter")
            b.until("forgotten", lambda s: s["past"] == [])
            assert path.read_text().strip() == ""
        print("Written down, offered, switched to, opened, first letters, a sorry, private tab, restart, switched off and forgotten passed")
