"""Ask WebKit what it supports, then actually play those codecs, including
fragmented media with independent audio and video SourceBuffers. Offline only."""
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, "tests/ui")
from fixture import site
from ichor import Ichor, Seat

MOV = ["-movflags", "+frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", "pipe:1"]
FORMATS = {
    "avc1.64001f": ["libx264", "-preset", "veryfast", "-profile:v", "high", "-level:v", "3.1"],
    "av01.0.05M.08": ["libaom-av1", "-cpu-used", "8", "-row-mt", "1", "-lag-in-frames", "0"],
    "av01.0.05M.10": ["libaom-av1", "-cpu-used", "8", "-row-mt", "1", "-lag-in-frames", "0"],
    "vp09.00.31.08": ["libvpx-vp9", "-deadline", "realtime", "-cpu-used", "6"],
    "hvc1.1.6.L93.B0": ["libx265", "-preset", "ultrafast", "-tag:v", "hvc1", "-x265-params", "pools=2:frame-threads=1:log-level=error"],
}
PAGE = r"""<!doctype html><title>Formats</title>
<style>body{margin:0}video{height:95vh}</style><body>
<script>
const list = FORMATS, results = [];
function once(target, name) {
    return new Promise(resolve => target.addEventListener(name, resolve, {once:true}));
}
function append(source, type, data) {
    const sb = source.addSourceBuffer(type);
    const done = new Promise((resolve, reject) => {
        sb.addEventListener('updateend', resolve, {once:true});
        sb.addEventListener('error', () => reject(Error('append '+type)), {once:true});
    });
    sb.appendBuffer(data);
    return done;
}
async function check(codec, split) {
    const mime = 'video/mp4; codecs="' + codec + '"';
    const v = document.createElement('video');
    const row = {codec, split, offered:split ? MediaSource.isTypeSupported(mime) : !!v.canPlayType(mime)};
    results.push(row);
    if (!row.offered) return;
    document.body.append(v);
    v.muted = v.playsInline = true;
    const start = performance.now();
    async function begin() {
        if (split) {
            const source = new MediaSource();
            const opened = once(source,'sourceopen');
            v.src = URL.createObjectURL(source);
            await opened;
            URL.revokeObjectURL(v.src);
            const data = await Promise.all([codec, 'audio'].map(path => fetch('/'+path).then(r=>r.arrayBuffer())));
            await Promise.all([append(source, mime, data[0]), append(source, 'audio/mp4; codecs="mp4a.40.2"', data[1])]);
            source.endOfStream();
        } else v.src = '/' + codec;
        await v.play();
        await new Promise(resolve => v.requestVideoFrameCallback(resolve));
        row.first = Math.round(performance.now()-start);
        await new Promise(resolve => setTimeout(resolve, 750));
        const q = v.getVideoPlaybackQuality();
        row.frames = q.totalVideoFrames;
        row.drops = q.droppedVideoFrames;
        row.time = v.currentTime;
    }
    const stopped = once(v,'error').then(()=>{throw Error('MediaError '+v.error?.code+' '+v.error?.message)});
    let timer;
    const timeout = new Promise((_,reject) => { timer = setTimeout(()=>reject(Error('timeout, ready '+v.readyState)),5000); });
    try { await Promise.race([begin(), stopped, timeout]); }
    catch (e) { row.error = String(e); }
    clearTimeout(timer);
    v.pause();
    v.removeAttribute('src');
    v.load();
    v.remove();
}
async function play() {
    for (const name of list) for (const split of [true, false]) await check(name, split);
    document.title='Complete';
}
addEventListener('click', play, {once:true});
</script>"""


def encode(*args):
    return subprocess.check_output(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", *args, *MOV])


def main():
    assert os.environ["PULSE_SOURCE"] == "ichor_test.monitor"
    seat = Seat()
    pages = {"/": PAGE.replace("FORMATS", json.dumps(list(FORMATS))),
             "/audio": (200, {"Content-Type": "audio/mp4"}, encode("-i", "sine=frequency=220:sample_rate=44100", "-t", "2", "-c:a", "aac"))}
    for codec, args in FORMATS.items():
        fmt = "yuv420p10le" if codec.endswith(".10") else "yuv420p"
        data = encode("-i", "testsrc2=size=360x640:rate=30", "-t", "2", "-c:v", *args,
                      "-threads", "3", "-g", "30", "-pix_fmt", fmt)
        pages["/" + codec] = (200, {"Content-Type": "video/mp4", "Accept-Ranges": "none"}, data)
    with site(pages) as (url, _), Ichor(url) as b:
        b.loaded()
        seat.click(620, 390)
        b.until("every format", lambda s: s["tabs"][s["active"]]["title"] == "Complete", 65)
        results = b.eval("results")
        for row in results:
            print(row, flush=True)
        warnings = Path(b.log.name).read_text(errors="replace").splitlines()
        print("audio event order warnings", sum("Sticky event misordering" in line for line in warnings))
        assert len(results) == len(FORMATS) * 2
        assert all(r["offered"] for r in results if r["codec"].startswith("avc1")), "H.264 unavailable"
        assert all(not r["offered"] or (not r.get("error") and r["time"] > .25
                   and r["frames"] > r["drops"]) for r in results), results


if __name__ == "__main__":
    main()
