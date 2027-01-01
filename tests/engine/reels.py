"""A feed the way Instagram Reels sends it: every clip starts in 360p and moves up to 720p while it plays, over what is
buffered already and back down again, with HE-AAC sound in a track of its own, and starts again at its end. Offline."""
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time

import psutil

from feed import segments
from fixture import site
from ichor import Ichor, Seat

PAGE = r"""<!doctype html><title>Reels</title>
<style>body{margin:0;background:#000}main{height:100vh;overflow:auto;scroll-snap-type:y mandatory}
section{height:100vh;scroll-snap-align:start;display:grid;place-items:center}video{height:99vh}</style><main></main><script>
const parts = PARTS, feed = document.querySelector('main'), types = {low: 'video/mp4; codecs="avc1.4d001e"', high: 'video/mp4; codecs="avc1.64001f"', sound: 'audio/mp4; codecs="mp4a.40.5"'};
let active, count = 0, added = 0, errors = [], times = [], gaps = [], last = 0, sizes = new Set(), frames = 0, dropped = 0, stalls = 0;
const error = e => { errors.push(String(e && e.message || e)); document.title = 'Error: ' + errors.at(-1); };
const frame = t => { if (last && t - last > 60) gaps.push(Math.round(t - last)); last = t; requestAnimationFrame(frame); };
const get = async (key, n, id) => (await fetch('/' + key + '/' + n + '?' + id)).arrayBuffer();
const done = (sb, data) => new Promise((yes, no) => { sb.onupdateend = yes; sb.onerror = () => no(Error('append')); sb.appendBuffer(data); });
function add() {
    const id = added++, holder = document.createElement('section'), v = document.createElement('video'), ms = new MediaSource();
    v.playsInline = true; v.preload = 'auto';
    v.onerror = () => error('clip ' + id + ': ' + v.error.code + ' ' + v.error.message);
    v.onwaiting = () => { if (v === active && v.currentTime > .2) stalls++; };
    v.onresize = () => sizes.add(v.videoWidth);
    v.onended = () => { v.currentTime = 0; v.play().catch(error); };
    v.src = URL.createObjectURL(ms);
    v.start = new Promise(go => v.go = go);
    ms.addEventListener('sourceopen', async () => {
        URL.revokeObjectURL(v.src);
        try {
            const video = ms.addSourceBuffer(types.low), sound = ms.addSourceBuffer(types.sound), open = () => ms.readyState === 'open';
            const total = parts.low - 1;
            await Promise.all([(async () => {
                // One piece of the small one is there before anybody looks at it.
                await done(video, await get('low', 0, id)); await done(video, await get('low', 1, id));
                await v.start;
                if (!open()) return;
                await done(video, await get('high', 0, id));
                // The good one also replaces the piece that plays right now.
                for (let n = id % 3 ? 2 : 1; n <= total; n++) {
                    if (!open()) return;
                    if (id % 4 === 3 && n === 4) await done(video, await get('low', 0, id));
                    await done(video, await get(id % 4 === 3 && n >= 4 ? 'low' : 'high', n, id));
                }
            })(), (async () => {
                await done(sound, await get('sound', 0, id)); await done(sound, await get('sound', 1, id));
                await v.start;
                for (let n = 2; n < parts.sound; n++) { if (!open()) return; await done(sound, await get('sound', n, id)); }
            })()]);
            if (open()) ms.endOfStream();
        } catch (e) { if (v.isConnected) error(e); }
    }, {once: true});
    holder.append(v); feed.append(holder);
}
for (let i = 0; i < 5; i++) add();
function next() {
    const start = performance.now();
    if (active) {
        const q = active.getVideoPlaybackQuality();
        frames += q.totalVideoFrames; dropped += q.droppedVideoFrames;
        active.pause();
        if (count > 2) { feed.firstChild.remove(); add(); }
    } else requestAnimationFrame(frame);
    const v = active = feed.children[Math.min(count++, 2)].firstChild;
    v.scrollIntoView({behavior: 'instant'});
    v.go();
    v.requestVideoFrameCallback(() => { times.push(Math.round(performance.now() - start)); if (!errors.length) document.title = 'Frame ' + count; });
    v.play().catch(e => { if (e.name !== 'AbortError') error(e); });
}
addEventListener('click', next, {once: true});
addEventListener('wheel', e => { e.preventDefault(); next(); }, {passive: false});
</script>"""


