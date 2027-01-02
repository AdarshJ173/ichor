// The colour along the upper edge of the page. The bar above it takes the same one, so the window and the page look like
// one thing. It only reads what is drawn there, and a page nobody sees isn't asked.
(() => {
    const port = globalThis.webkit?.messageHandlers?.top;
    if (!port) return;
    let last, brush;
    // Any way to write a colour, as red, green, blue and how much of it.
    const parts = css => {
        const m = /^rgba?\(([\d.]+), ([\d.]+), ([\d.]+)(?:, ([\d.]+))?\)$/.exec(css);
        if (m) return [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]];
        brush ??= new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true });
        if (!brush) return null;
        brush.clearRect(0, 0, 1, 1);
        brush.fillStyle = css;
        brush.fillRect(0, 0, 1, 1);
        const [r, g, b, a] = brush.getImageData(0, 0, 1, 1).data;
        return [r, g, b, a / 255];
    };
    // What a page without a background stands on.
    const ground = () => {
        const wants = getComputedStyle(document.documentElement).colorScheme;
        const dark = /dark/.test(wants) && (!/light/.test(wants) || matchMedia('(prefers-color-scheme: dark)').matches);
        return dark ? [30, 30, 30] : [255, 255, 255];
    };
    // Nothing for a place with a picture: no one colour goes with that.
    const at = x => {
        const over = [];
        for (let el = document.elementFromPoint(x, 1) ?? document.documentElement; el; el = el.parentElement ?? el.getRootNode().host) {
            const style = getComputedStyle(el);
            if (/^(img|video|canvas|iframe|picture)$/.test(el.localName) || style.backgroundImage !== 'none') return null;
            const c = parts(style.backgroundColor);
            if (!c) return null;
            if (c[3] > 0) over.push(c);
            if (c[3] >= 1) break;
        }
        // The colour of the body fills the window, also where the body itself does not reach.
        if (!over.some(c => c[3] >= 1) && document.body) {
            const c = parts(getComputedStyle(document.body).backgroundColor);
            if (c?.[3] >= 1) over.push(c);
        }
        return over.reduceRight((under, c) => under.map((v, i) => v + (c[i] - v) * c[3]), ground()).map(Math.round);
    };
    const look = () => {
        if (document.hidden || !document.documentElement) return;
        const seen = [0.04, 0.5, 0.96].map(part => at(innerWidth * part)?.join());
        // Two of the three decide. A page with a column of its own at the side still has one colour for the rest.
        const most = seen.find((c, i) => c && seen.indexOf(c) !== i);
        const now = most ? most.split(',').reduce((sum, v) => sum * 256 + +v, 0) : -1;
        if (now !== last) port.postMessage(last = now);
    };
    let waits = 0;
    const soon = (ms = 60) => { clearTimeout(waits); waits = setTimeout(() => requestAnimationFrame(look), ms); };
    addEventListener('DOMContentLoaded', () => {
        look();
        // A switch between light and dark is nearly always a word on one of these two.
        const watch = new MutationObserver(() => soon());
        for (const el of [document.documentElement, document.body]) if (el) watch.observe(el, { attributes: true });
    });
    addEventListener('load', () => { look(); setTimeout(look, 900); });
    addEventListener('pageshow', e => { if (e.persisted) { last = undefined; look(); } });
    addEventListener('visibilitychange', () => soon(0));
    addEventListener('scrollend', () => soon(), { passive: true, capture: true });
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => soon());
    globalThis.ichorTop = () => soon(250);
})();
