"""The reading view: only the article, in its own type and colors, with Ctrl+Alt+R, the button, the menu and /read; and the page
again exactly as it was. A page without an article has no button and says so."""
import time

from asking import go, picture, quiet
from fixture import site
from ichor import Ichor, Seat

TEXT = "The harbour at Lindholm froze late that year, and the boats lay in it like letters nobody had opened. People walked out to them on Sundays, slowly, with bread and a thermos, and knocked on the hulls as if somebody might answer. "
STORY = """<!doctype html><html lang=en><head><title>The frozen harbour — Example News</title><meta name=author content='Ada Berg'>
<meta property='article:published_time' content='2026-12-05T08:00:00Z'><meta property='og:site_name' content='Example News'>
<style>body{margin:0;font:13px Arial;background:#cde}nav,aside{background:#fc0;padding:20px}article{width:300px;margin:auto}p{color:#c0c}</style></head>
<body><nav><a href=/>Home</a> <a href=/sports>Sports</a> SUBSCRIBE NOW</nav><article><h1>The frozen harbour</h1><p>%s</p><p>%s <a href='/plain' onclick='window.bad=1'>A link</a></p>
<h2>What the ice kept</h2><p onmouseover='window.over=1'>%s</p><blockquote>%s</blockquote><p>%s</p><p>%s An albatross, of all things.</p></article>
<aside>More stories you will LOVE</aside><script>window.kept=42</script></body></html>""" % ((TEXT * 3,) * 6)
PAGES = {"/": STORY, "/plain": "<title>Plain</title><button>Only a button</button>"}

if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (url, log), Ichor(url + "/") as b:
        b.loaded()
        shown = "getComputedStyle(document.body).display+' '+(document.querySelector('ichor-reader')?.getBoundingClientRect().height>900)"
        b.until("the button", lambda s: s["tabs"][0]["article"] and not s["tabs"][0]["reading"])
        assert b.eval(shown) == "block false"
        b.eval("scrollTo(0,400),1")
        started = time.monotonic()
        seat.press("ctrl+alt+r")
        b.until("reading", lambda s: s["tabs"][0]["reading"])
        took = time.monotonic() - started
        assert b.eval(shown) == "none true"
        text = b.eval("document.querySelector('ichor-reader').shadowRoot.querySelector('main').innerText")
        assert text.startswith("The frozen harbour\n") and "Ada Berg" in text and "2026" in text and "What the ice kept" in text
        assert "SUBSCRIBE" not in text and "LOVE" not in text and text.count("The frozen harbour") == 1
        assert b.eval("[...document.querySelector('ichor-reader').shadowRoot.querySelectorAll('main *')].some(e=>[...e.attributes].some(a=>a.name.startsWith('on')))") is False
        picture(b, "reader-day")
        # The words in it can be found, and it scrolls like any page.
        seat.press("ctrl+f")
        time.sleep(.3)
        seat.type("albatross")
        b.until("found", lambda s: s["find"]["count"] == 1)
        seat.press("esc")
        seat.press("end")
        time.sleep(.4)
        assert b.eval("scrollY") > 300
        seat.press("ctrl+shift+l")
        time.sleep(.5)
        seat.press("home")
        time.sleep(.4)
        picture(b, "reader-night")
        # The button brings the page back, where it was and with all it had.
        seat.click(*b.where("reader"))
        b.until("the page", lambda s: not s["tabs"][0]["reading"])
        now = b.eval(shown), b.eval("[kept,scrollY,window.bad].join()")
        assert now == ("block false", "42,400,"), now
        # A link in it leads on, and the next page is a page again.
        seat.press("ctrl+l")
        b.until("field", lambda s: s["field_open"])
        seat.type("/read")
        seat.press("enter")
        b.until("reading", lambda s: s["tabs"][0]["reading"] and not s["field_open"])
        b.eval("document.querySelector('ichor-reader').shadowRoot.querySelector('a').click(),1")
        b.until("led on", lambda s: s["tabs"][0]["title"] == "Plain" and not s["tabs"][0]["loading"])
        time.sleep(.3)
        assert not b.state["tabs"][0]["article"] and not b.state["tabs"][0]["reading"]
        seat.press("ctrl+alt+r")
        time.sleep(.4)
        assert not b.state["tabs"][0]["reading"] and b.eval(shown) == "block false"
        picture(b, "reader-none")
        quiet(b)
    print(f"reading view in {took * 1000:.0f} ms with key, button and command; found words, night, links and the page again passed")
