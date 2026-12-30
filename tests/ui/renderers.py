"""Check WebKit's actual renderer assignments for new tabs, navigations and private sessions."""
from collections import Counter
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat


def renderer(b):
    s = b.until("renderer", lambda s: s["tabs"][s["active"]]["renderer"] and not s["tabs"][s["active"]]["loading"])
    return s["tabs"][s["active"]]["renderer"]


def go(b, address):
    b.ask("open " + address)
    b.loaded()
    return renderer(b)


if __name__ == "__main__":
    seat = Seat()
    profile = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    pages = {"/": "<title>Notes</title><textarea id=pad></textarea><script src=/ads.bundle.js></script>"}
    with site(pages, host="127.0.0.2") as (other, _), site(pages) as (port, _), site({
        **pages, "/redirect": (302, {"Location": other + "/"}, "")
    }) as (url, requests):
        with Ichor(url) as b:
            b.loaded()
            base = renderer(b)
            b.eval("sessionStorage.note = 'first'; pad.value = 'draft'; document.cookie='account=one'")
            assert go(b, port + "/") != base
            assert go(b, url + "/?doc=2") == base
            assert b.eval("[!!opener, sessionStorage.note, pad.value, document.cookie]") == [False, None, "", "account=one"]
            for i in range(12):
                go(b, url + "/?sheet=" + str(i))
                b.eval(f"pad.value = 'page {i}'")
            state = b.state
            active = [t for t in state["tabs"] if t["url"].startswith(url + "/")]
            assert len(active) == 14 and all(t["live"] and not t["crashed"] for t in active)
            counts = Counter(t["renderer"] for t in active)
            assert 1 < max(counts.values()) <= 4, counts
            for i, t in enumerate(state["tabs"]):
                if "?sheet=" in t["url"]:
                    b.ask(f"show {i}")
                    assert b.eval("pad.value") == "page " + t["url"].split("=")[-1]
            # Test grouping before navigating away. After a process swap WebKit may
            # independently choose an existing renderer from its process cache.
            b.ask("show 2")
            b.eval("location.href = " + json.dumps(other + "/"))
            b.until("cross-site process swap", lambda s: b.tab["url"] == other + "/" and b.tab["renderer"] not in counts)
            assert go(b, url + "/redirect") not in counts
            assert b.eval("location.origin") == other
            b.ask("show 0")
            assert b.eval("[sessionStorage.note, pad.value]") == ["first", "draft"]
            assert "/ads.bundle.js" not in requests
            seat.press("ctrl+shift+n")
            time.sleep(.25)
            seat.type(url + "/")
            seat.press("enter")
            b.until("private", lambda s: b.tab["ephemeral"] and not b.tab["loading"])
            assert renderer(b) not in counts and b.eval("document.cookie") == ""
        (profile / "preferences.json").write_text(json.dumps({"share_renderer": False, "restore": False}))
        with Ichor(url) as b:
            b.loaded()
            base = renderer(b)
            assert go(b, url + "/?other") != base
    print("Renderer reuse, separate session storage, drafts, process swaps, redirects, private tabs and opt-out passed")
