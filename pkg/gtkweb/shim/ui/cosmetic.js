// Runs in an isolated WebKit world. Only class and id tokens go to the local matcher.
// No DOM snapshots or page text leave the renderer.
(() => {
    const lookup = globalThis.ichorStyles;
    if (!lookup || !/^https?:$/.test(location.protocol)) return;
    delete globalThis.ichorStyles;
    const sheet = new CSSStyleSheet();
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
    const classes = new Set(), ids = new Set();
    let css = lookup('', '');
    if (css) sheet.replaceSync(css);
    let queued = false;
    let dirty = false;
    let visited = 0;
    let count = 0;
    const add = (set, value) => {
        if (value && value.length <= 96 && !/[\n\r]/.test(value) && !set.has(value) && count < 2048) {
            set.add(value);
            count++;
            dirty = true;
        }
    };
    const inspect = el => {
        if (el.nodeType !== 1 || visited >= 30000 || count >= 2048) return;
        visited++;
        add(ids, el.id);
        for (const name of el.classList) add(classes, name);
    };
    const scan = root => {
        inspect(root);
        const nodes = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
        let el;
        while (visited < 30000 && count < 2048 && (el = nodes.nextNode())) inspect(el);
    };
    const update = () => {
        queued = false;
        if (!dirty) return;
        dirty = false;
        const next = lookup([...classes].join('\n'), [...ids].join('\n'));
        if (next !== css) {
            css = next;
            sheet.replaceSync(css);
        }
    };
    const observer = new MutationObserver(changes => {
        for (const change of changes) {
            if (change.type === 'attributes') inspect(change.target);
            else for (const node of change.addedNodes) if (node.nodeType === 1) scan(node);
            if (count >= 2048 || visited >= 30000) {
                observer.disconnect();
                break;
            }
        }
        if (dirty && !queued) {
            queued = true;
            setTimeout(update, 100);
        }
    });
    // Parsing produces one mutation per element. Walk that tree once instead.
    const start = () => {
        scan(document);
        update();
        observer.observe(document, {subtree: true, childList: true, attributes: true, attributeFilter: ['id', 'class']});
    };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
    else start();
})();
