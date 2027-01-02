"""A page that stays empty after something on it was blocked: Ichor says so, once, and opens the site without protection."""
import time

from fixture import site
from ichor import Ichor, Seat

js = lambda text: (200, {"Content-Type": "application/javascript"}, text)
AD = "<script src=/ads.bundle.js></script>"
PAGES = {"/": "<title>Needs it</title>" + AD, "/ads.bundle.js": js("addEventListener('load', () => document.body.append('The page after all'))"), "/full": "<title>Full</title><p>Words</p>" + AD,
         "/late": "<title>Late</title>" + AD + "<script>setTimeout(() => document.body.append('slow words'), 1800)</script>",
         "/shape": "<title>Shape</title>" + AD + "<canvas width=300 height=200></canvas>", "/part": "<title>Part</title>" + AD + "<x-page></x-page>",
         "/plain": "<title>Nothing</title>"}
OPEN = 198

if __name__ == "__main__":
    seat = Seat()
    with site(PAGES, "127.0.0.2") as (url, log), Ichor(url + "/full") as b:
        front = lambda s: s["tabs"][s["active"]]
        said = lambda: "Nothing here" in b.words()

        def go(path):
            b.ask("open " + url + path)
            b.until(path, lambda s: front(s)["url"] == url + path and not front(s)["loading"])

        b.loaded()
        for path in ("/full", "/late", "/shape", "/part", "/plain"):
            go(path)
            time.sleep(3.7)
            assert not said(), path
        go("/")
        b.until("says so", lambda s: said(), 5)
        b.ask(f"click {OPEN}")
        b.until("the page", lambda s: s["prefs"]["open"] == ["127.0.0.2"] and "after all" in b.eval("document.body.innerText"))
        seat.press("ctrl+shift+e")
        b.until("protected again", lambda s: s["prefs"]["open"] == [] and not front(s)["loading"] and b.eval("document.body.innerText") == "")
        time.sleep(4)
        assert not said(), "once is enough"
    print("An empty page says what may be missing, others don't, and one click opens it")
