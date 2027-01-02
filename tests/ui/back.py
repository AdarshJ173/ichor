"""The back button shows the last pages as they were, on the same site and across sites, and while they wait they take little
memory. A page that had to go finds its place and what was typed again. Needs Ichor's own engine: the system's keeps two pages for all tabs together."""
import os
import time
from contextlib import ExitStack

from fixture import site
from ichor import Ichor, Seat
from squeeze import compressed, memory

PAGE = "<!doctype html><title>Page</title><textarea id=words></textarea><div style='height:4000px'></div><script>const all = []; for (let i = 0; i < 200000; i++) all.push({i})</script>"

if __name__ == "__main__":
    assert os.environ.get("ICHOR_EXPECT_ENGINE"), "only with Ichor's own engine"
    seat = Seat()
    with ExitStack() as stack:
        sites = [stack.enter_context(site({"/": PAGE, "/more": PAGE}, f"127.0.0.{n}"))[0] for n in (1, 2, 3)]
        way = [address + path for address in sites for path in ("/", "/more")]
        with Ichor(way[0]) as b:
            front = lambda s: s["tabs"][s["active"]]
            b.loaded()
            for n, address in enumerate(way):
                if n:
                    b.eval(f"location.href = '{address}'; 1")
                    b.until(address, lambda s: front(s)["url"] == address and not front(s)["loading"])
                b.eval(f"words.value = 'typed {n}'; scrollTo(0, {1000 + n}); 1")
                time.sleep(.2)
            waiting = lambda: sorted((m for m in memory(b).values() if sum(m) > 50), key=lambda m: m[0])
            before = waiting()
            if compressed():
                b.until("smaller while they wait", lambda s: len([m for m in waiting() if m[0] < before[-1][0] / 2]) >= 2, 20)
            slowest = 0
            for n in range(len(way) - 2, -1, -1):
                start = time.monotonic()
                seat.press("alt+left")
                b.until("as it was", lambda s: front(s)["url"] == way[n] and b.eval("words.value + ' ' + scrollY") == f"typed {n} {1000 + n}")
                slowest = max(slowest, time.monotonic() - start)
        # More sites than are kept, each left right after scrolling. That place was lost: it's written down 300 ms later.
        way = [stack.enter_context(site({"/": PAGE}, f"127.0.1.{n}"))[0] + "/" for n in range(1, 12)]
        with Ichor(way[0]) as b:
            b.until("the first", lambda s: front(s)["url"] == way[0] and not front(s)["loading"])
            for n, address in enumerate(way):
                if n:
                    b.eval(f"location.href = '{address}'; 1")
                    b.until(address, lambda s: front(s)["url"] == address and not front(s)["loading"])
                b.eval(f"window.kept = 1; words.value = 'typed {n}'; scrollTo(0, {1000 + n}); 1")
            kept = 0
            for n in range(len(way) - 2, -1, -1):
                seat.press("alt+left")
                b.until("its place", lambda s: front(s)["url"] == way[n] and b.eval("words.value + ' ' + scrollY") == f"typed {n} {1000 + n}")
                kept += b.eval("window.kept || 0")
            assert 2 <= kept < 10, f"{kept} pages kept"
    print(f"Five pages back on three sites, each as it was left, the slowest after {slowest * 1000:.0f} ms. Of ten sites {kept} waited, the others found their place again")
