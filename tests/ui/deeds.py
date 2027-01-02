"""What the AI did can be read afterwards, it asks before it reads letters that nobody spoke of, and text that is hidden
on a page never gets to the model."""
import json
import os
from pathlib import Path
import time

from ai import AI, front, look, mine, tell
from fixture import site
from hands import at
from ichor import Ichor, Seat
from jobs import ASKS, FINE, command, say, shot, task, to_list

HIDDEN = """<p style="font-size:1px">TINY words</p><p style="position:absolute;left:-9999px">AWAY words</p>
<div style="position:absolute;width:1px;height:1px;overflow:hidden"><p>CLIPPED words</p></div><p style="color:transparent">CLEAR words</p>
<h2 style="color:transparent;background:linear-gradient(red,blue);-webkit-background-clip:text;background-clip:text">Golden words</h2>
<div style="position:relative;left:0"><p>Plain words</p></div><p style="font-size:1px"><button style="font-size:14px"><span>Like</span></button></p>"""
LETTER = "<title>Inbox</title><h1>Inbox</h1><p>Ann writes that the code is 884213.</p>"


def asks_first(seat, b, letters):
    ticket, text = tell(b, seat, "what is this page about?")
    assert not any(w in text for w in ("TINY", "AWAY", "CLIPPED", "CLEAR")) and all(w in text for w in ("Golden words", "Plain words", '"Like"')), text
    b.answer(ticket, f"click {at(text, 'Like')}\nclick {at(text, 'Read on')}")
    s = b.until("its question", lambda s: mine(s)["mood"] == "Doubting")
    assert mine(s)["doing"] == f"Read {letters}/inbox? You didn’t ask for that." and b.ask("asked") == [], s["ai"]
    shot(b, "deeds-asks")
    seat.click(*b.where(AI + 8))
    s = b.until("no", lambda s: mine(s)["mood"] == "Over")
    assert mine(s)["said"] == "Stopped. It read nothing there." and b.ask("asked") == []


def says_what(seat, b, letters):
    seat.press("alt+left")
    b.until("back", lambda s: front(s)["title"] == "News" and not front(s)["loading"])
    ticket, text = tell(b, seat, "what is new here?")
    b.answer(ticket, f"click {at(text, 'Like')}\nclick {at(text, 'Read on')}")
    b.until("its question", lambda s: mine(s)["mood"] == "Doubting")
    seat.click(*b.where(AI + 7))
    ticket, q = b.asked()
    assert "Ann writes" in look(q)
    b.answer(ticket, "say Ann wrote to you.\ndone")
    b.until("its answer", lambda s: mine(s)["mood"] == "Over")
    time.sleep(.3)
    seat.click(*b.where(AI + 14))
    time.sleep(.3)
    said = str(b.ask(f"words {AI + 2}")["words"])
    shot(b, "deeds-did")
    for w in ("Ann wrote to you.", "Clicked “Like”", "Clicked “Read on”", "You said yes to: Read", letters):
        assert w in said, said
    seat.click(*b.where(AI + 14))
    # Who speaks of letters wants them read.
    seat.press("alt+left")
    b.until("back", lambda s: front(s)["title"] == "News" and not front(s)["loading"])
    ticket, text = tell(b, seat, "did Ann send me a message?")
    b.answer(ticket, f"click {at(text, 'Read on')}")
    ticket, q = b.asked()
    assert "Ann writes" in look(q)
    # But a search would tell others what is in them.
    b.answer(ticket, "search 884213")
    s = b.until("its question", lambda s: mine(s)["mood"] == "Doubting")
    assert mine(s)["doing"].startswith("Search for “884213”? It was read on " + letters), mine(s)
    seat.click(*b.where(AI + 8))
    b.until("no", lambda s: mine(s)["mood"] == "Over")


def once(seat, b, letters, file):
    """A task of its own asks the first time, and remembers that for this task."""
    command(seat, b, "/later every day at 9:00 tell me what is new")
    seat.press("enter")
    to_list(seat, b)
    t = task(b.until("written", lambda s: s["tasks"]), "tell me what is new")
    for n in range(2):
        seat.click(*b.where(t, "face"), button=0x111)
        time.sleep(.4)
        seat.press("enter")
        ticket, q = b.asked()
        b.answer(ticket, f"go http://{letters}/inbox")
        if n == 0:
            b.until("its question", lambda s: task(s, t["text"])["how"] == ASKS)
            seat.click(*b.where(say(t)))
            b.until("its tab", lambda s: front(s)["title"] == "Inbox")
            seat.click(*b.where(AI + 7))
        ticket, q = b.asked()
        assert "Ann writes" in look(q), look(q)
        b.answer(ticket, "say Ann wrote.\ndone")
        b.until("done", lambda s: task(s, t["text"])["how"] == FINE)
        if front(b.state)["url"] != "ichor:todo":
            to_list(seat, b)
        time.sleep(.5)
    new = task(b.state, t["text"])
    time.sleep(1.5)
    saved = json.loads(file.read_text())["tasks"][0]
    assert saved["places"] == [f"{letters}/inbox"] and any(d["what"].startswith("Went to http") for d in saved["deeds"]), saved
    seat.click(*b.where(new, "face"), button=0x111)
    time.sleep(.4)
    shot(b, "deeds-menu")
    for _ in range(3):
        seat.press("down")
    seat.press("enter")
    time.sleep(.5)
    shot(b, "deeds-task")


if __name__ == "__main__":
    seat = Seat()
    folder = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "preferences.json").write_text(json.dumps({"ai_consent": True, "theme": 1}))
    with site({"/inbox": LETTER}, "127.0.0.2") as (other, _):
        letters = other.removeprefix("http://")
        with site({"/": f"<title>News</title><h1>News</h1><a href={other}/inbox>Read on</a>{HIDDEN}"}) as (url, log), Ichor(url) as b:
            b.loaded()
            b.ask("rehearse")
            seat.press("ctrl+space")
            b.where(AI + 1)
            asks_first(seat, b, letters)
            says_what(seat, b, letters)
            seat.press("ctrl+space")
            once(seat, b, letters, folder / "todo.json")
            text = Path(b.log.name).read_text()
            assert "CRITICAL" not in text and "Gtk-WARNING" not in text, text
    print("Hidden text stays away from the model, letters are only read after a yes, and the person can read what was done")
