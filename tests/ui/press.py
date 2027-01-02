"""A mouse press selects a ready tab before release, without activating it twice."""
import time

from fixture import site
from ichor import Ichor, LEFT, MIDDLE, Seat


if __name__ == "__main__":
    seat = Seat()
    pages = {"/" + n: f"<title>{n}</title>" for n in ("one", "two", "cold")}
    with site(pages) as (url, requests), Ichor(*(url + path for path in pages)) as b:
        b.loaded()
        rows = [b.where(t, "row") for t in b.state["tabs"]]

        def button(down):
            seat._session("NotifyPointerButton", "(ib)", LEFT, down)

        seat.click(*rows[1])
        b.until("second tab loaded", lambda s: s["tabs"][1]["title"] == "two")
        seat.move(*rows[0])
        button(True)
        try:
            b.until("first tab selected before release", lambda s: s["active"] == 0, 2)
        finally:
            button(False)
        time.sleep(.12)
        assert b.state["active"] == 0 and not b.state["field_open"]

        # A second click on the current tab still edits its address, but not on press.
        button(True)
        time.sleep(.1)
        assert not b.state["field_open"]
        button(False)
        b.until("address", lambda s: s["field_open"])
        seat.press("esc")
        b.until("dismissed", lambda s: not s["field_open"])

        # Picking up an unopened tab must not start any network requests.
        seat.move(*rows[2])
        button(True)
        time.sleep(.12)
        assert b.state["active"] == 0 and "/cold" not in requests
        button(False)
        b.until("load on click", lambda s: s["tabs"][2]["title"] == "cold")
        seat.click(*rows[1], MIDDLE)
        b.until("closed in background", lambda s: len(s["tabs"]) == 2)
        assert b.tab["title"] == "cold"
        assert [requests.count(path) for path in pages] == [1, 1, 1], requests
        print("Ready tab selected on press, single action on release, address, unopened tabs and middle button intact")
