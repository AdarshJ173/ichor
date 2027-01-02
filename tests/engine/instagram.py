"""Test HE-AAC and reordered H.264 at time zero on a sealed Instagram origin and a lookalike.

Run through tools/headless.sh tools/test-sound.sh tests/engine/https.sh --instagram.
Only our own pictures and sound, served on the loopback interface.
"""
import os
from pathlib import Path
import re
import ssl
import struct

from reels import make
from fixture import sealed, site
from ichor import Ichor, Seat

HOSTS = ("www.instagram.com", "www.instagram.com.invalid")
PAGE = """<!doctype html><title>Start</title>
<video playsinline style="height:85vh"></video><script>
const v = document.querySelector("video"), ms = new MediaSource();
let jumps = 0, first, beforeVideo, shown = 0, error;
const fail = e => { error = String(e); document.title = "Error" };
const append = async (buffer, path) => {
    const data = await (await fetch("/" + path)).arrayBuffer();
    return new Promise((resolve, reject) => {
        buffer.onupdateend = resolve;
        buffer.onerror = reject;
        buffer.appendBuffer(data);
    });
};
v.onseeking = () => jumps++;
v.onerror = () => fail(v.error.code);
v.requestVideoFrameCallback(() => shown++);
ms.addEventListener("sourceopen", async () => {
    URL.revokeObjectURL(v.src);
    try {
        const video = ms.addSourceBuffer('video/mp4; codecs="avc1.64001f"');
        const audio = ms.addSourceBuffer('audio/mp4; codecs="mp4a.40.5"');
        ms.duration = 8;
        await Promise.all([append(video, "init"), append(audio, "audio")]);
        if (!v.readyState) await new Promise(go => v.addEventListener("loadedmetadata", go, {once:true}));
        if (location.search) audio.timestampOffset = .25;
        await append(audio, "tone");
        first = audio.buffered.start(0);
        // A discarded AAC packet is not a dropped picture. No pictures have arrived.
        const q = v.getVideoPlaybackQuality();
        beforeVideo = [q.totalVideoFrames, q.droppedVideoFrames];
        // This is the player's start-up correction, before the video arrives.
        if (first > 0) v.currentTime = first + .05;
        // Keep one source buffer while the player switches quality in both directions.
        for (const piece of ["picture", "lowInit", "low", "init", "high"])
            await append(video, piece);
        ms.endOfStream();
        document.title = "Ready";
    } catch(e) { fail(e) }
}, {once:true});
v.src = URL.createObjectURL(ms);
addEventListener("click", () => v.play().catch(fail), {once:true});
</script>"""


def edit_list(init, rate=44100, trim=5058):
    # FFmpeg's empty moov has one track and no edit list. For audio, start
    # inside the third 2,048-sample packet. For video, allow two frames of
    # decode lead, so presentation starts at zero but decoding starts before.
    assert b"edts" not in init
    assert struct.unpack_from(">I", init, init.index(b"mdhd") + 16)[0] == rate
    edit = struct.pack(">I4sI4sIIIIHH", 36, b"edts", 28, b"elst", 0, 1, 0, trim, 1, 0)
    result = bytearray(init)
    for box in (b"moov", b"trak"):
        at = init.index(box) - 4
        size = struct.unpack_from(">I", init, at)[0]
        struct.pack_into(">I", result, at, size + len(edit))
    pos = init.index(b"mdia") - 4
    result[pos:pos] = edit
    return bytes(result)


def play(address, seat, check_frames=False):
    with Ichor(address) as b:
        b.loaded()
        b.until("audio and video", lambda s: s["tabs"][s["active"]]["title"] in ("Ready", "Error"))
        assert not b.eval("error || ''"), b.eval("error")
        if "?offset" in address:
            return b.eval("first")
        seat.click(620, 410)
        b.until("moving", lambda _: b.eval("!!error || (shown && v.currentTime > .7)"))
        assert not b.eval("error || ''"), b.eval("error")
        start, jumps, width, before = b.eval("[first, jumps, v.videoWidth, beforeVideo]")
        if check_frames:
            # Count actual sink timestamps. Frame callbacks may coalesce and
            # the dropped-frame counter cannot detect duplicate timestamps.
            log = Path(b.log.name).read_text(errors="replace")
            first = [int(ns) / 1e6 for ns in re.findall(r"new-sample with PTS=0:00:00\.(\d{9})", log)[:6]]
            print("First six pictures at the sink (ms):", first, flush=True)
            assert len(first) == 6 and all(abs(t - i * 1000 / 24) < 1 for i, t in enumerate(first)), first
        # Seeking across both resolution boundaries must still produce pictures.
        for turn, (at, expected) in enumerate(((2.75, 360), (4.75, 720)), 1):
            b.eval(f"v.currentTime = {at}")
            b.until("real seek", lambda _: b.eval(f"jumps >= {jumps + turn} && !v.seeking && v.currentTime > {at + .1}"))
            assert b.eval("v.videoWidth") == expected, (at, b.eval("v.videoWidth"))
        assert width == 720 and not b.eval("error || ''")
        return start, jumps, before


if __name__ == "__main__":
    assert os.environ.get("PULSE_SOURCE") == "ichor_test.monitor"
    sealed(*HOSTS, to="127.0.0.1")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    d = Path(os.environ["ICHOR_ROOT"]) / "tls"
    tls.load_cert_chain(d / "cert", d / "key")
    seat, clips = Seat(), make()
    sound, high, low = clips["sound"], clips["high"], clips["low"]
    data = {"audio": edit_list(sound[0]), "tone": b"".join(sound[1:]),
            "init": edit_list(high[0], 12288, 1024), "picture": high[1],
            "lowInit": edit_list(low[0], 12288, 1024), "low": low[2], "high": b"".join(high[3:])}
    pages = {"/" + key: (200, {"Content-Type": "application/octet-stream"}, chunk) for key, chunk in data.items()}
    pages["/"] = PAGE
    os.environ.update(GST_DEBUG_NO_COLOR="1", GST_DEBUG="2,webkitvideosinkcommon:7")
    with site(pages, tls=tls) as (origin, _):
        ig, other = [origin.replace("127.0.0.1", host) for host in HOSTS]
        control = play(other, seat)
        target = play(ig, seat, check_frames=True)
        offset = play(ig + "/?offset", seat)
        print("Audio start, jumps and counts before any video (other, Instagram); explicit offset:", control, target, offset)
        assert .022 < control[0] < .027 and control[1] == 1, control
        assert offset > .1, offset
        assert target == (0, 0, [0, 0]), target
