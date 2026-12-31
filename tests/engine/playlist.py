"""A feed advances by wheel, not a fresh play click for every player. No
driver eval until the end: WebKit can count an injected script as input."""
import os
import time

from streams import video

from fixture import site
from ichor import Ichor, Seat

PAGE = """<!doctype html><title>Loading</title>
<style>body{margin:0;height:600vh}video{height:95vh;position:fixed;left:20vw;top:0}</style>
<script>
const results = [], players = [];
let at = -1;
function add() {
    const v = document.createElement('video');
    v.playsInline = true;
    v.preload = 'auto';
    v.src = '/test.mp4?' + players.length;
    v.onerror = () => document.title = 'media error ' + v.error.code;
    players.push(v);
    return v;
}
async function start(label) {
    if (at >= 0) {
        const old = players[at];
        old.pause();
        if (!old.paused) { document.title = label + ':pause refused'; return; }
        old.remove();
    }
    const v = players[++at] || add();
    document.body.append(v);
    const result = {label, ready:v.readyState, active:navigator.userActivation.isActive};
    results.push(result);
    try {
        await v.play();
        v.requestVideoFrameCallback(() => {
            if (v !== players[at]) return;
            result.outcome = 'playing';
            document.title = label + ':playing';
        });
    } catch (e) {
        result.outcome = e.name;
        document.title = label + ':' + e.name;
    }
}
addEventListener('load', () => {
    for (let i=0; i<3; i++) add();
    setTimeout(() => start('auto'), 1600);
});
addEventListener('click', () => start('click'));
addEventListener('wheel', () => {
    if (at < 3) { start(at === 1 ? 'scroll' : 'handoff'); return; }
    // No explicit pause this time. WebKit must still stop the removed video.
    const last = players[at];
    last.onpause = () => document.title = 'removed:paused';
    last.remove();
    setTimeout(() => { if (!last.paused) document.title = 'removed:still playing'; }, 800);
}, {passive:true});
// The click in the top page should not grant an iframe or a background page
// permission to make sound. Neither check needs to read anything cross-origin.
addEventListener('message', e => {
    if (e.source === document.querySelector('iframe')?.contentWindow) document.title = 'frame:' + e.data;
});
addEventListener('keydown', e => {
    if (e.key !== 'f') return;
    const f = document.createElement('iframe');
    f.src = '/inside';
    document.body.appendChild(f);
});
addEventListener('visibilitychange', async () => {
    if (at < 2 || !document.hidden) return;
    const v = add();
    document.body.append(v);
    try { await v.play(); document.title = 'background:playing'; }
    catch (e) { document.title = 'background:' + e.name; }
});
</script><body></body>"""

INSIDE = """<!doctype html><video src="/test.mp4?frame" playsinline></video><script>
setTimeout(async () => {
    try { await document.querySelector('video').play(); parent.postMessage('playing', '*'); }
    catch (e) { parent.postMessage(e.name, '*'); }
}, 1800);
</script>"""


def run(seat, url):
    with Ichor(url) as b:
        b.loaded()

        def outcome(label):
            s = b.until(label, lambda s: s["tabs"][s["active"]]["title"].startswith((label + ":", "media error")))
            title = s["tabs"][s["active"]]["title"]
            print(title, flush=True)
            return title.split(":")[-1]

        before = outcome("auto")
        seat.click(610, 430)
        clicked = outcome("click")
        # Longer than the temporary activation. The next element already existed before the click.
        time.sleep(2)
        seat.wheel(1)
        scrolled = outcome("scroll")
        assert before == "NotAllowedError", "a new page must not start audio by itself"
        assert clicked == scrolled == "playing"
        time.sleep(2)
        seat.wheel(1)
        assert outcome("handoff") == "playing"
        time.sleep(2)
        seat.wheel(1)
        assert outcome("removed") == "paused"
        seat.press("f")
        assert outcome("frame") == "NotAllowedError"
        stats = b.eval("results")
        print(stats, flush=True)
        assert not stats[-1]["active"], "did not test expiration"
        time.sleep(1.7)
        b.ask("open about:blank")
        b.until("no background grant", lambda s: any(t["title"] == "background:NotAllowedError" for t in s["tabs"]))
        seat.press("ctrl+w")
        b.until("feed in front", lambda s: s["tabs"][s["active"]]["url"].endswith("/"))
        seat.press("ctrl+r")
        assert outcome("auto") == "NotAllowedError", "the grant leaked to a new document"


if __name__ == "__main__":
    assert os.environ["PULSE_SOURCE"] == "ichor_test.monitor"
    seat = Seat()
    with site({"/": PAGE, "/inside": INSIDE, "/test.mp4": (200, {"Content-Type": "video/mp4"}, video())}) as (url, _):
        run(seat, url)
