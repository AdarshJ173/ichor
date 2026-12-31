"""A page that takes ever more memory is stopped, and tabs make room when the computer runs short. Nothing anybody typed is lost."""
import time

from fixture import site
from ichor import Ichor, Seat

GROWS = """<!doctype html><title>Grows</title><script>
const all = []; window.go = () => setInterval(() => { const a = new Uint8Array(8 << 20); for (let i = 0; i < a.length; i += 4096) a[i] = i; all.push(a); }, 20);
</script>"""
PLAIN = "<!doctype html><title>{0}</title><style>body{{margin:0}}input,iframe{{display:block;width:300px;height:60px}}</style><input id=words><input id=q name=q><iframe id=frame src=/inside></iframe>"
FORM = "<!doctype html><title>Order</title><form method=post action={0}><button id=send style='width:300px;height:60px'>Send</button></form>"


def named(s, title):
    return next(t for t in s["tabs"] if t["title"] == title)


def front(b, title):
    b.ask(f"show {next(i for i, t in enumerate(b.state['tabs']) if t['title'] == title)}")
    b.until(title, lambda s: s["tabs"][s["active"]]["title"] == title and s["tabs"][s["active"]]["live"] and not s["tabs"][s["active"]]["loading"])


def click(b, seat, element):
    x, y, _, _ = b.bounds(b.tab, "view")
    at = b.eval(f"(r => [r.x + 40, r.y + r.height / 2])({element}.getBoundingClientRect())")
    seat.click(x + at[0], y + at[1])


def write(b, seat, element, words):
    click(b, seat, element)
    b.until("in the field", lambda s: b.eval(f"document.activeElement == {element}"))
    seat.type(words)
    b.until("typed", lambda s: b.eval(f"{element}.value") == words)


def runaway(url):
    with Ichor() as b:
        b.until("ready", lambda s: s["marks"]["frame"])
        b.ask("limit 600")
        b.ask(f"open {url.replace('127.0.0.1', 'localhost')}/calm")
        b.until("calm", lambda s: s["tabs"] and s["tabs"][s["active"]]["title"] == "calm" and not s["tabs"][s["active"]]["loading"])
        b.eval("words.value = 'typed'; 0")
        b.ask(f"open {url}/grows")
        b.until("grows", lambda s: s["tabs"][s["active"]]["title"] == "Grows" and not s["tabs"][s["active"]]["loading"])
        calm, grows = named(b.state, "calm"), b.tab
        assert calm["renderer"] != grows["renderer"], "each has a process of its own"
        time.sleep(1.2)
        assert not b.tab["crashed"], "a page that holds little may stay"
        start = time.monotonic()
        b.eval("go(); 0")
        b.until("stopped", lambda s: s["tabs"][s["active"]]["title"] == "This page used too much memory", 20)
        took = time.monotonic() - start
        page = b.eval("document.body.innerText")
        assert "Try again" in page and "Reload" in page, page
        b.eval("document.querySelector('a, button').click(); 0")
        b.until("back", lambda s: s["tabs"][s["active"]]["title"] == "Grows" and not s["tabs"][s["active"]]["loading"])
        assert b.eval("all.length") == 0
        front(b, "calm")
        assert b.eval("words.value") == "typed" and b.tab["renderer"] == calm["renderer"]
    return took


def short(b, seat, url, log):
    """Who goes to sleep, in which order, and who never does."""
    b.loaded()
    for title in ("plain", "typed", "emptied", "searched", "inside", "straight", "moved", "late"):
        if title != "plain":
            b.ask(f"open {url}/{title if title not in ('straight', 'moved') else 'order-' + title}")
            want = "Order" if title in ("straight", "moved") else title
            b.until(want, lambda s: s["tabs"][s["active"]]["title"] == want and not s["tabs"][s["active"]]["loading"])
        if title == "typed":
            write(b, seat, "words", "a letter")
        elif title == "emptied":
            # A chat: the words are sent, and the page clears the field by itself.
            write(b, seat, "words", "hello")
            b.eval("words.value = ''; 0")
        elif title == "searched":
            write(b, seat, "q", "cats")
        elif title == "inside":
            click(b, seat, "frame")
            b.until("in the frame", lambda s: b.eval("document.activeElement == frame"))
        elif title in ("straight", "moved"):
            click(b, seat, "send")
            b.until("answered", lambda s: s["tabs"][s["active"]]["title"] == title and not s["tabs"][s["active"]]["loading"])
    sent = [p for p in log if p in ("/answer", "/forward")]
    front(b, "typed")
    b.ask(f"open {url}/front")
    b.until("front", lambda s: s["tabs"][s["active"]]["title"] == "front" and not s["tabs"][s["active"]]["loading"])
    asleep = lambda s: {t["title"] for t in s["tabs"] if t["rested"]}
    # Enough is left, or nobody has been away for long: nothing happens.
    b.ask("later 60")
    b.ask("short 14")
    time.sleep(.3)
    assert not asleep(b.state), asleep(b.state)
    b.ask("later 60")
    b.ask("short 10")
    s = b.until("the first", asleep)
    assert asleep(s) == {"plain"}, "the one nobody saw for longest goes first, and only one at a time"
    b.ask("short 50")
    time.sleep(1)
    assert asleep(b.state) == {"plain"}, "enough again"
    b.ask("short 3")
    s = b.until("all that can", lambda s: len(asleep(s)) == 5, 8)
    assert asleep(s) == {"plain", "emptied", "searched", "moved", "late"}, asleep(s)
    time.sleep(1)
    s = b.state
    assert {t["title"] for t in s["tabs"] if t["live"]} == {"typed", "inside", "straight", "front"}, "words, a used frame, an answer to a form and the front stay"
    # Awake again, and no form was sent a second time.
    b.ask("short 50")
    front(b, "typed")
    assert b.eval("words.value") == "a letter"
    front(b, "moved")
    assert [p for p in log if p in ("/answer", "/forward")] == sent


if __name__ == "__main__":
    seat = Seat()
    pages = {"/" + t: PLAIN.format(t) for t in ("plain", "typed", "emptied", "searched", "inside", "late", "front", "calm")}
    pages |= {"/grows": GROWS, "/inside": PLAIN.format("inside"), "/order-straight": FORM.format("/answer"), "/order-moved": FORM.format("/forward"),
              "/answer": "<!doctype html><title>straight</title>Thanks", "/forward": lambda _: (303, {"Location": "/moved"}, ""), "/moved": "<!doctype html><title>moved</title>Thanks"}
    with site(pages) as (url, log):
        took = runaway(url)
        with Ichor(url + "/plain") as b:
            short(b, seat, url, log)
    print(f"A page that grows was stopped after {took:.1f} s; five tabs made room in order, words and forms were safe")
