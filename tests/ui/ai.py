"""The AI's whole loop with a model played by this test: ask, look, act, stop, follow a link, need a yes, work in two tabs, send helpers."""
import os
import time

from fixture import site
from hands import at
from ichor import Ichor, Seat

SHOP = """<title>Shop</title><h1>Bread</h1><button onclick="out.textContent='one like'">Like</button><button onclick="out.textContent='sold'">Buy now</button>
<a href=/more>More bread</a> <a href=/window target=_blank>A window</a><input aria-label=Name><p id=out>quiet</p>"""
AI = 0x60000000


def look(question):
    """What the model gets to see."""
    return question["messages"][1]["content"]


def titles(s):
    return sorted(t["title"] for t in s["tabs"])


def front(s):
    return s["tabs"][s["active"]]


def mine(s):
    """The AI of the tab in front."""
    return next((a for a in s["ai"] if a["tab"] == front(s)["key"]), {"mood": "", "said": "", "doing": ""})


def tell(b, seat, words):
    """Says something to the AI and gives back the first question for the model."""
    seat.click(*b.where(AI + 1))
    seat.type(words)
    seat.press("enter")
    ticket, q = b.asked()
    return ticket, look(q)


def begin(seat, b, url, log, pictures):
    """The first task ever: nothing goes out before Enter and before the person's yes."""
    seat.press("ctrl+space")
    b.until("its line", lambda s: s["ai_open"])
    b.where(AI + 1)
    seat.type("like it, then tell me what they bake")
    time.sleep(.3)
    assert b.ask("asked") == [] and b.state["ai"] == []
    seat.press("enter")
    time.sleep(.3)
    assert b.ask("asked") == [] and not b.state["prefs"]["ai_consent"]
    seat.press("enter")
    ticket, q = b.asked()
    text = look(q)
    assert q["reasoning"] == {"enabled": False} and q["provider"]["zdr"] and q["stream"], q
    assert "# Bread" in text and "1 Shop" in text and "(you are here)" in text and text.endswith("TASK like it, then tell me what they bake"), text
    assert b.state["prefs"]["ai_consent"]
    # Two moves in one answer, that comes in pieces. The second one leads to another page, so "done" is too early.
    b.answer(ticket, f"click {at(text, 'Like')}|\nclick {at(text, 'More bread')}\ndone")
    ticket, q = b.asked()
    text = look(q)
    assert "PAGE More" in text and "Rye and oat" in text and "YOU DID\nclick " in text and log.count("/more") == 1, text
    b.answer(ticket, "say Rye |and oat.|\ndone")
    s = b.until("the answer", lambda s: mine(s)["mood"] == "Over")
    assert mine(s)["said"] == "Rye and oat." and mine(s)["steps"] == 2 and abs(mine(s)["cost"] - .00004) < 1e-9, s["ai"]
    if pictures:
        b.shot(pictures + "/ai-answer.png")
    # It makes up a price: nobody asks another model, the figure is just on none of the pages.
    ticket, _ = tell(b, seat, "like it again, what is rye?")
    b.answer(ticket, "say Rye costs 4.80 here.\ndone")
    s = b.until("its doubt", lambda s: "4.80" in mine(s)["said"] and mine(s)["mood"] == "Over")
    assert mine(s)["doing"] == "Not on any page it read: 4.80", mine(s)
    if pictures:
        b.shot(pictures + "/ai-proof.png")
    # Idle means idle.
    time.sleep(1)
    assert b.ask("asked") == []


def doubt(seat, b, pictures):
    """What costs money needs a yes."""
    seat.press("alt+left")
    b.until("back", lambda s: front(s)["title"] == "Shop" and not front(s)["loading"])
    ticket, text = tell(b, seat, "what does it cost?")
    assert "BEFORE\nthe person: like it" in text
    b.answer(ticket, f"click {at(text, 'Buy now')}")
    b.until("its doubt", lambda s: mine(s)["mood"] == "Doubting" and mine(s)["doing"] == "Click “Buy now”?")
    assert b.eval("out.textContent") != "sold"
    if pictures:
        b.shot(pictures + "/ai-doubt.png")
    seat.click(*b.where(AI + 7))
    ticket, q = b.asked()
    assert b.eval("out.textContent") == "sold" and "sold" in look(q)
    return ticket, look(q)


