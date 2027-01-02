"""The memory of tabs behind the others goes into compressed swap. They go on meanwhile, and are there at once."""
import re
import time
from pathlib import Path

import psutil

from fixture import site
from ichor import Ichor

HEAVY = """<!doctype html><title>{0}</title><input id=words value=typed><script>const all = []; for (let i = 0; i < 600000; i++) all.push({{i, name: 'n' + i}});
let ticks = 0; setInterval(() => ticks++, 100); const sum = () => all.reduce((n, o) => n + o.i, 0);
const shown = () => requestAnimationFrame(() => requestAnimationFrame(() => fetch('/shown')));
document.addEventListener('visibilitychange', () => document.hidden || shown());</script>"""


def compressed():
    """As in rest.h: the swap that is filled first is memory."""
    rows = [line.split() for line in Path("/proc/swaps").read_text().splitlines()[1:]]
    if not rows:
        return False
    first = max(rows, key=lambda r: int(r[4]))
    if first[0].startswith("/dev/zram"):
        return int(first[3]) < int(first[2]) * .9
    zswap = Path("/sys/module/zswap/parameters/enabled")
    return zswap.exists() and zswap.read_text().startswith("Y")


def memory(b):
    """For each page's process: megabytes in memory, and in swap."""
    found = {}
    for p in psutil.Process(b.process.pid).children(recursive=True):
        if p.name().startswith("WebKitWeb"):
            text = Path(f"/proc/{p.pid}/smaps_rollup").read_text()
            found[p.pid] = tuple(int(re.search(rf"^{name}:\s+(\d+)", text, re.M)[1]) / 1024 for name in ("Pss", "SwapPss"))
    return found


def heavy(b):
    return sorted((m for m in memory(b).values() if sum(m) > 90), key=lambda m: m[0])


if __name__ == "__main__":
    pages = {"/": HEAVY.format("heavy"), "/shown": ""}
    with site(pages) as one, site(pages, host="127.0.0.2") as two, site(pages, host="127.0.0.3") as three, Ichor(*[url + "/" for url, _ in (one, two, three)]) as b:
        for n in range(3):
            b.ask(f"show {n}")
            b.loaded()
        before = heavy(b)
        assert len(before) == 3 and all(m[1] < 5 for m in before), before
        b.ask("later 2")
        time.sleep(1)
        assert all(m[1] < 5 for m in heavy(b)), "somebody may come right back"
        b.ask("later 4")
        if not compressed():
            time.sleep(1)
            assert all(m[1] < 5 for m in heavy(b)), "never to a disk"
            print("No compressed swap here, so nothing was squeezed")
            raise SystemExit
        b.until("squeezed", lambda s: heavy(b)[1][0] < before[1][0] / 2)
        time.sleep(1)
        after = heavy(b)
        assert after[2][0] > before[0][0] * .8 and after[2][1] < 5, f"the one in front stays: {after}"
        # They go on, and nothing is lost.
        ticks = float(b.ask("eval_at 0 ticks")["value"])
        b.until("goes on", lambda s: float(b.ask("eval_at 0 ticks")["value"]) > ticks + 1)
        one[1].clear()
        start = time.monotonic()
        b.ask("show 0")
        while "/shown" not in one[1]:
            assert time.monotonic() < start + 2
            time.sleep(.002)
        took = time.monotonic() - start
        assert b.eval("words.value + sum()") == "typed179999700000"
    print(f"{before[1][0]:.0f} MB became {after[1][0]:.0f} behind the others, and the page was back in {took * 1000:.0f} ms")
