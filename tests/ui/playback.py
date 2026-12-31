"""Open the shield on a real video and after the page removes a failed player."""
import subprocess
import time

from fixture import site
from ichor import Ichor, Seat

PAGE = """<!doctype html><title>Playback</title>
<video muted playsinline autoplay loop width="480" height="270" src="/clip.webm?private-text"></video>
<video muted playsinline style="position:absolute;top:300vh" src="/clip.webm?preload"></video>
<script>
const movie = document.querySelector('video');
window.ichorPlayback = () => 'spoofed note';
function fail() {
    const v = document.createElement('video');
    document.body.appendChild(v);
    v.onerror = () => { v.remove(); document.title='Failed player removed'; };
    v.src = '/bad.mp4?private-text';
}
</script>"""


def report(b, seat, expected):
    seat.click(*b.where("shield"))
    b.until(expected, lambda _: expected in b.words("shield"))
    text = b.words("shield")
    assert not any(s in text for s in ("private-text", "spoofed note", "/clip.webm", "/bad.mp4", "127.0.0.1")), text
    return text


if __name__ == "__main__":
    seat = Seat()
    clip = subprocess.check_output(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
        "testsrc2=size=320x180:rate=15", "-t", "5", "-c:v", "libvpx", "-deadline", "realtime",
        "-cpu-used", "8", "-threads", "2", "-f", "webm", "pipe:1"])
    pages = {"/": PAGE, "/plain": "<title>Plain</title>",
             "/clip.webm": (200, {"Content-Type": "video/webm", "Accept-Ranges": "none"}, clip),
             "/bad.mp4": (200, {"Content-Type": "video/mp4"}, b"not a movie")}
    with site(pages) as (url, log), Ichor(url) as b:
        b.loaded()
        b.until("advancing", lambda _: b.eval("movie.currentTime > .4"))
        b.eval("movie.dispatchEvent(new Event('error')); true")
        first = report(b, seat, "Video: playing")
        assert "320 × 180" in first and "buffered" in first and "frames dropped" in first and "error" not in first, first
        seat.press("esc")
        b.eval("fail(); true")
        b.until("failed", lambda _: b.tab["title"] == "Failed player removed")
        second = report(b, seat, "Last video error on page:")
        assert "Video: playing" in second, second
        seat.press("esc")
        b.ask("open " + url + "/plain")
        b.until("another tab", lambda _: b.tab["title"] == "Plain")
        report(b, seat, "Protection")
        time.sleep(.2)
        assert "Video:" not in b.words("shield") and "video error" not in b.words("shield")
        assert not any("private-text" in path and not path.startswith(("/clip.webm", "/bad.mp4")) for path in log)
        print("Visible player, frame counters, removed player error, isolation and reset on another tab passed")
