"""Ads stay hidden by their names, on a page that grows without end and on one that sets its own style sheets."""
from pathlib import Path
import re
import time

from fixture import site
from ichor import Ichor

LIST = Path(__file__).resolve().parents[2] / "build/lists/easylist.txt"
SCRIPT = """
const named = name => { const d = document.createElement('div'); d.className = name; d.textContent = 'ad'; return d };
const shows = el => getComputedStyle(el).display;
const mine = () => { const s = new CSSStyleSheet(); s.replaceSync('p { color: red }'); document.adoptedStyleSheets = [s] };
const room = document.getElementById('room');
// Ends with how many milliseconds the element took to go away, or -1.
const gone = async el => { const t = performance.now(); while (performance.now() - t < 4000) { if (shows(el) === 'none') return Math.round(performance.now() - t); await new Promise(r => setTimeout(r, 20)) } return -1 };
window.grow = async name => {
    for (let i = 0; i < 40; i++) {
        const some = document.createDocumentFragment();
        for (let k = 0; k < 1000; k++) some.append(named('n' + Math.random().toString(36).slice(2)));
        room.append(some);
        await new Promise(r => setTimeout(r, 5));
    }
    const last = named(name);
    room.append(last);
    window.grew = await gone(last);
};
window.reset = () => { mine(); room.append(document.createElement('p')); requestAnimationFrame(() => { window.after = shows(document.querySelector('.first')) }) };
"""


if __name__ == "__main__":
    # The lists leave local addresses alone, so the page needs another name.
    names = re.findall(r"^##\.(ad-[a-z]+-[a-z]+)$", LIST.read_text(), re.M)
    early, late = names[0], names[-1]
    page = f"<title>long</title><div class='{early} first'>ad</div><div id=room></div><script>{SCRIPT}</script>"
    with site({"/": page}) as (url, _), Ichor(url.replace("127.0.0.1", "news.localhost") + "/") as b:
        b.loaded()
        b.until("the first ad is gone", lambda _: b.eval("getComputedStyle(document.querySelector('.first')).display") == "none")
        b.eval("(reset(), 1)")
        b.until("a frame later", lambda _: b.eval("window.after ?? ''"))
        assert b.eval("window.after") == "none", "the page's own style sheets brought the ad back"
        b.eval(f"(grow('{late}'), 1)")
        b.until("the page has grown", lambda _: b.eval("window.grew ?? 'no'") != "no", 30)
        took = b.eval("window.grew")
        assert 0 <= took < 2000, took
        # What is no ad stays.
        assert b.eval("getComputedStyle(document.querySelector('#room div')).display") == "block"
    print(f"Ads hidden after 40,000 new elements within {took} ms, and after the page set its own style sheets")