def tabs(seat, b, url, ticket, text):
    """Links open behind the page, all at once. Closing its own tab doesn't stop it. A new window takes it along."""
    b.answer(ticket, f"open {at(text, 'More bread')} {at(text, 'A window')}")
    ticket, q = b.asked()
    s = b.until("two tabs behind", lambda s: titles(s) == ["More", "Shop", "Window"])
    assert front(s)["title"] == "Shop" and "PAGE Shop" in look(q)
    b.answer(ticket, "close 1")
    ticket, q = b.asked()
    s = b.state
    assert titles(s) == ["More", "Window"] and mine(s)["mood"] == "Thinking" and f"PAGE {front(s)['title']}" in look(q), look(q)
    # Escape stops it, and its question with it. Another Escape sends the line away.
    seat.press("esc")
    b.until("stopped", lambda s: mine(s)["said"] == "Stopped.")
    b.answer(ticket, "click 1")
    assert all(a["mood"] == "Over" for a in b.state["ai"])
    seat.press("esc")
    b.until("the line gone", lambda s: not s["ai_open"])

    # A command starts it too. It can ask something back.
    seat.press("ctrl+shift+t")
    b.until("the shop again", lambda s: front(s)["title"] == "Shop" and not front(s)["loading"])
    seat.press("ctrl+t")
    seat.type("/ai open the window")
    seat.press("enter")
    ticket, q = b.asked()
    b.answer(ticket, f"click {at(look(q), 'A window')}")
    ticket, q = b.asked()
    assert "PAGE Window" in look(q) and "a new tab opened" in look(q), look(q)
    b.answer(ticket, "ask Which one?")
    b.until("a question", lambda s: mine(s)["mood"] == "Asking" and mine(s)["said"] == "Which one?")
    ticket, text = tell(b, seat, "the other")
    assert "the person answered: the other" in text, text
    # The browser itself: a task written down and a new tab, in one answer.
    b.answer(ticket, f"/todo bake bread tomorrow\nopen {url}/other")
    ticket, q = b.asked()
    assert "PAGE Other" in look(q) and [t["text"] for t in b.state["tasks"]] == ["bake bread"], look(q)
    # "Done" doesn't count when a move before it failed.
    b.answer(ticket, "click 99\ndone")
    ticket, q = b.asked()
    assert "went wrong: click 99" in look(q), look(q)
    shop = next(line.split()[0] for line in look(q).split("TABS\n")[1].splitlines() if " Shop " in line)
    b.answer(ticket, f"close {shop}\ndone")
    s = b.until("done", lambda s: mine(s)["mood"] == "Over" and titles(s) == ["More", "Other", "Window", "Window"])
    assert mine(s)["said"] == "Done." and front(s)["title"] == "Other"


def together(seat, b):
    """Two at once, each in its own tab. The one behind says so when it is ready."""
    first, _ = tell(b, seat, "first")
    seat.press("ctrl+pagedown")
    b.until("another tab", lambda s: front(s)["title"] != "Other")
    second, _ = tell(b, seat, "second")
    assert len([a for a in b.state["ai"] if a["mood"] == "Thinking"]) == 2
    b.answer(first, "say One is ready.\ndone")
    b.answer(second, "say So is two.\ndone")
    s = b.until("both", lambda s: all(a["mood"] == "Over" for a in s["ai"]))
    assert {"One is ready.", "So is two."} <= {a["said"] for a in s["ai"]} and b.ask("asked") == []


