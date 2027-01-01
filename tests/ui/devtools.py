"""The developer tools: F12, Ctrl+Shift+I and the menu of a page open them, the keys close them, and a tab can go with them open."""
import time

from fixture import site
from ichor import RIGHT, Ichor, Seat

if __name__ == "__main__":
    seat = Seat()
    with site({"/": "<title>page</title><h1>hello</h1>", "/two": "<title>two</title>two"}) as (url, _), Ichor(url, url + "/two") as b:
        b.until("both", lambda s: len(s["tabs"]) == 2)
        b.ask("show 0")
        b.loaded()
        high = b.eval("innerHeight")
        shorter = lambda _: b.eval("innerHeight") < high - 100
        whole = lambda _: b.eval("innerHeight") == high
        # Before anybody wanted them, the menu of a page already has them.
        seat.click(700, 400, RIGHT)
        time.sleep(.5)
        seat.press("up")
        seat.press("enter")
        b.until("the tools from the menu", shorter)
        seat.press("f12")
        b.until("no tools", whole)
        for chord in ("f12", "ctrl+shift+i"):
            seat.click(700, 400)
            seat.press(chord)
            b.until(f"the tools with {chord}", shorter)
            # Keys for tabs work from inside the tools, and another tab has none.
            seat.click(700, 760)
            seat.press("ctrl+2")
            b.until("two", lambda s: s["tabs"][s["active"]]["title"] == "two")
            b.until("no tools in the other tab", whole)
            seat.press("ctrl+1")
            b.until("page", lambda s: s["tabs"][s["active"]]["title"] == "page")
            b.until("still there", shorter)
            seat.press(chord)
            b.until("closed again", whole)
        # Settings have none, and nothing else opens there, such as the debugger of the toolkit.
        seat.press("ctrl+,")
        b.until("settings", lambda s: s["tabs"][s["active"]]["url"] == "ichor:settings")
        seat.press("f12")
        seat.press("ctrl+shift+i")
        seat.press("ctrl+w")
        b.until("settings gone", lambda s: len(s["tabs"]) == 2)
        # A tab that closes takes its tools along.
        b.ask("show 0")
        seat.click(700, 400)
        seat.press("f12")
        b.until("the tools", shorter)
        seat.press("ctrl+w")
        b.until("the tab is gone", lambda s: [t["title"] for t in s["tabs"]] == ["two"])
        assert b.eval("document.title") == "two"
    print("F12, Ctrl+Shift+I and the menu open the developer tools, and they close and leave with their tab")