def make():
    """Our own pictures and tones in the shape Instagram sends: pieces of two seconds, H.264 High and Main, HE-AAC."""
    with tempfile.TemporaryDirectory() as place:
        place = Path(place)
        move = ["-movflags", "+frag_keyframe+empty_moov+default_base_moof", "-f", "mp4"]
        look = ["-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=24", "-t", "8", "-g", "48", "-keyint_min", "48", "-sc_threshold", "0", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast"]
        jobs = {"high": look + ["-profile:v", "high", "-level:v", "3.1", "-b:v", "1200k"],
                "low": look + ["-vf", "scale=360:640", "-profile:v", "main", "-level:v", "3.0", "-b:v", "200k"]}
        for key, words in jobs.items():
            subprocess.run(["ffmpeg", "-v", "error", *words, *move, place / key], check=True)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=44100", "-t", "8", "-ac", "2", "-f", "wav", place / "wav"], check=True)
        subprocess.run(["gst-launch-1.0", "-q", "filesrc", f"location={place}/wav", "!", "wavparse", "!", "audioconvert", "!", "fdkaacenc", "bitrate=48000", "!",
                        "audio/mpeg,mpegversion=4,profile=he-aac-v1", "!", "aacparse", "!", "mp4mux", "!", "filesink", f"location={place}/he"], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "mp4", "-i", place / "he", "-c", "copy", "-frag_duration", "2000000", "-movflags", "+empty_moov+default_base_moof", "-f", "mp4", place / "sound"], check=True)
        return {key: list(segments((place / key).read_bytes())) for key in ("low", "high", "sound")}


def run(count):
    assert os.environ["PULSE_SOURCE"] == "ichor_test.monitor"
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    seat = Seat()
    made = make()
    print("pieces", {k: len(v) for k, v in made.items()}, flush=True)
    pages = {f"/{key}/{n}": (lambda _, data=data: (time.sleep(.04), (200, {"Content-Type": "video/mp4"}, data))[1]) for key, all_ in made.items() for n, data in enumerate(all_)}
    pages["/"] = PAGE.replace("PARTS", json.dumps({k: len(v) for k, v in made.items()}))
    with site(pages) as (url, _), Ichor(url) as b:
        b.loaded()
        app = psutil.Process(b.process.pid)
        time.sleep(1)
        renderer = max((p for p in app.children(recursive=True) if p.name() == "WebKitWebProcess"), key=lambda p: p.memory_info().rss)
        began, used, peak = time.monotonic(), sum(renderer.cpu_times()[:2]), [0, 0, 0]
        for n in range(1, count + 1):
            seat.click(610, 430) if n == 1 else seat.wheel(1)
            end = time.monotonic() + 8
            while b.tab["title"] != f"Frame {n}":
                if b.tab["title"].startswith("Error") or b.tab["crashed"] or time.monotonic() > end:
                    print("STUCK at clip", n, b.tab["title"], "crashed" if b.tab["crashed"] else "", "threads", renderer.num_threads())
                    if os.getenv("HOLD"):
                        print("renderer", renderer.pid, flush=True)
                        time.sleep(float(os.environ["HOLD"]))
                    raise SystemExit(1)
                time.sleep(.02)
            # Most are skipped quickly, every fourth is watched past its end.
            time.sleep(9.5 if n % 8 == 4 else 3.2 if n % 4 == 2 else .5)
            peak = list(map(max, peak, [renderer.num_fds(), renderer.num_threads(), renderer.memory_info().rss >> 20]))
        cpu = (sum(renderer.cpu_times()[:2]) - used) / (time.monotonic() - began) * 100
        data = b.eval("({times, gaps, errors, sizes: [...sizes], frames, dropped, stalls})")
        print("First picture ms (median / worst):", statistics.median(data["times"]), max(data["times"]), "- renderer CPU %", round(cpu), "- peak files, threads, MiB", peak)
        print({k: v for k, v in data.items() if k != "times"})
        assert not data["errors"] and {360, 720} <= set(data["sizes"]), data


if __name__ == "__main__":
    run(int(os.environ.get("CLIPS", "24")))
