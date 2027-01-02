"""A tab that goes to sleep gives its memory back at once, but never ends a page that lives in the same process. With our own
engine a closed tab does the same after ten seconds, and it still hears that it goes."""
import json
import os
from pathlib import Path
import time

import psutil

from fixture import site
from ichor import Ichor, Seat

HEAVY = """<!doctype html><title>{0}</title><script>
const much = []; for (let i = 0; i < 150; i++) much.push(new Uint8Array(1 << 20).fill(i + 1));
addEventListener('pagehide', () => navigator.sendBeacon('/bye'));
</script>"""
OURS = bool(os.environ.get("ICHOR_EXPECT_ENGINE"))


def pages(b):
    """The megabytes of each page process that is really there."""
    sizes = []
    for p in psutil.Process(b.process.pid).children(recursive=True):
        try:
            if p.name().startswith("WebKitWeb"):
                sizes.append(p.memory_full_info().pss >> 20)
        except psutil.Error:
            pass
    return sorted(sizes)


def soon(what, test, seconds):
    end = time.monotonic() + seconds
    while not test():
        assert time.monotonic() < end, what
        time.sleep(.1)


if __name__ == "__main__":
    seat = Seat()
    profile = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
    profile.mkdir(parents=True)
    (profile / "preferences.json").write_text(json.dumps({"nap": 30, "restore": False}))
    heavy = {f"/{n}": HEAVY.format(n) for n in ("alone", "first", "second")}
    with site({"/": "<title>Calm</title>"}) as (calm, _), site(heavy, host="127.0.0.2") as (one, _), \
            site(heavy, host="127.0.0.3") as (two, log), Ichor(calm) as b:
        b.loaded()
        big = lambda: [size for size in pages(b) if size > 140]
        for address in (one + "/alone", two + "/first", two + "/second"):
            b.ask("open " + address)
            b.loaded()
        # Those two are one site, so they share a process.
        tabs = {t["title"]: t for t in b.state["tabs"]}
        assert tabs["first"]["renderer"] == tabs["second"]["renderer"] != tabs["alone"]["renderer"], tabs
        assert len(big()) == 2, pages(b)
        b.eval("window.mark = 'still me'; 0")
        b.ask("later 60")
        b.until("both asleep", lambda s: sum(t["rested"] for t in s["tabs"]) >= 2)
        # The one in front keeps the process of its neighbour, the lonely one's is gone.
        soon(f"still there: {pages(b)}", lambda: len(big()) == 1, 3)
        assert b.eval("mark") == "still me" and not b.tab["crashed"]
        b.ask(f"show {next(i for i, t in enumerate(b.state['tabs']) if t['title'] == 'alone')}")
        b.until("awake again", lambda s: b.tab["title"] == "alone" and b.tab["live"] and not b.tab["loading"])
        assert b.eval("much.length") == 150
        b.ask(f"show {next(i for i, t in enumerate(b.state['tabs']) if t['title'] == 'second')}")
        b.until("in front", lambda s: b.tab["title"] == "second")
        log.clear()
        seat.press("ctrl+w")
        b.until("closed", lambda s: s["closed"] == 1)
        soon("the page never heard that it goes", lambda: "/bye" in log, 3)
        if OURS:
            while (left := len(b.state["tabs"])) > 1:
                seat.press("ctrl+w")
                b.until("one less", lambda s: len(s["tabs"]) < left and not b.tab["loading"])
            assert b.tab["title"] == "Calm"
            soon(f"closed, but still there: {pages(b)}", lambda: not big(), 14)
    print("Sleeping tabs free their memory at once" + (", closed ones after ten seconds" if OURS else "") + ", shared pages stay")
