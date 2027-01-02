"""Compositor input to page response. Run under tools/headless.sh with the test driver.

The clock starts before sending input, not after Seat.click's settling delay.
The two warm tabs acknowledge the first animation frame after becoming visible.
This measures when the page is ready to draw, not physical panel scanout.
"""
import os
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests" / "ui"))
from fixture import site
from ichor import Ichor, LEFT, Seat

PAGE = """<!doctype html><title>PAGE</title><style>body{margin:0;height:12000px}</style>
<body><script>
window.shown = window.clickAt = window.downAt = 0;
window.scrolls = [];
document.addEventListener("visibilitychange", () => {
    if (!document.hidden) requestAnimationFrame(() => { shown = Date.now() });
});
addEventListener("pointerdown", () => downAt = Date.now());
addEventListener("click", () => {
    document.body.style.background = clickAt % 2 ? "#345" : "#456";
    requestAnimationFrame(() => { clickAt = Date.now() });
});
addEventListener("scroll", () => scrolls.push([Date.now(), scrollY]), {passive:true});
</script>"""


def button(seat, down):
    seat._session("NotifyPointerButton", "(ib)", LEFT, down)


def now():
    return time.time_ns() // 1_000_000


def wait(fn):
    end = time.monotonic() + 3
    while time.monotonic() < end:
        if value := fn():
            return value
        time.sleep(.003)
    raise RuntimeError("no response to input")


def report(name, values):
    print(f"{name:27s} median {statistics.median(values):5.1f} ms  worst {max(values):4d} ms  n={len(values)}")


def run(rounds):
    seat = Seat()
    pages = {"/" + name: PAGE.replace("PAGE", name) for name in ("one", "two")}
    with site(pages) as (url, _), Ichor(url + "/one", url + "/two") as b:
        b.loaded()
        rows = [b.where(t, "row") for t in b.state["tabs"]]
        for i in (1, 0):
            seat.click(*rows[i])
            b.until("warm", lambda s: s["active"] == i and not s["tabs"][i]["loading"])
        for mouse in (True, False):
            switches = []
            for i in [1, 0] * rounds:
                if mouse:
                    seat.move(*rows[i])
                    start = now()
                    button(seat, True)
                    time.sleep(.100)
                    button(seat, False)
                else:
                    start = now()
                    seat.press("ctrl+pagedown")
                wait(lambda: b.state["active"] == i)
                switches.append(wait(lambda: b.eval(f"shown >= {start} && shown")) - start)
            report("Tab press (100 ms hold)" if mouse else "Ctrl+PageDown", switches)
        seat.move(700, 420)
        down, click, first, last, distance = [], [], [], [], []
        for _ in range(rounds):
            b.eval("scrolls.length = 0")
            start = now()
            button(seat, True)
            button(seat, False)
            wait(lambda: b.eval(f"clickAt >= {start}"))
            a, z, y = b.eval("[downAt, clickAt, scrollY]")
            down.append(a - start)
            click.append(z - start)
            start = now()
            seat._session("NotifyPointerAxisDiscrete", "(ui)", 0, 1)
            time.sleep(.35)
            events = b.eval("scrolls")
            assert events and events[-1][1] > y, events
            first.append(events[0][0] - start)
            last.append(events[-1][0] - start)
            distance.append(events[-1][1] - y)
        for name, values in (("Pointer down to page", down), ("Click to frame", click),
                             ("Wheel to first motion", first), ("Wheel to final motion", last)):
            report(name, values)
        print("Wheel distance (CSS px):", sorted(set(distance)))


if __name__ == "__main__":
    run(int(os.getenv("ROUNDS", "8")))
