"""Measure an unmuted vertical feed with six preloaded players, separate
fragmented video/audio tracks, changing decoders and real compositor input."""
import json
import os
from pathlib import Path
import resource
import statistics
import time

import psutil

from formats import FORMATS, encode
from fixture import site
from ichor import Ichor, Seat

PAGE = r"""<!doctype html><title>Feed</title>
<style>body{margin:0}main{height:100vh;overflow:auto;scroll-snap-type:y mandatory}
section{height:100vh;scroll-snap-align:start;display:grid;place-items:center}video{height:99vh}</style>
<main></main><script>
const list = FORMATS, parts = PARTS, feed = document.querySelector('main');
let active, added=0, gaps=[], last=0, count=0, times=[], clocks=[], errors=[], waits=0, videoFrames=0, dropped=0;
function frame(t) {
    if (last && t-last>45) gaps.push(Math.round(t-last));
    last=t; requestAnimationFrame(frame);
}
function error(what) {
    errors.push(String(what));
    document.title = 'Error: '+what;
}
async function track(ms, mime, key, id) {
    const sb = ms.addSourceBuffer(mime);
    for (let n=0; n<parts[key]; n++) {
        const r = await fetch('/'+key+'/'+n+'?'+id);
        if (!r.ok) throw Error('missing segment '+key+'/'+n);
        const data = await r.arrayBuffer();
        if (ms.readyState!=='open') return;
        await new Promise((resolve,reject) => {
            sb.onerror = () => reject('append '+mime+' segment '+n);
            sb.onupdateend = resolve;
            sb.appendBuffer(data);
        });
    }
}
function add() {
    const i=added++, codec=list[i%list.length];
    const section=document.createElement('section'), v=document.createElement('video');
    v.preload='auto'; v.playsInline=v.loop=true;
    v.addEventListener('error',()=>error(codec+' '+v.error.code+' '+v.error.message));
    v.addEventListener('waiting',()=>{ if (active===v) waits++ });
    const ms=new MediaSource();
    v.src=URL.createObjectURL(ms);
    ms.addEventListener('sourceopen', async () => {
        try {
            URL.revokeObjectURL(v.src);
            await Promise.all([track(ms, 'video/mp4; codecs="'+codec+'"', codec, i),
                track(ms, 'audio/mp4; codecs="mp4a.40.2"', 'audio', i)]);
            if (ms.readyState==='open') ms.endOfStream();
        } catch(e) { error(e); }
    },{once:true});
    section.appendChild(v); feed.appendChild(section);
    v.onloadeddata=()=>{if (!count && Array.from(feed.children).every(c=>c.firstChild.readyState>=2)) document.title='Ready'};
}
for(let i=0;i<6;i++) add();
function finish(v) {
    if (v.currentTime < .08) error('clock did not advance at clip '+count);
    clocks.push(v.currentTime);
    const q=v.getVideoPlaybackQuality();
    videoFrames+=q.totalVideoFrames;
    dropped+=q.droppedVideoFrames;
}
function next() {
    const start=performance.now();
    if (active) {
        // A real pause can reset the pipeline's quality counters.
        finish(active);
        active.pause();
        if (!active.paused) { error('pause refused at clip '+count); return; }
        if (count>2) { feed.firstChild.remove(); add(); }
    } else requestAnimationFrame(frame);
    const v=active=feed.children[Math.min(count++,2)].firstChild;
    v.scrollIntoView({behavior:'instant'});
    v.requestVideoFrameCallback(()=>{
        if (active!==v) {error('missed frame');return;}
        times.push(Math.round(performance.now()-start));
        if(!errors.length) document.title='Frame '+count;
    });
    v.play().catch(e=>error(e.name));
}
addEventListener('click',next,{once:true});
addEventListener('wheel',e=>{e.preventDefault();next()}, {passive:false});
</script>"""


def segments(mp4):
    """Split our own ffmpeg output before each moof. Keep the init segment separate."""
    start = pos = 0
    while pos < len(mp4):
        size = int.from_bytes(mp4[pos:pos+4], "big")
        assert 8 <= size <= len(mp4) - pos, (pos, size)
        if mp4[pos+4:pos+8] == b"moof":
            yield mp4[start:pos]
            start = pos
        pos += size
    yield mp4[start:]


