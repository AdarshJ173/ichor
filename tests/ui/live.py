"""Streams in small pieces (HLS), as live television sends them: handed to a video directly, without a player of the
page's own. Also live ones, encrypted ones, many changes in a row, and lists that point at files of this computer."""
import pathlib
import subprocess
import tempfile
import time

from fixture import site
from ichor import Ichor, Seat

KINDS = {".m3u8": "application/vnd.apple.mpegurl", ".ts": "video/mp2t", ".m4s": "video/iso.segment", ".mp4": "video/mp4", ".key": "application/octet-stream"}
PAGE = """<title>Television</title><body style="margin:0"><video id=v muted autoplay width=640 height=360></video><script>
const show = async (address, wait = 9000) => { v.src = address; v.play().catch(() => 0); const end = performance.now() + wait;
  // A live one begins in the middle: its clock says nothing before there is a picture.
  while (performance.now() < end && !v.error && (v.currentTime < .6 || !v.videoWidth)) await new Promise(go => setTimeout(go, 40));
  return [v.error ? 'error ' + v.error.code : v.currentTime >= .6 ? 'plays' : 'nothing', v.videoWidth].join(' ') };
const run = (name, job) => { window[name] = 'busy'; job().then(said => window[name] = said, e => window[name] = String(e)); return 1 };
</script>"""


def make(place):
    """Twelve seconds of a test picture with a tone, in pieces of one second."""
    film = ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=12", "-f", "lavfi", "-i",
            "sine=frequency=330:duration=12", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "25", "-c:a", "aac", "-f", "hls", "-hls_time", "1", "-hls_list_size", "0"]
    (place / "the.key").write_bytes(bytes(range(16)))
    (place / "key.info").write_text(f"the.key\n{place}/the.key\n")
    jobs = [subprocess.Popen([*film, *more, place / f"{name}.m3u8"], cwd=place) for name, more in {
        "ts": ["-hls_segment_filename", "ts%d.ts"],
        "parts": ["-hls_segment_type", "fmp4", "-hls_fmp4_init_filename", "first.mp4", "-hls_segment_filename", "parts%d.m4s"],
        "locked": ["-hls_key_info_file", "key.info", "-hls_segment_filename", "locked%d.ts"]}.items()]
    assert not any([job.wait(60) for job in jobs])


with tempfile.TemporaryDirectory(prefix="ichor-live-") as folder:
    place = pathlib.Path(folder)
    make(place)
    pages = {"/": PAGE, "/other": "<title>Other</title>quiet"}
    for file in place.iterdir():
        if file.suffix in KINDS:
            pages["/" + file.name] = (200, {"Content-Type": KINDS[file.suffix], "Access-Control-Allow-Origin": "*"}, file.read_bytes())
    pages["/all.m3u8"] = (200, {"Content-Type": KINDS[".m3u8"]}, "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=640x360\nts.m3u8\n")
    begun = time.monotonic()

    def live(_):
        """Goes on for as long as somebody watches, four pieces at a time."""
        at = int(time.monotonic() - begun)
        return 200, {"Content-Type": KINDS[".m3u8"]}, "\n".join(["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-TARGETDURATION:1", f"#EXT-X-MEDIA-SEQUENCE:{at}",
            *(line for n in range(at, at + 5) for line in ((["#EXT-X-DISCONTINUITY"] if n % 12 == 0 else []) + ["#EXTINF:1.0,", f"ts{n % 12}.ts"])), ""])
    pages["/live.m3u8"] = live

    def late(piece, wait):
        return lambda _: time.sleep(wait) or pages[piece]
    pages["/late.m3u8"] = late("/ts.m3u8", 2.5)
    pages["/slow.m3u8"] = (200, {"Content-Type": KINDS[".m3u8"]}, pages["/ts.m3u8"][2].decode().replace("ts", "slow"))
    for n in range(12):
        pages[f"/slow{n}.ts"] = late(f"/ts{n}.ts", 2.5 if n else 0)
    pages["/files.m3u8"] = lambda _: (200, {"Content-Type": KINDS[".m3u8"]}, "#EXTM3U\n#EXT-X-TARGETDURATION:1\n" + "".join(
        f"#EXTINF:1.0,\nfile://{place}/ts{n}.ts\n" for n in range(6)) + "#EXT-X-ENDLIST\n")

    Seat()
    with site(pages, host="127.0.0.2") as (url, asked), Ichor(url + "/") as b:
        b.loaded()

        def run(job, seconds=12):
            b.eval(f"run('said', async () => {job})")
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                if (said := b.eval("window.said")) != "busy":
                    return said
                time.sleep(.05)
            raise AssertionError(f"{job}: no answer")

        # A page with a player of its own asks first. It should keep its player.
        assert b.eval("v.canPlayType('application/vnd.apple.mpegurl') + v.canPlayType('application/x-mpegurl')") == ""
        for name in ("ts", "all", "parts", "locked", "live"):
            begin = time.monotonic()
            said = run(f"show('/{name}.m3u8')")
            print(f"{name}: {said}, {time.monotonic() - begin:.1f} s", flush=True)
            assert said == "plays 640", (name, said)
        # To another place, and on from there.
        assert run("show('/ts.m3u8')") == "plays 640"
        at = run("(v.currentTime = 7, new Promise(go => setTimeout(() => go(v.currentTime), 2500)))")
        print("after a jump to 7:", at, flush=True)
        assert 7.3 < at < 12, at
        # A web page's list can't bring in files of this computer.
        said = run("show('/files.m3u8', 3000)")
        print("files of this computer:", said, flush=True)
        assert not said.startswith("plays"), said
        # Many changes in a row, each while the one before still loads or plays.
        for n in range(24):
            b.eval(f"(v.src = '/{('ts', 'live', 'parts', 'all')[n % 4]}.m3u8?{n}', v.play().catch(() => 0), 1)")
            time.sleep((.02, .15, .5, .9)[n * 7 % 4])
        said = run("show('/ts.m3u8')")
        print("after 24 changes:", said, flush=True)
        assert said == "plays 640", said
        # Away from one whose next piece, or whose list, is still on its way: the page doesn't stand still meanwhile.
        for name in ("slow", "late", "slow", "late"):
            b.eval(f"(v.src = '/{name}.m3u8', v.play().catch(() => 0), 1)")
            time.sleep(1.2)
            begin = time.monotonic()
            b.eval("(v.src = '/ts.m3u8', v.play().catch(() => 0), 1)")
            b.eval("1")
            took = time.monotonic() - begin
            print(f"away from {name}: {took * 1000:.0f} ms", flush=True)
            assert took < .5, (name, took)
        # Gone with its page: nobody asks for more pieces.
        b.eval(f"(v.src = '/live.m3u8', setTimeout(() => location = '{url}/other', 900), 1)")
        b.until("on the other page", lambda s: s["tabs"][0]["title"] == "Other", 8)
        time.sleep(1)
        before = len(asked)
        time.sleep(2.5)
        assert len(asked) == before, asked[before:]
        assert not b.state["tabs"][0]["crashed"]
print("Streams in pieces play when a page hands one over, and stop with it")