def helpers(seat, b, url, pictures):
    """One sends three others out, all at once. Their tabs come and go behind the page, and it gets what they found."""
    b.ask("open " + url)
    b.until("the shop", lambda s: front(s)["title"] == "Shop" and not front(s)["loading"])
    before = titles(b.state)
    ticket, text = tell(b, seat, "what do they all say?")
    # "Done" is too early here: nobody has read anything yet.
    b.answer(ticket, f"help {at(text, 'More bread')} {at(text, 'A window')}: what is there?\nhelp {url}/other: what is there?\nsay They all agree.\ndone")
    three = b.asked_all(3)
    s = b.state
    assert front(s)["title"] == "Shop" and len(s["tabs"]) == len(before) + 3 and mine(s)["doing"] == "3 helpers are reading", s["ai"]
    if pictures:
        b.shot(pictures + "/ai-helpers.png")
    looks = {look(q).split("\n")[0]: ticket for ticket, q in three}
    assert set(looks) == {"PAGE More", "PAGE Window", "PAGE Other"} and all("TASK what is there?\nYou are a helper" in look(q) for _, q in three), looks
    # One is quick, one goes on to another page first, and one wants something that only the person may do.
    b.answer(looks["PAGE More"], "say Rye and oat.\ndone")
    b.until("two left", lambda s: mine(s)["doing"] == "2 helpers are reading" and len(s["tabs"]) == len(before) + 2)
    b.answer(looks["PAGE Window"], f"go {url}/")
    again, q = b.asked()
    b.answer(again, f"click {at(look(q), 'Buy now')}")
    b.until("one left", lambda s: mine(s)["doing"] == "One helper is reading")
    assert b.ask("asked") == []
    b.answer(looks["PAGE Other"], "Another shop.")
    ticket, q = b.asked()
    text = look(q)
    assert "helper on More (" + url + "/more): Rye and oat." in text and "This needs the person: Click “Buy now”?" in text and "Another shop." in text and "They all agree" not in text, text
    assert titles(b.state) == before
    b.answer(ticket, "say Bread, everywhere.\ndone")
    s = b.until("its answer", lambda s: mine(s)["mood"] == "Over")
    assert mine(s)["said"] == "Bread, everywhere." and abs(mine(s)["cost"] - .00012) < 1e-9, s["ai"]

    # The browser's own settings: it reads them all, changes one, and asks before it touches the person's protection.
    ticket, text = tell(b, seat, "make it dark")
    b.answer(ticket, "settings")
    ticket, q = b.asked()
    assert "  Theme: Automatic / Light / Dark / OLED black, now " in look(q), look(q)
    b.answer(ticket, "/settings Theme: Dark\n/settings Block ads and trackers: Off\ndone")
    s = b.until("a doubt", lambda s: mine(s)["mood"] == "Doubting")
    assert mine(s)["doing"] == "Change “Block ads and trackers: Off”?" and s["prefs"]["theme"] == 2 and s["prefs"]["shield"], s["prefs"]
    seat.click(*b.where(AI + 8))
    s = b.until("no", lambda s: mine(s)["mood"] == "Over")
    assert s["prefs"]["shield"]

    # Escape ends the helpers too, and takes their tabs away.
    ticket, text = tell(b, seat, "again")
    b.answer(ticket, f"help {at(text, 'More bread')} {at(text, 'A window')}: what is there?")
    b.asked_all(2)
    seat.press("esc")
    s = b.until("all gone", lambda s: titles(s) == before and mine(s)["said"] == "Stopped.")
    assert all(a["mood"] == "Over" for a in s["ai"]) and b.ask("asked") == []


if __name__ == "__main__":
    seat = Seat()
    pages = {"/": SHOP, "/more": "<title>More</title><h1>Rye and oat</h1>", "/window": "<title>Window</title>Hello", "/other": "<title>Other</title><h1>Other shop</h1>"}
    with site(pages) as (url, log), Ichor(url) as b:
        b.loaded()
        b.ask("rehearse")
        begin(seat, b, url, log, os.environ.get("PICTURES"))
        ticket, text = doubt(seat, b, os.environ.get("PICTURES"))
        tabs(seat, b, url, ticket, text)
        together(seat, b)
        helpers(seat, b, url, os.environ.get("PICTURES"))
        print("Ask, look, act, stream, stop, yes or no, new windows, links behind, two at once, three helpers, figures it made up, and silence when idle passed")
