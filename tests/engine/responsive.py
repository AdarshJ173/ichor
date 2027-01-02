"""A click must get a turn while a page works through a batch of cached scripts."""
import statistics
import sys
import time

sys.path.insert(0, "tools")
from latency import Ichor, Seat, button, now, site, wait

PAGE = """<!doctype html><title>Input</title>
<script src="/unit.js"></script><body>
<script>
let ran, started, ordered, down, clicked, frame, atDown, atFrame;
function add(i) {
    const s = document.createElement("script");
    s.async = !ordered;
    s.dataset.i = i;
    s.src = "/unit.js";
    document.head.append(s);
}
function work(i) {
    if (!ran.length) started = Date.now();
    ran.push(i);
    // A new arrival must not jump ahead of work already waiting in order.
    if (i === 2) add(42);
    const end = performance.now() + 4;
    while (performance.now() < end) {}
}
function batch(inOrder) {
    ran = []; down = clicked = frame = started = 0; ordered = inOrder;
    for (let i = 0; i < 42; ++i) add(i);
}
addEventListener("pointerdown", () => { down = Date.now(); atDown = ran.length });
addEventListener("click", () => {
    ++clicked;
    document.body.style.backgroundColor = ordered ? "#cae" : "#eac";
    requestAnimationFrame(() => { frame = Date.now(); atFrame = ran.length });
});
</script>"""
UNIT = """if (document.currentScript.dataset.i) work(Number(document.currentScript.dataset.i));"""


def measure(b, seat, ordered):
    down_times, frame_times, completed = [], [], []
    for delay in (.018, .025, .032, .021, .028):
        b.eval("batch(" + ("true" if ordered else "false") + ");true")
        time.sleep(delay)
        start = now()
        button(seat, True)
        button(seat, False)
        wait(lambda: b.eval("frame > 0 && ran.length >= 43"))
        ran, count, began, down, frame, at_down, at_frame = b.eval(
            "[ran, clicked, started, down, frame, atDown, atFrame]")
        assert count == 1 and (ran if ordered else sorted(ran)) == list(range(43)), (count, ran)
        assert began <= start and at_down > 0, "the click preceded the work"
        down_times.append(down - start)
        frame_times.append(frame - start)
        completed.append(at_frame)
    print("ordered" if ordered else "async", "down (ms)", down_times,
          "click to animation callback (ms)", frame_times, "scripts finished by callback", completed, flush=True)
    return statistics.median(frame_times), statistics.median(completed)


if __name__ == "__main__":
    pages = {"/": PAGE, "/unit.js": (200, {"Content-Type": "text/javascript", "Cache-Control": "max-age=300"}, UNIT)}
    seat = Seat()
    with site(pages) as (url, _), Ichor(url) as b:
        b.loaded()
        seat.move(700, 410)
        results = [measure(b, seat, ordered) for ordered in (True, False)]
        for delay, completed in results:
            assert delay < 95 and completed < 40, "click waited for nearly the entire script batch"
