// The video somebody was watching goes on in the corner when they leave its tab. The page keeps its size and never notices:
// the video is only lifted over it, into the top left corner, and that is the part the card shows. See corner.h.
// It runs in a world the page can't see, in the page and in its frames. They pass the wish on with a word no page knows.
(() => {
    const port = globalThis.webkit?.messageHandlers?.corner, secret = '@SECRET@', framed = window !== top;
    if (!port) return;
    const sheet = new CSSStyleSheet();
    let lifted = null, kind = '', wire = null, watch = 0, zoom = 1, wide = 0, over = 0, clock = 0;

    // Players like to sit in rooms of their own, which a search from outside doesn't enter.
    function* rooms(room) {
        yield room;
        for (const el of room.querySelectorAll('*')) if (el.shadowRoot) yield* rooms(el.shadowRoot);
    }
    const all = what => { const found = [...document.querySelectorAll(what)]; return found.length ? found : [...rooms(document)].flatMap(r => [...r.querySelectorAll(what)]); };
    const largest = list => list.sort((a, b) => b.offsetWidth * b.offsetHeight - a.offsetWidth * a.offsetHeight)[0];
    // Sound is what makes it something to watch. A jingle is not.
    const watched = v => !v.paused && !v.ended && !v.muted && v.volume > 0 && v.videoWidth > 0 && !(v.duration < 10);

    const tell = what => wire ? wire.postMessage(what) : port.postMessage(what);
    const paused = () => lifted?.localName === 'video' ? lifted.paused : false;

    // As large as it may get without changing its shape. In a frame it fills the frame.
    function shape(w, h) {
        const most = wide / zoom, by = most / Math.max(w, h);
        const box = framed ? ['100vw', '100vh'] : [Math.round(w * by) + 'px', Math.round(h * by) + 'px'];
        sheet.replaceSync(`:is(video, iframe):popover-open { all: revert !important; display: block !important; position: fixed !important; inset: 0 auto auto 0 !important;
            width: ${box[0]} !important; height: ${box[1]} !important; min-width: 0 !important; min-height: 0 !important; max-width: none !important; max-height: none !important;
            margin: 0 !important; padding: 0 !important; border: 0 !important; background: #000 !important; object-fit: contain !important; overflow: hidden !important }`);
        return [Math.round(w * by * zoom), Math.round(h * by * zoom)];
    }

    function lift(el, w, h) {
        if (lifted !== el) {
            home();
            const room = el.getRootNode();
            try {
                room.adoptedStyleSheets = [...room.adoptedStyleSheets, sheet];
                el.popover = 'manual';
                el.showPopover();
            } catch { lifted = el; home(); return null; }
            lifted = el;
            kind = el.localName;
            for (const type of ['play', 'pause', 'ended', 'resize']) el.addEventListener(type, heard);
            // One that is taken out of the page goes without a word.
            watch = setInterval(() => { if (!lifted.isConnected || !lifted.matches(':popover-open')) leave(); }, 500);
        }
        return shape(w, h);
    }

    function heard(e) {
        clearTimeout(over);
        if (e.type === 'resize') { if (lifted.videoWidth) tell([...shape(lifted.videoWidth, lifted.videoHeight), paused()]); return; }
        // Often the next one starts by itself.
        if (e.type === 'ended') over = setTimeout(leave, 8000);
        tell(paused() ? 'paused' : 'playing');
    }

    function leave() { home(); tell('gone'); }

    // Two numbers: where it is, and how long it is, or 0 when it goes on for good.
    const time = () => tell([lifted.currentTime, lifted.seekable.length && lifted.duration < 1e6 ? lifted.duration : 0]);

    // Everything is as it was.
    function home() {
        clearInterval(watch);
        clearInterval(clock);
        clearTimeout(over);
        const el = lifted, room = el?.getRootNode();
        lifted = null;
        if (!el) return;
        for (const type of ['play', 'pause', 'ended', 'resize']) el.removeEventListener(type, heard);
        try { el.hidePopover(); } catch { /* it has left already */ }
        el.removeAttribute('popover');
        if (room?.adoptedStyleSheets) room.adoptedStyleSheets = room.adoptedStyleSheets.filter(s => s !== sheet);
        if (kind === 'iframe' && inner) { inner.postMessage('home'); inner = null; }
    }

    // A player in a frame is lifted together with its frame, and lifts its video in there by itself.
    let inner = null;
    const into = frame => new Promise(done => {
        const { port1, port2 } = new MessageChannel();
        const late = setTimeout(() => done(null), 300);
        port1.onmessage = e => {
            if (!Array.isArray(e.data)) { if (lifted === frame) { if (e.data === 'gone') leave(); else { state = e.data; tell(e.data); } } return; }
            if (lifted === frame) { tell(e.data.length === 2 ? e.data : [...shape(e.data[0], e.data[1]), e.data[2]]); return; }
            clearTimeout(late);
            done([e.data, port1]);
        };
        frame.contentWindow.postMessage(secret, '*', [port2]);
    });
    let state = 'playing';

    async function find() {
        const v = largest(all('video').filter(watched));
        if (v) return [...lift(v, v.videoWidth, v.videoHeight) ?? [0, 0], false];
        const frames = all('iframe').filter(f => f.offsetWidth >= 200 && f.offsetHeight >= 110 && f.contentWindow);
        const answers = (await Promise.all(frames.slice(0, 20).map(async f => [f, await into(f)]))).filter(a => a[1]);
        for (const [, [, line]] of answers.slice(1)) line.postMessage('home');
        if (!answers.length) return null;
        const [f, [size, line]] = answers[0];
        const box = lift(f, size[0], size[1]);
        if (!box) { line.postMessage('home'); return null; }
        inner = line;
        state = 'playing';
        return [...box, false];
    }

    function act(what) {
        if (!lifted) return;
        if (inner && what !== 'home') { inner.postMessage(what); if (what !== 'shut') return; }
        if (what === 'turn') { if (lifted.paused) lifted.play(); else lifted.pause(); }
        if (what === 'look') { time(); clearInterval(clock); clock = setInterval(time, 500); }
        if (what === 'away') clearInterval(clock);
        if (what.startsWith('to ') && lifted.seekable.length) { lifted.currentTime = +what.slice(3); time(); }
        if (what === 'shut' && lifted.pause) lifted.pause();
        if (what === 'home' || what === 'shut') home();
    }

    if (framed) {
        addEventListener('message', async e => {
            if (e.data !== secret || !e.ports[0]) return;
            e.stopImmediatePropagation();
            const line = e.ports[0];
            line.onmessage = m => act(m.data);
            wide = 1000;
            const box = await find();
            if (!box) return;
            wire = line;
            line.postMessage([lifted.videoWidth || box[0], lifted.videoHeight || box[1], box[2]]);
        }, true);
        return;
    }
    globalThis.ichorCorner = {
        ask: async (most, by) => { wide = most; zoom = by; return JSON.stringify(await find()); },
        size: most => {
            wide = most;
            if (!lifted) return 'null';
            const r = lifted.getBoundingClientRect();
            return JSON.stringify([...shape(r.width, r.height), lifted.localName === 'video' ? lifted.paused : state === 'paused']);
        },
        act,
    };
})();
