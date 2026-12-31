"""An order goes out once. Loading its answer again asks first: with the keyboard, on the way back, and from a closed tab."""
import time

from fixture import site
from ichor import Ichor, Seat

SHOP = "<!doctype html><title>Shop</title><form method=post action=/order><input name=a value=1><button id=go style='width:300px;height:60px'>Buy</button></form>"


if __name__ == "__main__":
    seat, sent = Seat(), []

    def order(request):
        sent.append(request.command)
        return f"<!doctype html><title>Ordered {len(sent)}</title>Thanks"

    at = lambda title: lambda s: s["tabs"][s["active"]]["title"] == title and not s["tabs"][s["active"]]["loading"]
    with site({"/": SHOP, "/order": order, "/plain": "<title>Plain</title>"}) as (url, log):
        with Ichor(url) as b:
            b.loaded()
            b.eval("go.click(); 0")
            b.until("ordered", at("Ordered 1"))
            seat.press("ctrl+r")
            time.sleep(.8)
            assert sent == ["POST"], sent
            # Enter takes what is safe.
            seat.press("enter")
            time.sleep(.6)
            assert sent == ["POST"] and at("Ordered 1")(b.state), (sent, b.tab)
            assert b.eval("document.body.innerText") == "Thanks", "the page is still there"
            # Asking twice opens one question. The other answer is there too.
            seat.press("ctrl+r")
            time.sleep(.6)
            seat.press("tab")
            seat.press("enter")
            b.until("sent again on purpose", at("Ordered 2"))
            assert sent == ["POST", "POST"], sent
            # So does the way back, and saying no leaves everything as it was.
            b.eval(f"location.href = '{url}/plain'; 0")
            b.until("plain", at("Plain"))
            seat.press("alt+left")
            time.sleep(.6)
            seat.press("enter")
            time.sleep(.5)
            assert at("Plain")(b.state) and sent == ["POST", "POST"], (b.tab, sent)
            seat.press("alt+left")
            time.sleep(.6)
            seat.press("tab")
            seat.press("enter")
            b.until("back", lambda s: s["tabs"][s["active"]]["title"].startswith("Ordered"))
            del sent[:]
            # A closed tab comes back without ordering.
            seat.press("ctrl+w")
            b.until("closed", lambda s: s["closed"])
            seat.press("ctrl+shift+t")
            b.until("back", lambda s: s["tabs"] and s["tabs"][s["active"]]["live"])
            b.until("by its address", lambda s: sent)
            time.sleep(.5)
            assert sent == ["GET"], sent
            assert b.tab["title"].startswith("Ordered") and not b.tab["loading"], b.tab
            # An ordinary page never asks.
            b.ask(f"open {url}/plain")
            b.until("plain", at("Plain"))
            before = log.count("/plain")
            seat.press("ctrl+r")
            b.until("loaded again", lambda s: log.count("/plain") == before + 1)
    print("One order each: reload and the way back ask first, Enter means no, and a reopened tab never orders")
