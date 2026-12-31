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
const list = FORMATS, feed = document.querySelector('main');
let active, added=0, gaps=[], last=0, count=0, times=[], errors=[], waits=0, videoFrames=0, dropped=0;
function frame(t) {
    if (last && t-last>45) gaps.push(Math.round(t-last));
    last=t; requestAnimationFrame(frame);
}
function error(what) {
    errors.push(String(what));
    document.title = 'Error: '+what;
}
function track(ms, mime, data) {
    return new Promise((resolve,reject) => {
        const sb = ms.addSourceBuffer(mime);
        sb.addEventListener('error',()=>reject('append '+mime),{once:true});
        sb.addEventListener('updateend',resolve,{once:true});
        sb.appendBuffer(data);
    });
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
            const [video,audio]=await Promise.all([codec,'audio'].map(k=>fetch('/'+k+'?'+i).then(r=>r.arrayBuffer())));
            if (ms.readyState!=='open') return;
            await Promise.all([track(ms, 'video/mp4; codecs="'+codec+'"', video),
                track(ms, 'audio/mp4; codecs="mp4a.40.2"', audio)]);
            if (ms.readyState==='open') ms.endOfStream();
        } catch(e) { error(e); }
    },{once:true});
    section.appendChild(v); feed.appendChild(section);
    v.onloadeddata=()=>{if (!count && Array.from(feed.children).every(c=>c.firstChild.readyState>=2)) document.title='Ready'};
}
for(let i=0;i<6;i++) add();
function finish(v) {
    if (v.currentTime < .08) error('clock did not advance at clip '+count);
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


def run(count):
    assert os.environ["PULSE_SOURCE"] == "ichor_test.monitor"
    seat = Seat()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # Inherit a hard limit the renderer cannot raise. Set FEED_NOFILE=0 to
    # measure the normal desktop launcher instead, as a separate comparison.
    if limit := int(os.environ.get("FEED_NOFILE", "1024")):
        resource.setrlimit(resource.RLIMIT_NOFILE, (limit, limit))
    codecs = ["avc1.64001f", "av01.0.05M.08", "av01.0.05M.10"]
    pages = {"/": PAGE.replace("FORMATS", json.dumps(codecs)),
             "/audio": (200, {"Content-Type": "audio/mp4"}, encode("-i", "sine=frequency=220:sample_rate=48000", "-t", "3", "-c:a", "aac"))}
    for codec in codecs:
        data = encode("-i", "testsrc2=size=720x1280:rate=30", "-t", "3", "-c:v", *FORMATS[codec],
                      "-threads", "3", "-g", "30", "-pix_fmt", "yuv420p10le" if codec.endswith(".10") else "yuv420p")
        pages["/" + codec] = (200, {"Content-Type": "video/mp4"}, data)
    with site(pages) as (url, _), Ichor(url) as b:
        b.loaded()
        app = psutil.Process(b.process.pid)
        renderer = next(p for p in app.children(recursive=True) if p.name() == "WebKitWebProcess")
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
            time.sleep(.32)
            usage = [renderer.num_fds(), renderer.num_threads(), renderer.memory_info().rss >> 20]
            peak = list(map(max, peak, usage))
            if os.getenv("TRACE"):
                print(n, usage, flush=True)
        data = b.eval("finish(active); ({times, gaps, waits, errors, dropped, videoFrames})")
        print("First frame ms (median / p95 / worst):", statistics.median(data["times"]),
              sorted(data["times"])[(count * 95 - 1) // 100], max(data["times"]))
        print("Peak renderer FDs / threads / RSS MiB:", peak)
        print("Audio event order warnings:", Path(b.log.name).read_text(errors="replace").count("Sticky event misordering"))
        print({k: v for k, v in data.items() if k != "times"})
        assert len(data["times"]) == count and not data["errors"] and data["videoFrames"] > count
        assert peak[0] < 1000 and peak[1] < 450, peak


if __name__ == "__main__":
    run(int(os.environ.get("CLIPS", "48")))
