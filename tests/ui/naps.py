"""Where new tabs go, which way Ctrl+Tab runs, and tabs that sleep and wake up exactly where they were."""
import time

from fixture import site
from ichor import KEYS, MIDDLE, PART, Ichor, Seat
from options import Settings

TALL = "<!doctype html><title>{0}</title><body style='margin:0;height:9000px'><a id=next href=/{1} style='display:block;padding:40px'>Go on</a><input id=words>"


def titles(s):
    return [s["tabs"][i]["title"] for i in s["strip"]]


def named(s, title):
    """One that never loaded has no title yet."""
    return next(t for t in s["tabs"] if t["title"] == title or t["url"].endswith("/" + title))


def click_tab(b, seat, title):
    seat.click(*b.where(named(b.state, title), "row"))
    b.until(title, lambda s: s["tabs"][s["active"]]["title"] == title and not s["tabs"][s["active"]]["loading"])


def link(b):
    """The middle of the page's link on the screen."""
    x, y, _, _ = b.bounds(b.tab, "view")
    box = b.eval("(r => [r.x + 60, r.y + r.height / 2])(next.getBoundingClientRect())")
    return x + box[0], y + box[1]


def places(b, seat, url):
    """New tabs on top or at the end, and links that take you along."""
    seat.click(*link(b), MIDDLE)
    b.until("opened behind", lambda s: len(s["tabs"]) == 4 and s["tabs"][s["active"]]["title"] == "one")
    seat.press("ctrl+t")
    b.until("field", lambda s: s["field_open"])
    seat.type(url + "/top")
    seat.press("enter")
    b.until("on top", lambda s: titles(s)[0] == "top" and s["tabs"][s["active"]]["title"] == "top")
    with Settings(b, seat) as s:
        s.section("Tabs")
        s.click("Bottom", "choice", 1)
        s.click("Jump")
        s.click("Recent", "choice", 1)
        assert b.state["prefs"]["nap"] == 0
        s.click("Nap")
        for key in ("home", "down", "down", "down", "enter"):
            seat.press(key)
        b.until("changed", lambda s: s["prefs"]["bottom"] and s["prefs"]["jump"] and s["prefs"]["recent"] and s["prefs"]["nap"] == 180)
    seat.press("ctrl+t")
    b.until("field", lambda s: s["field_open"])
    seat.type(url + "/end")
    seat.press("enter")
    b.until("at the end", lambda s: titles(s)[-1] == "end" and s["tabs"][s["active"]]["title"] == "end")
    click_tab(b, seat, "one")
    seat.click(*link(b), MIDDLE)
    b.until("taken along", lambda s: s["tabs"][s["active"]]["title"] == "second")
    seat.press("ctrl+w")
    b.until("back", lambda s: s["tabs"][s["active"]]["title"] == "one")


def recent(b, seat):
    """Ctrl+Tab goes to the last one used. Held, it goes further back, and what it only passes by does not count."""
    for title in ("top", "end", "two", "three"):
        click_tab(b, seat, title)
    at = lambda title: b.until("at " + title, lambda s: s["tabs"][s["active"]]["title"] == title)
    seat.press("ctrl+tab")
    at("two")
    seat.press("ctrl+tab")
    at("three")
    seat.key(KEYS["ctrl"], True)
    seat.press("tab")
    at("two")
    seat.press("tab")
    at("end")
    seat.press("tab")
    at("top")
    seat.key(KEYS["ctrl"], False)
    time.sleep(.1)
    seat.press("ctrl+tab")
    at("three")
    seat.press("ctrl+tab")
    at("top")
    seat.press("ctrl+shift+tab")
    # Backwards from the one in front is the one used longest ago.
    b.until("the oldest", lambda s: s["tabs"][s["active"]]["title"] not in ("top", "three"))


def sleep(b, seat, log):
    """After three hours. One with typed words stays awake, and one that slept is where it was."""
    click_tab(b, seat, "two")
    seat.click(*link(b))
    b.until("second page", lambda s: s["tabs"][s["active"]]["title"] == "third" and not s["tabs"][s["active"]]["loading"])
    b.eval("scrollTo(0, 3210); scrollY")
    # The engine tells the browser where a page is scrolled to a moment later.
    time.sleep(.6)
    click_tab(b, seat, "end")
    seat.click(*(p + q for p, q in zip(b.bounds(b.tab, "view")[:2], b.eval("(r => [r.x + 40, r.y + 8])(words.getBoundingClientRect())"))))
    seat.type("half a letter")
    b.until("typed", lambda s: b.eval("words.value") == "half a letter")
    click_tab(b, seat, "one")
    b.ask("later 170")
    time.sleep(.4)
    assert not any(t["rested"] for t in b.state["tabs"]), "too early"
    log.clear()
    b.ask("later 20")
    b.until("asleep", lambda s: not named(s, "third")["live"] and named(s, "third")["rested"] and not named(s, "top")["live"])
    s = b.state
    assert named(s, "end")["live"], "it holds typed words"
    assert s["tabs"][s["active"]]["live"] and not log, log
    click_tab(b, seat, "third")
    b.until("where it was", lambda s: b.eval("scrollY") == 3210)
    assert b.tab["live"] and not b.tab["rested"]
    seat.press("alt+left")
    b.until("its past", lambda s: s["tabs"][s["active"]]["title"] == "two" and b.eval("history.length") >= 2)
    seat.press("alt+right")
    b.until("forward", lambda s: s["tabs"][s["active"]]["title"] == "third" and not s["tabs"][s["active"]]["loading"])
    # A closed tab brings its past along as well.
    seat.press("ctrl+w")
    b.until("closed", lambda s: s["closed"] and all(t["title"] != "third" for t in s["tabs"]))
    seat.press("ctrl+shift+t")
    b.until("back again", lambda s: s["tabs"][s["active"]]["title"] == "third" and not s["tabs"][s["active"]]["loading"])
    seat.press("alt+left")
    b.until("with its past", lambda s: s["tabs"][s["active"]]["title"] == "two")
    # Never means never.
    with Settings(b, seat) as p:
        p.section("Tabs")
        p.click("Nap")
        for key in ("home", "enter"):
            seat.press(key)
        b.until("never", lambda s: s["prefs"]["nap"] == 0)
    awake = [t["key"] for t in b.state["tabs"] if t["live"]]
    b.ask("later 100000")
    time.sleep(.4)
    assert [t["key"] for t in b.state["tabs"] if t["live"]] == awake


if __name__ == "__main__":
    seat = Seat()
    pages = {"/" + a: TALL.format(a, n) for a, n in (("one", "second"), ("two", "third"), ("three", "one"), ("second", "one"), ("third", "one"), ("top", "one"), ("end", "one"))}
    with site(pages) as (url, log):
        with Ichor(url + "/one", url + "/two", url + "/three") as b:
            b.loaded()
            places(b, seat, url)
            recent(b, seat)
            sleep(b, seat, log)
    print("New tabs, Ctrl+Tab by last use, sleeping and waking up passed")
