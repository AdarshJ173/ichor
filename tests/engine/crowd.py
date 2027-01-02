"""Instagram builds fifteen players at once, jumps in each while it still loads, and throws most of them away a second later.
Every video has to live through that, and the page has to keep answering. Offline, with our own pictures."""
import json
import os
import resource
import subprocess
import sys
import time

import psutil

from reels import make
from fixture import site
from ichor import Ichor, Seat

PAGE = r"""<!doctype html><title>Crowd</title><style>body{margin:0;background:#000;display:grid;grid-template-columns:repeat(8,1fr)}video{width:100%}</style><script>
const parts = PARTS, types = {low: 'video/mp4; codecs="avc1.4d001e"', high: 'video/mp4; codecs="avc1.64001f"', sound: 'audio/mp4; codecs="mp4a.40.5"'};
let errors = [], made = 0, shown = 0, silent = [];
const get = async (key, n) => (await fetch('/' + key + '/' + n + '?' + made)).arrayBuffer();
const done = (sb, data) => new Promise((yes, no) => { sb.onupdateend = yes; sb.onerror = () => no(Error('append')); sb.appendBuffer(data); });
const wait = ms => new Promise(go => setTimeout(go, ms));
function add(n) {
    const id = made++, v = document.createElement('video'), ms = new MediaSource(), kind = n % 3 ? 'high' : 'low';
    v.muted = n !== 0; v.playsInline = true; v.preload = 'auto'; v.born = performance.now();
    v.onerror = () => errors.push('video ' + id + ': ' + v.error.code + ' ' + v.error.message);
    v.requestVideoFrameCallback(() => { v.seen = true; shown++; });
    v.src = URL.createObjectURL(ms);
    ms.addEventListener('sourceopen', async () => {
        try {
            const open = () => ms.readyState === 'open' && v.isConnected;
            const video = ms.addSourceBuffer(types[kind]), sound = ms.addSourceBuffer(types.sound);
            await Promise.all([(async () => { for (let i = 0; i < parts[kind]; i++) { const d = await get(kind, i); if (!open()) return; await done(video, d); if (i === 1 && n % 2) v.currentTime = .1 + n / 30; if (i === 2 && n % 5 === 2) v.currentTime = 0; } })(),
                (async () => { for (let i = 0; i < parts.sound; i++) { const d = await get('sound', i); if (!open()) return; await done(sound, d); } })()]);
            if (open()) ms.endOfStream();
        } catch (e) { if (v.isConnected) errors.push(id + ' ' + e.message); }
    }, {once: true});
    document.body.append(v);
    if (n % 4 === 0) v.play().catch(() => {});
    return v;
}
async function round() {
    const all = Array.from({length: 15}, (_, n) => add(n));
    await wait(ROUND);
    for (const v of all.slice(5)) { v.pause(); v.removeAttribute('src'); v.load(); v.remove(); }
    await wait(1200);
    for (const v of all.slice(0, 5)) { if (!v.seen) silent.push(v.readyState + ' at ' + v.currentTime.toFixed(1)); v.remove(); }
}
addEventListener('click', async () => { for (let n = 0; n < ROUNDS; n++) { await round(); document.title = 'Round ' + (n + 1); } document.title = 'Done'; }, {once: true});
</script>"""


def stacks(pid):
    """Only a program above the page may look into it. This process starts Ichor from a child, so it may."""
    look = os.environ["STACKS"]
    os.execvp(*(("eu-stack", ["eu-stack", "-p", str(pid)]) if look == "1" else ("gdb", ["gdb", "-q", "-batch", "-nx", "-iex", "set debuginfod enabled off", "-iex", "set sysroot /", "-p", str(pid), "-x", look])))


def run(rounds, answer):
    assert os.environ["PULSE_SOURCE"] == "ichor_test.monitor"
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # A desktop starts programs with this.
    resource.setrlimit(resource.RLIMIT_NOFILE, (1024, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))
    seat, made = Seat(), make()
    pages = {f"/{key}/{n}": (lambda _, data=data: (time.sleep(.02), (200, {"Content-Type": "video/mp4"}, data))[1]) for key, all_ in made.items() for n, data in enumerate(all_)}
    pages["/"] = PAGE.replace("PARTS", json.dumps({k: len(v) for k, v in made.items()})).replace("ROUNDS", str(rounds)).replace("ROUND", os.environ.get("ROUND", "900"))
    with site(pages) as (url, _), Ichor(url, log=os.environ.get("ENGINE_LOG")) as b:
        b.loaded()
        b.wire.settimeout(6)
        seat.click(900, 700)
        end, slow = time.monotonic() + rounds * 4 + 10, 0
        while b.tab["title"] != "Done":
            assert time.monotonic() < end and not b.tab["crashed"], b.tab["title"]
            t = time.monotonic()
            try:
                b.eval("1")
            except (OSError, ValueError):
                page = max((p for p in psutil.Process(b.process.pid).children(recursive=True) if p.name() == "WebKitWebProcess"), key=lambda p: p.memory_info().rss)
                print("FROZEN in", b.process.pid, "page", page.pid, flush=True)
                if answer:
                    os.write(answer, str(page.pid).encode())
                    time.sleep(70)
                raise SystemExit(1)
            slow = max(slow, time.monotonic() - t)
            time.sleep(.05)
        renderers = [p for p in psutil.Process(b.process.pid).children(recursive=True) if p.name() == "WebKitWebProcess"]
        assert renderers
        for page in renderers:
            soft, hard = page.rlimit(resource.RLIMIT_NOFILE)
            target = 4096 if hard == resource.RLIM_INFINITY else min(4096, hard)
            assert soft == resource.RLIM_INFINITY or soft >= target, (soft, hard)
        data = json.loads(b.eval("JSON.stringify({errors, made, shown, silent})"))
        print("slowest answer", round(slow * 1000), "ms,", data["made"], "videos,", len(data["errors"]), "died,", len(data["silent"]), "never showed a picture", data["errors"][:3], data["silent"][:3])
        assert not data["errors"] and not data["silent"] and slow < 2, data


if __name__ == "__main__":
    rounds = int(os.environ.get("ROUNDS", "8"))
    if "STACKS" not in os.environ:
        run(rounds, None)
    else:
        ear, mouth = os.pipe()
        child = os.fork()
        if not child:
            os.close(ear)
            run(rounds, mouth)
            sys.exit(0)
        os.close(mouth)
        if pid := os.read(ear, 32):
            stacks(int(pid))
        sys.exit(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]))
