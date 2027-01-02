"""A burst of notches must not keep scrolling in the old direction after a reversal."""
import statistics
import sys
import time

sys.path.insert(0, "tests/ui")
from fixture import site
from ichor import Ichor, Seat

PAGE = """<!doctype html><title>Wheel</title>
<style>body{margin:0}main{height:100vh;overflow:auto}section{height:100%}
.snap{scroll-snap-type:y mandatory}.snap section{scroll-snap-align:start}</style>
<main></main><script>
const box = document.querySelector('main');
box.innerHTML = '<section></section>'.repeat(16);
let events = [], moves = [];
addEventListener('wheel', e => events.push([performance.now(), box.scrollTop, e.deltaY]), {passive:true});
box.addEventListener('scroll', () => moves.push([performance.now(), box.scrollTop]), {passive:true});
const clear = () => {events = []; moves = []; return box.scrollTop};
</script>"""


def burst(b, seat, steps):
    start = b.eval("clear()")
    for delta in steps:
        seat._session("NotifyPointerAxisDiscrete", "(ui)", 0, delta)
        time.sleep(.027)
    b.until("motion stopped", lambda _: b.eval(
        "moves.length > 0 && events.length > 0 && performance.now() - Math.max(moves.at(-1)[0], events.at(-1)[0]) > 100"))
    events, moves = b.eval("[events, moves]")
    return events, moves, moves[-1][1] - start, round(moves[-1][0] - events[-1][0])


if __name__ == "__main__":
    seat = Seat()
    with site({"/": PAGE}) as (url, _), Ichor(url) as b:
        b.loaded()
        seat.move(715, 420)
        _, _, step, _ = burst(b, seat, [1])
        assert step > 0
        tails = []
        for direction in (1, -1, 1):
            events, moves, distance, tail = burst(b, seat, [direction] * 6)
            assert len(moves) > 1 and abs(distance - direction * step * 6) <= 3, (events, moves)
            tails.append(tail)
        events, moves, _, _ = burst(b, seat, [1] * 5 + [-1, -1])
        reverse = next(y for _, y, dy in events if dy < 0)
        final = moves[-1][1]
        print("One notch:", step, "px; six notches, time after last event:", tails, "ms; reversed at", reverse, "ended at", final)
        assert final < reverse, "the page kept moving down after two upward notches"
        assert statistics.median(tails) < 135, tails
        b.eval("box.scrollTop=0; box.className='snap'; true")
        b.until("back to start", lambda _: b.eval("box.scrollTop === 0"))
        time.sleep(.15)
        _, _, page, _ = burst(b, seat, [1])
        assert abs(page - b.eval("box.clientHeight")) <= 1, page
        _, _, back, _ = burst(b, seat, [-1])
        assert page + back == 0, (page, back)
        print("Smooth discrete scrolling, direction change and both snap destinations passed")
