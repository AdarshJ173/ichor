// Runs in an isolated WebKit world. Only class and id tokens go to the local matcher.
// No DOM snapshots or page text leave the renderer.
(() => {
    const lookup = globalThis.ichorStyles;
    if (!lookup || !/^https?:$/.test(location.protocol)) return;
    delete globalThis.ichorStyles;
    // What hides ads from the start, and what was added because the page has a name for it.
    const first = new CSSStyleSheet(), more = new CSSStyleSheet();
    const rules = new Set(), classes = new Set(), ids = new Set();
    let added = '';
    // A page that sets its own style sheets throws these out. They come back before the next frame, as it nearly always
    // changes its elements as well.
    const stay = () => {
        const there = document.adoptedStyleSheets;
        const gone = [first, more].filter(sheet => !there.includes(sheet));
        if (gone.length) document.adoptedStyleSheets = [...there, ...gone];
    };
    const fresh = css => {
        let text = '';
        for (const rule of css.split('\n')) if (rule && !rules.has(rule)) {
            rules.add(rule);
            text += rule + '\n';
        }
        return text;
    };
    first.replaceSync(fresh(lookup('', '')));
    stay();

    // Each name is asked about once, however long the page gets. Some sites make up new ones without end, so the memory of
    // them starts over at some point.
    const ROUND = 2048, MEMORY = 50000;
    let waiting = 0, queued = false, roots = [], walk = null;
    const fits = name => name && name.length <= 96 && !/[\n\r]/.test(name);
    const known = new Set();
    const add = (set, sign, name) => {
        if (!fits(name) || known.has(sign + name)) return;
        if (known.size >= MEMORY) known.clear();
        known.add(sign + name);
        set.add(name);
        waiting++;
    };
    const inspect = el => {
        add(ids, '#', el.id);
        for (const name of el.classList) add(classes, '.', name);
    };
    const ask = () => {
        if (!waiting) return;
        const text = fresh(lookup([...classes].join('\n'), [...ids].join('\n')));
        classes.clear();
        ids.clear();
        waiting = 0;
        if (text) more.replaceSync(added += text);
    };
    // A few milliseconds at a time. What is left waits its turn, so a page that adds a lot stays smooth.
    const work = () => {
        queued = false;
        const end = performance.now() + 4;
        for (let n = 1; ; n++) {
            if (!walk) {
                const root = roots.pop();
                if (!root) break;
                if (root.nodeType === 1) inspect(root);
                walk = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
            }
            const el = walk.nextNode();
            if (el) inspect(el); else walk = null;
            if (waiting >= ROUND) ask();
            if (n % 64 === 0 && performance.now() > end) break;
        }
        ask();
        if (walk || roots.length) later(0);
    };
    const later = wait => {
        if (queued) return;
        queued = true;
        setTimeout(work, wait);
    };
    const observer = new MutationObserver(changes => {
        stay();
        for (const change of changes) {
            if (change.type === 'attributes') inspect(change.target);
            else for (const node of change.addedNodes) if (node.nodeType === 1) roots.push(node);
        }
        if (waiting || roots.length) later(100);
    });
    // Parsing produces one mutation per element. Walk that tree once instead.
    const start = () => {
        stay();
        roots.push(document);
        work();
        observer.observe(document, {subtree: true, childList: true, attributes: true, attributeFilter: ['id', 'class']});
    };
    addEventListener('load', () => [0, 1000, 3000].forEach(wait => setTimeout(stay, wait)), {once: true});
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
    else start();
})();