def renderer_usage(app):
    # WebKit can start a spare renderer before the one showing the feed.
    # Each limit is per process: check the highest reading for each metric
    # rather than the first PID, and don't add shared pages together.
    samples = []
    for p in app.children(recursive=True):
        try:
            if p.name() == "WebKitWebProcess":
                samples.append((p.num_fds(), p.num_threads(), p.memory_info().rss >> 20))
        except psutil.NoSuchProcess:
            continue
    assert samples, "no live renderer"
    return tuple(map(max, zip(*samples)))


def run(count):
    assert os.environ["PULSE_SOURCE"] == "ichor_test.monitor"
    seat = Seat()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # Inherit a hard limit the renderer cannot raise. Set FEED_NOFILE=0 to
    # measure the normal desktop launcher instead, as a separate comparison.
    if limit := int(os.environ.get("FEED_NOFILE", "1024")):
        resource.setrlimit(resource.RLIMIT_NOFILE, (limit, limit))
    codecs = ["avc1.64001f", "av01.0.05M.08", "av01.0.05M.10"]
    stagger = os.environ.get("STAGGER") == "1"
    fragments = ["-frag_duration", "500000"] if stagger else []
    pages, parts = {}, {}

    def add(key, data):
        chunks = list(segments(data)) if stagger else [data]
        parts[key] = len(chunks)
        if stagger:
            assert len(chunks) >= 4
        mime = "audio/mp4" if key == "audio" else "video/mp4"
        for n, chunk in enumerate(chunks):
            def serve(_, body=chunk, part=n):
                if part:
                    time.sleep(.06 if key == "audio" else .025)
                return 200, {"Content-Type": mime}, body
            pages[f"/{key}/{n}"] = serve

    add("audio", encode("-i", "sine=frequency=220:sample_rate=48000", "-t", "3", "-c:a", "aac", *fragments))
    for codec in codecs:
        data = encode("-i", "testsrc2=size=720x1280:rate=30", "-t", "3", "-c:v", *FORMATS[codec],
                      "-threads", "3", "-g", "30", "-pix_fmt", "yuv420p10le" if codec.endswith(".10") else "yuv420p",
                      *fragments)
        add(codec, data)
    pages["/"] = PAGE.replace("FORMATS", json.dumps(codecs)).replace("PARTS", json.dumps(parts))
    print("Appends per track:", parts, flush=True)
    with site(pages) as (url, _), Ichor(url) as b:
        b.loaded()
        app = psutil.Process(b.process.pid)
        peak = [0, 0, 0]

        def wait(title):
            end = time.monotonic() + 8
            while time.monotonic() < end:
                tab = b.tab
                got = tab["title"]
                if got == title:
                    return
                if got.startswith("Error") or tab["crashed"]:
                    break
                time.sleep(.025)
            if os.getenv("TRACE"):
                print(Path(b.log.name).read_text(errors="replace")[-2600:])
            raise AssertionError((title, got, b.eval("errors"), peak))

        wait("Ready")
        for n in range(1, count + 1):
            if n == 1:
                seat.click(610, 430)
            else:
                seat.wheel(1)
            wait(f"Frame {n}")
            time.sleep(1.25 if stagger and n % 5 == 0 else .32)
            usage = renderer_usage(app)
            peak = list(map(max, peak, usage))
            if os.getenv("TRACE"):
                print(n, usage, flush=True)
        data = b.eval("finish(active); ({times, clocks, gaps, waits, errors, dropped, videoFrames})")
        print("First frame ms (median / p95 / worst):", statistics.median(data["times"]),
              sorted(data["times"])[(count * 95 - 1) // 100], max(data["times"]))
        print("Peak renderer FDs / threads / RSS MiB:", peak)
        print("Audio event order warnings:", Path(b.log.name).read_text(errors="replace").count("Sticky event misordering"))
        print({k: v for k, v in data.items() if k not in ("times", "clocks")})
        assert len(data["times"]) == count and not data["errors"] and data["videoFrames"] > count
        if stagger:
            assert all(t > 1 for t in data["clocks"][4::5]), data["clocks"]
        assert peak[0] < 1000 and peak[1] < 450, peak


if __name__ == "__main__":
    run(int(os.environ.get("CLIPS", "48")))
