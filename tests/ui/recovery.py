"""End just one of the hidden browser's renderers and reload its tabs."""
import json
import os
from pathlib import Path

import psutil

from fixture import site
from ichor import Ichor, Seat


def children(b):
    return {p.pid: p for p in psutil.Process(b.process.pid).children(recursive=True)
            if p.name() == "WebKitWebProcess"}


if __name__ == "__main__":
    seat = Seat()
    root = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    page = "<title>Working</title><input id=pad><p>Page</p>"
    with site({"/": page}) as (url, _), site({"/": page}, host="127.0.0.2") as (elsewhere, _):
        with Ichor(url) as b:
            b.loaded()
            renderers = children(b)
            assert len(renderers) == 1, renderers
            victim = next(iter(renderers.values()))
            b.ask("open " + url + "/?second")
            b.loaded()
            assert len(children(b)) == 1
            b.ask("open " + elsewhere)
            b.loaded()
            b.eval("pad.value = 'draft'")
            b.until("the session written", lambda s: (root / "session.json").exists() and
                    len(json.loads((root / "session.json").read_text())["tabs"]) == 3)
            # The test process is launched on our isolated compositor. Check ancestry
            # and creation time again so the signal cannot reach another browser.
            assert children(b).get(victim.pid) == victim
            victim.kill()
            b.until("both pages report the crash", lambda s: all("crashed" in t["title"] for t in s["tabs"][:2]))
            assert b.eval("pad.value") == "draft"
            assert [t["url"] for t in b.state["tabs"][:2]] == [url + "/", url + "/?second"], b.state["tabs"]
            for i in [0, 1]:
                b.ask("show " + str(i))
                if i == 0:
                    seat.press("ctrl+r")
                else:
                    b.eval("document.querySelector('a').click()")
                b.until("recovered", lambda s: s["tabs"][i]["title"] == "Working" and not s["tabs"][i]["loading"])
            assert all(t["live"] and not t["crashed"] for t in b.state["tabs"])
            b.ask("show 2")
            assert b.eval("pad.value") == "draft"
        # Simulate an unexpected exit of the browser itself, only after an atomic save.
        with Ichor() as b:
            b.loaded()
            b.ask("open " + url + "/?fourth")
            b.loaded()
            b.until("session saved again", lambda s: len(json.loads((root / "session.json").read_text())["tabs"]) == 4)
            b.process.kill()
            b.process.wait(5)
        with Ichor() as b:
            b.loaded()
            assert len(b.state["tabs"]) == 4 and b.tab["url"].endswith("?fourth")
            assert sum(t["live"] for t in b.state["tabs"]) == 1
    print("Shared renderer recovered, unrelated form survived, all tabs restored after an abrupt shutdown")
