"""Test the HE-AAC edit at time zero on a sealed Instagram origin and a lookalike.

Run through tools/headless.sh tools/test-sound.sh tests/engine/https.sh --instagram.
Only our own pictures and sound, served on the loopback interface.
"""
import os
from pathlib import Path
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
        await append(video, "picture");
        ms.endOfStream();
        document.title = "Ready";
    } catch(e) { fail(e) }
}, {once:true});
v.src = URL.createObjectURL(ms);
addEventListener("click", () => v.play().catch(fail), {once:true});
</script>"""


def edit_list(init):
    # FFmpeg's empty moov has one audio track, 44,100 ticks/s, no edit list.
    # Start 5,058 samples into this track, inside its third 2,048-sample packet.
    assert b"edts" not in init
    assert struct.unpack_from(">I", init, init.index(b"mdhd") + 16)[0] == 44100
    edit = struct.pack(">I4sI4sIIIIHH", 36, b"edts", 28, b"elst", 0, 1, 0, 5058, 1, 0)
    result = bytearray(init)
    for box in (b"moov", b"trak"):
        at = init.index(box) - 4
        size = struct.unpack_from(">I", init, at)[0]
        struct.pack_into(">I", result, at, size + len(edit))
    pos = init.index(b"mdia") - 4
    result[pos:pos] = edit
    return bytes(result)


def play(address, seat):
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
        # A normal seek must still work.
        b.eval("v.currentTime = 2.75")
        b.until("real seek", lambda _: b.eval(f"jumps > {jumps} && !v.seeking && v.currentTime > 2.85"))
        assert width == 720 and not b.eval("error || ''")
        return start, jumps, before


if __name__ == "__main__":
    assert os.environ.get("PULSE_SOURCE") == "ichor_test.monitor"
    sealed(*HOSTS, to="127.0.0.1")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    d = Path(os.environ["ICHOR_ROOT"]) / "tls"
    tls.load_cert_chain(d / "cert", d / "key")
    seat, clips = Seat(), make()
    sound, high = clips["sound"], clips["high"]
    data = {"audio": edit_list(sound[0]), "tone": b"".join(sound[1:]),
            "init": high[0], "picture": b"".join(high[1:])}
    pages = {"/" + key: (200, {"Content-Type": "application/octet-stream"}, chunk) for key, chunk in data.items()}
    pages["/"] = PAGE
    with site(pages, tls=tls) as (origin, _):
        ig, other = [origin.replace("127.0.0.1", host) for host in HOSTS]
        control = play(other, seat)
        target = play(ig, seat)
        offset = play(ig + "/?offset", seat)
        print("Audio start, jumps and counts before any video (other, Instagram); explicit offset:", control, target, offset)
        assert .022 < control[0] < .027 and control[1] == 1, control
        assert offset > .1, offset
        assert target == (0, 0, [0, 0]), target
