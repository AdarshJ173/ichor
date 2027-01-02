"""A video goes on in the corner when its tab is left, without the page noticing, and comes back to where it was."""
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

from fixture import site
from ichor import MIDDLE, Ichor, Seat

STYLE = "body{margin:0;background:#fff}video,iframe{display:block;width:640px;height:360px;margin:60px 0 0 90px;border:0}"
LOG = "const log=[];addEventListener('resize',()=>log.push('resize'));addEventListener('visibilitychange',()=>log.push(document.visibilityState));"
VIDEO = "<video id=v src=/clip.webm loop onclick='v.paused?v.play():v.pause()'></video>"
STAGE, EDGE, NEVER = 215, 16, 199


def page(title, body):
    return f"<!doctype html><title>{title}</title><style>{STYLE}</style><script>{LOG}</script>{body}"


class Card:
    """The card in the corner, found by where it should be."""

    def __init__(self, b, seat):
        self.b, self.seat, self.place, self.w, self.h = b, seat, 3, 416, 234

    def box(self):
        x, y, w, h = self.b.bounds(STAGE)
        return (x + w - EDGE - self.w if self.place & 1 else x + EDGE), (y + h - EDGE - self.h if self.place & 2 else y + EDGE)

    def at(self, x, y):
        """A point in it, from its left or right and top or bottom edge."""
        left, top = self.box()
        return left + (x if x >= 0 else self.w + x), top + (y if y >= 0 else self.h + y)

    def colour(self, x, y):
        picture = os.environ["ICHOR_ROOT"] + "/card.png"
        self.b.shot(picture)
        p = GdkPixbuf.Pixbuf.new_from_file(picture)
        px, py = (round(n) for n in self.at(x, y))
        return tuple(p.get_pixels()[py * p.get_rowstride() + px * p.get_n_channels():][:3])

    def shows(self, wanted=True, seconds=5):
        """The clip is red on the left and light blue on the right, a part of the way down."""
        end = time.monotonic() + seconds
        while True:
            left, right = self.colour(4, self.h * 2 // 3), self.colour(-4, self.h // 3)
            there = left[0] > 200 > 60 > left[1] and right[1] > 200 and right[2] > 200 and right[0] < 60
            if there == wanted:
                return
            assert time.monotonic() < end, f"video {'not ' if wanted else ''}in the corner: {left} {right}"
            time.sleep(.05)


def make(root):
    clip = root / "clip.webm"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15", "-f", "lavfi", "-i", "sine=frequency=440",
                    "-t", "30", "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "300k", "-c:a", "libopus", "-g", "15", str(clip)], check=True, stdin=subprocess.DEVNULL)
    return clip.read_bytes()


def served(clip):
    """Players jump only where the server hands out pieces."""
    def answer(request):
        asked = request.headers.get("Range")
        kind = {"Content-Type": "video/webm", "Accept-Ranges": "bytes"}
        if not asked:
            return 200, kind, clip
        first, _, last = asked.removeprefix("bytes=").partition("-")
        first, last = int(first), min(int(last or len(clip) - 1), len(clip) - 1)
        return 206, {**kind, "Content-Range": f"bytes {first}-{last}/{len(clip)}"}, clip[first:last + 1]
    return answer


def film(b, seat, n=0, seconds=10):
    """Starts the video of a tab, as a person does, and waits until it can be heard."""
    b.ask(f"show {n}")
    b.loaded()
    if b.state["tabs"][n]["sounds"]:
        return
    x, y = b.bounds(b.tab, "view")[:2]
    seat.click(x + 300, y + 200)
    b.until("sound", lambda s: s["tabs"][n]["sounds"], seconds)


def gone(b):
    return b.until("no card", lambda s: not s["corner"])


def anew():
    """A browser that knows nothing of the one before."""
    os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(dir=os.environ["ICHOR_ROOT"])


def there(b, n):
    return b.until("a card", lambda s: s["corner"] and s["corner"] == s["tabs"][n]["key"])


def whole(b, seat, url):
    """Leaving, coming back, moving, pulling, pausing, closing."""
    film(b, seat)
    card = Card(b, seat)
    look = "JSON.stringify([log, v.paused, v.outerHTML, v.getBoundingClientRect(), document.adoptedStyleSheets.length])"
    before = b.eval(look)
    b.ask("show 1")
    there(b, 0)
    card.shows()
    if os.environ.get("PICTURES"):
        seat.move(*card.at(100, 100))
        time.sleep(.7)
        b.shot(os.environ["PICTURES"] + "/corner.png")
    # A click on it leads back, and the page never noticed.
    seat.click(*card.at(100, 60))
    b.until("the film's tab", lambda s: s["tabs"][s["active"]]["title"] == "Film")
    gone(b)
    card.shows(False)
    assert b.eval(look) == before and before.startswith("[[],false"), (before, b.eval(look))
    # Into another corner, and it stays there.
    b.ask("show 1")
    there(b, 0)
    x, y = card.at(100, 100)
    card.place = 0
    seat.drag((x, y), card.at(160, 120))
    b.until("top left", lambda s: s["prefs"]["corner_place"] == 0)
    card.shows()
    # Larger, by the corner that points to the middle.
    x, y = card.at(-6, -6)
    seat.drag((x, y), (x + 120, y + 40))
    s = b.until("larger", lambda s: s["prefs"]["corner_wide"] > 500)
    card.w = s["prefs"]["corner_wide"]
    card.h = round(card.w * 9 / 16)
    assert abs(card.w - 536) < 12, card.w
    card.shows()
    # The line under it, then the button in the middle.
    film_time = lambda: float(b.ask("eval_at 0 v.currentTime")["value"])
    seat.move(*card.at(60, 60))
    time.sleep(.6)
    seat.click(*card.at(round(card.w * .75), -14))
    end = time.monotonic() + 4
    while film_time() < 18:
        assert time.monotonic() < end, film_time()
        time.sleep(.05)
    seat.click(*card.at(card.w // 2, card.h // 2))
    b.until("paused", lambda s: b.ask("eval_at 0 v.paused")["value"])
    there(b, 0)
    seat.click(*card.at(card.w // 2, card.h // 2))
    b.until("plays again", lambda s: not b.ask("eval_at 0 v.paused")["value"])
    # Closed: it stops, and the question comes where the person is.
    b.until("sound", lambda s: s["tabs"][0]["sounds"])
    seat.click(*card.at(20, 20))
    gone(b)
    assert b.ask("eval_at 0 v.paused")["value"]
    return card


def never(b, seat, card):
    """The answer to the question in the toast, which the settings take back."""
    b.ask(f"click {NEVER}")
    b.until("kept", lambda s: s["prefs"]["still"] == ["127.0.0.1"])
    film(b, seat)
    b.ask("show 1")
    time.sleep(.6)
    assert not b.state["corner"]
    card.shows(False)
    seat.press("ctrl+,")
    seat.click(*b.section("Tabs"))
    seat.click(*b.option("Still"))
    b.until("asked no more", lambda s: s["prefs"]["still"] == [])


def players(url, other, seat):
    """Players in rooms of their own, in frames of other sites, tall ones, and pages shown larger."""
    with Ichor(url + "/other", url + "/room", url + "/frame", url + "/tall") as b:
        b.loaded()
        card = Card(b, seat)
        for n, name in enumerate(("room", "frame"), 1):
            film(b, seat, n)
            if name == "frame":
                seat.press("ctrl+=")
                b.until("larger", lambda s: s["tabs"][n]["zoom"] > 100)
            b.ask("show 0")
            there(b, n)
            card.shows()
            # The button reaches into a frame too.
            seat.click(*card.at(card.w // 2, card.h // 2))
            b.until("quiet", lambda s: not s["tabs"][n]["sounds"])
            # Paused, it waits there, and its tab doesn't sleep.
            b.ask("later 600")
            time.sleep(.2)
            there(b, n)
            seat.click(*card.at(card.w // 2, card.h // 2))
            b.until("sound", lambda s: s["tabs"][n]["sounds"])
            card.shows()
        # The next one takes the corner over.
        film(b, seat, 3)
        b.ask("show 0")
        there(b, 3)
        card.shows()
        assert b.ask(f"eval_at 3 JSON.stringify(log)")["value"] == "[]"
        # Another page in that tab, and the card goes.
        b.ask("eval_at 3 location.href='/other'")
        gone(b)
        # So it does with its tab.
        film(b, seat, 1)
        b.ask("show 0")
        there(b, 1)
        row = next(t for t in b.state["tabs"] if t["title"] == "room")
        seat.click(*b.where(row, "row"), MIDDLE)
        b.until("closed", lambda s: len(s["tabs"]) == 3)
        gone(b)


def left_alone(url, seat):
    """No card: without sound, when muted, beside the other page, and when it isn't wanted."""
    with Ichor(url + "/other", url + "/radio", url + "/") as b:
        b.loaded()
        film(b, seat, 1)
        b.ask("show 0")
        time.sleep(.6)
        assert not b.state["corner"], "a radio has no picture"
        assert b.state["tabs"][1]["sounds"]
        film(b, seat, 2)
        seat.press("ctrl+m")
        b.until("muted", lambda s: s["tabs"][2]["muted"])
        b.ask("show 0")
        time.sleep(.4)
        assert not b.state["corner"], "nobody hears it"
        b.ask("show 2")
        seat.press("ctrl+m")
        b.until("heard", lambda s: not s["tabs"][2]["muted"])
        # The start page is another place as well.
        seat.press("ctrl+t")
        time.sleep(.3)
        seat.press("esc")
        assert not b.state["corner"]
        seat.press("ctrl+,")
        b.until("a card", lambda s: s["corner"])
        seat.click(*b.section("Tabs"))
        seat.click(*b.option("Corner"))
        b.until("off", lambda s: not s["prefs"]["corner"])
        gone(b)
        assert b.ask("eval_at 2 JSON.stringify([v.paused, v.popover])")["value"] == "[false,null]", "it plays on behind"


if __name__ == "__main__":
    if "PULSE_SINK" not in os.environ:
        os.execvp("tools/test-sound.sh", ["tools/test-sound.sh", "python3", __file__])
    seat = Seat()
    clip = served(make(Path(os.environ["ICHOR_ROOT"])))
    room = "<div id=host></div><script>const r=host.attachShadow({mode:'open'});r.innerHTML=`<style>video{width:640px;height:360px;margin:60px 0 0 90px;transform:rotate(3deg);opacity:.5}</style>" + VIDEO.replace("onclick='v.", "onclick='this.").replace("?v.", "?this.").replace(":v.", ":this.") + "`;const v=r.querySelector('video')</script>"
    tall = VIDEO.replace("<video", "<video style='width:180px;height:320px;object-fit:cover;margin:60px 0 0 230px'")
    with site({"/player": "<style>body{margin:0}video{width:100%;height:100%}</style>" + VIDEO, "/clip.webm": clip}, host="127.0.0.2") as (other, _):
        pages = {"/": page("Film", VIDEO), "/other": page("Other", "words"), "/room": page("room", room), "/tall": page("tall", tall),
                 "/frame": page("frame", f"<iframe src={other}/player allow='autoplay; fullscreen'></iframe>"),
                 "/radio": page("radio", "<audio id=v src=/clip.webm loop></audio><button style='position:fixed;inset:0;width:100%' onclick='v.play()'>play</button>"), "/clip.webm": clip}
        with site(pages) as (url, _):
            with Ichor(url + "/", url + "/other") as b:
                never(b, seat, whole(b, seat, url))
            anew()
            players(url, other, seat)
            anew()
            left_alone(url, seat)
    print("A left video goes on in the corner, moves, grows, jumps, pauses and comes back; the page never notices; rooms, frames, and one no for a site")
