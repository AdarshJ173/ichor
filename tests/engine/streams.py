"""Feed regression. Real H.264 + AAC through HTTP, MSE, GStreamer and the compositor."""
import os
import resource
import subprocess
import sys

import psutil

sys.path.insert(0, "tests/ui")
from fixture import site
from ichor import Ichor, Seat

PAGE = """<!doctype html><title>Clips</title>
<style>body{margin:0}main{height:100vh;overflow:auto}section{height:100vh;display:grid;place-items:center}
video{height:100vh}</style><main></main><script>
const feed = document.querySelector('main'), mse = location.search === '?mse';
let saved, active, oldSource, oldTime, seeked = false, closedSource = false, playing = 0, presented = 0;
let next = 0, errors = [], frames = 0;
const error = e => errors.push(e.message || e.name || String(e));
function add() {
    const holder = document.createElement('section'), v = document.createElement('video');
    const url = '/clip?' + next++;
    v.muted = v.playsInline = true;
    v.preload = 'auto';
    holder.append(v);
    feed.append(holder);
    v.onerror = () => error(v.error);
    if (!mse) { v.src = url; return; }
    // Persistent callbacks deliberately retain their target, as in a real player.
    const source = new MediaSource();
    v.src = URL.createObjectURL(source);
    source.onsourceclose = () => { if (v === saved) closedSource = true; };
    source.onsourceopen = async () => {
        try {
            if (source.sourceBuffers.length) return;
            URL.revokeObjectURL(v.src);
            const buffer = source.addSourceBuffer('video/mp4; codecs="avc1.64001f, mp4a.40.2"');
            const bytes = await (await fetch(url)).arrayBuffer();
            buffer.onupdateend = () => {
                if (source.readyState === 'open' && !buffer.updating) source.endOfStream();
            };
            buffer.appendBuffer(bytes);
        } catch (e) { error(e); }
    };
}
for (let i = 0; i < 6; i++) add();
function advance() {
    if (active) {
        active.pause();
        if (!saved) {
            saved = active;
            oldTime = saved.currentTime;
            oldSource = saved.currentSrc;
            saved.onseeked = () => seeked = true;
        }
        feed.firstElementChild.remove();
        add();
    }
    active = feed.firstElementChild.firstElementChild;
    active.scrollIntoView({behavior:'instant'});
    active.requestVideoFrameCallback(() => presented++);
    active.play().then(() => playing++).catch(error);
}
function restore() {
    active.pause();
    if (!saved.paused || saved.currentSrc !== oldSource || !oldTime ||
        Math.abs(saved.currentTime - oldTime) > .2) error('lost detached player');
    feed.prepend(saved);
    saved.currentTime = 1;
    saved.requestVideoFrameCallback(() => frames++);
    saved.play().catch(error);
}
document.addEventListener('click', advance, {once:true});
</script>"""


def video():
    return subprocess.check_output([
        "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "3",
        "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "26", "-g", "30",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+frag_keyframe+empty_moov+default_base_moof",
        "-f", "mp4", "pipe:1",
    ])


def check(seat, url, mode, count):
    with Ichor(url + "/?" + mode) as b:
        b.loaded()
        b.until("preload", lambda _: b.eval("[...document.querySelectorAll('video')].every(v => v.readyState >= 2)"))
        app = psutil.Process(b.process.pid)
        renderer = next(p for p in app.children(recursive=True) if p.name() == "WebKitWebProcess")
        start = renderer.num_fds(), renderer.num_threads()
        seat.click(700, 420)
        peak = start
        for i in range(1, count + 1):
            b.until("presented video", lambda _: b.eval(f"errors.length || (playing === {i} && presented === {i} && active.currentTime > .15)"))
            assert not b.eval("errors"), b.eval("errors")
            usage = renderer.num_fds(), renderer.num_threads()
            peak = tuple(map(max, peak, usage))
            if i < count:
                b.eval("advance(), true")
        b.eval("restore(), true")
        b.until("resumed the same video", lambda _: b.eval("seeked && frames && saved.currentTime > 1.2"))
        assert not b.eval("errors"), b.eval("errors")
        assert b.eval("saved.currentSrc === oldSource && saved.buffered.length > 0")
        if mode == "mse":
            # A detached player kept by script still has its MediaSource listeners.
            assert not b.eval("closedSource")
            b.eval("saved.removeAttribute('src'), saved.load(), true")
            b.until("source closed", lambda _: b.eval("closedSource"))
        assert peak[0] < 1000 and peak[1] < 450, (start, peak)
        print(mode, count, "clips presented, retained player resumed, peak FDs/threads", peak, flush=True)


if __name__ == "__main__":
    seat = Seat()
    assert os.environ["PULSE_SOURCE"] == "ichor_test.monitor"
    clip = video()

    def serve(request):
        start, _, end = request.headers.get("Range", "").partition("=")[2].partition("-")
        i, j = int(start or 0), int(end or len(clip) - 1)
        headers = {"Content-Type": "video/mp4", "Accept-Ranges": "bytes"}
        if start:
            headers["Content-Range"] = f"bytes {i}-{j}/{len(clip)}"
        return (206 if start else 200), headers, clip[i:j + 1]

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # Even a renderer that cannot raise its limit must keep up.
    resource.setrlimit(resource.RLIMIT_NOFILE, (1024, 1024))
    with site({"/": PAGE, "/clip": serve}) as (url, _):
        check(seat, url, "mse", 48)
        check(seat, url, "direct", 30)
