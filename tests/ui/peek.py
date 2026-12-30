"""A look at a link: Alt and a click show the page in a card over the one it is on. It closes with Escape, a click beside it or
its button, stays as a tab or beside the page without loading again, and is gone with its tab. It is never saved."""
import time

from asking import picture, quiet
from fixture import site
from ichor import RIGHT, Ichor, Seat

LINK = "<a href=%s style='position:absolute;left:0;top:%dpx;width:300px;height:40px;background:%s'>%s</a>"
page = lambda title, color, more="": f"<!doctype html><title>{title}</title><body style='margin:0;height:3000px;background:{color};font:18px sans-serif'>" \
    f"{LINK % ('/two', 0, '#0002', 'two')}{LINK % ('/three', 50, '#0002', 'three')}{LINK % ('/file', 150, '#0002', 'file')}{more}<h1 style='padding:200px 40px 0'>{title}</h1>"
FULL = "<button style='position:absolute;left:0;top:100px;width:300px;height:40px' onclick='document.documentElement.requestFullscreen()'>whole screen</button>"
PAGES = {"/": page("one", "#fdf3e4"), "/two": page("two", "#e4f0fd", FULL), "/three": page("three", "#e6fae8"),
         "/file": lambda request: (200, {"Content-Type": "application/octet-stream", "Content-Disposition": "attachment; filename=notes.bin"}, "0123456789")}
VIEW = lambda tab: tab["key"] * 16
ALT = 0xFFE9

if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (url, log):
        with Ichor(url + "/") as b:
            b.loaded()
            time.sleep(.4)
            kinds = lambda s: [(t["title"], t["kind"]) for t in s["tabs"]]
            front = lambda s: s["tabs"][s["active"]] if s["active"] < len(s["tabs"]) else {"title": "", "loading": False, "kind": 0}
            whole = b.bounds(VIEW(b.state["tabs"][0]))

            def alt_click(x, y):
                seat.key(ALT, True)
                seat.click(x, y)
                seat.key(ALT, False)

            def look(y=20, title="two"):
                alt_click(whole[0] + 100, whole[1] + y)
                s = b.until("a preview", lambda s: front(s)["title"] == title and front(s)["kind"] == 3 and not front(s)["loading"])
                time.sleep(.25)
                return front(s)

            started = time.monotonic()
            two = look()
            took = time.monotonic() - started - .25
            card = b.bounds(VIEW(two))
            assert whole[0] < card[0] and whole[1] < card[1] and card[2] < whole[2] and card[3] < whole[3], (whole, card)
            assert b.bounds(VIEW(b.state["tabs"][0])) == whole and b.state["strip"] == [0], "the page behind stays as it is, and there is no new row"
            picture(b, "peek")
            # Escape closes it, and nothing was loaded again.
            seat.press("esc")
            b.until("closed", lambda s: kinds(s) == [("one", 0)] and s["active"] == 0)
            assert log.count("/") == 1 and log.count("/two") == 1
            # So do a click beside it, its own button and Ctrl+W.
            for close in (lambda: seat.click(whole[0] + 30, whole[1] + 400), lambda: seat.click(*b.where("peek_shut")), lambda: seat.press("ctrl+w")):
                look()
                close()
                b.until("closed", lambda s: kinds(s) == [("one", 0)])
            # A closed one can be brought back, as a tab.
            seat.press("ctrl+shift+t")
            b.until("back", lambda s: kinds(s) == [("one", 0), ("two", 0)] and front(s)["title"] == "two")
            seat.press("ctrl+w")
            b.until("one again", lambda s: kinds(s) == [("one", 0)])

            # It stays as a tab right below, with everything that is in it.
            look()
            b.eval("window.kept = 42, scrollTo(0, 300), 1")
            n = log.count("/two")
            seat.press("ctrl+o")
            s = b.until("kept", lambda s: kinds(s) == [("one", 0), ("two", 0)] and front(s)["title"] == "two" and s["strip"] == [0, 1])
            time.sleep(.3)
            assert b.bounds(VIEW(front(s))) == whole and b.eval("[kept, scrollY].join()") == "42,300" and log.count("/two") == n
            # From a tab to the one before and back: the preview is still there, and goes with its tab.
            seat.press("ctrl+1")
            b.until("one", lambda s: front(s)["title"] == "one")
            time.sleep(.2)
            look(70, "three")
            seat.press("ctrl+2")
            b.until("two", lambda s: front(s)["title"] == "two")
            seat.click(*b.where(b.state["tabs"][0], "row"))
            b.until("three over one", lambda s: front(s)["title"] == "three" and front(s)["kind"] == 3)
            seat.press("ctrl+tab")
            b.until("the tab after one", lambda s: front(s)["title"] == "two")
            seat.press("ctrl+1")
            b.until("three over one", lambda s: front(s)["kind"] == 3)
            seat.click(*b.where(b.state["tabs"][0], "row"), 0x112)
            b.until("both gone", lambda s: kinds(s) == [("two", 0)] and s["active"] == 0)

            # Beside the page, and a link in a card leads on in the same card.
            b.eval("scrollTo(0, 0), 1")
            time.sleep(.2)
            look(70, "three")
            alt_click(card[0] + 100, card[1] + 20)
            b.until("two in the same card", lambda s: kinds(s) == [("two", 0), ("two", 3)] and not front(s)["loading"])
            seat.press("alt+left")
            b.until("back in the card", lambda s: kinds(s) == [("two", 0), ("three", 3)] and not front(s)["loading"])
            seat.click(*b.where("peek_side"))
            s = b.until("side by side", lambda s: kinds(s) == [("two", 0), ("three", 0)] and s["aside"] == s["tabs"][0]["key"])
            time.sleep(.3)
            left, right = (b.bounds(VIEW(t)) for t in s["tabs"])
            assert left[0] + left[2] + 8 == right[0], (left, right)
            seat.press("ctrl+w")
            b.until("two alone", lambda s: kinds(s) == [("two", 0)])
            time.sleep(.2)

            # A video, or a page, that fills the screen: Escape gives it back its card.
            look()
            seat.click(card[0] + 100, card[1] + 120)
            b.until("the whole window", lambda s: b.bounds(VIEW(front(s)))[2] == 1280)
            seat.press("esc")
            b.until("its card", lambda s: front(s)["kind"] == 3 and b.bounds(VIEW(front(s))) == card)
            seat.press("esc")
            b.until("closed", lambda s: kinds(s) == [("two", 0)])

            # From the menu of a page. A link to a file leaves no card behind.
            seat.click(whole[0] + 100, whole[1] + 70, RIGHT)
            time.sleep(.4)
            picture(b, "peek-menu")
            seat.press("down")
            seat.press("enter")
            b.until("from the menu", lambda s: front(s)["title"] == "three" and front(s)["kind"] == 3)
            seat.press("esc")
            b.until("closed", lambda s: kinds(s) == [("two", 0)])
            time.sleep(.2)
            alt_click(whole[0] + 100, whole[1] + 170)
            b.until("a file", lambda s: len(s["files"]) == 1 and kinds(s) == [("two", 0)])
            time.sleep(.2)
            look(70, "three")
            time.sleep(.6)
            quiet(b)
        with Ichor() as b:
            b.until("only the tab", lambda s: [t["kind"] for t in s["tabs"]] == [0] and s["active"] == 0)
    print(f"a preview {took * 1000:.0f} ms after the click; closed four ways, kept, put beside, whole screen, menu, file and restart passed")
