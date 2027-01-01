// Ctrl and the wheel change the size of the page, unless the page uses them itself, as maps and drawing programs do.
// It only listens, so nothing that scrolls ever waits for it, and it looks once every listener of the page has had its say.
(() => {
    const port = globalThis.webkit?.messageHandlers?.wheel;
    if (!port) return;
    // A wheel comes in notches, a touchpad in many small pieces. 40 pixels count as one step.
    let sum = 0, last = 0;
    addEventListener('wheel', e => {
        // What happens over a frame is told to the frame first, and then to the page around it once more.
        if (!e.ctrlKey || !e.isTrusted || e.altKey || e.metaKey || /^i?frame$/.test(e.target.localName)) return;
        setTimeout(() => {
            if (e.defaultPrevented || !e.deltaY) return;
            if (e.timeStamp - last > 400 || sum * e.deltaY < 0) sum = 0;
            last = e.timeStamp;
            sum += e.deltaY * (e.deltaMode ? 40 : 1);
            if (Math.abs(sum) < 40) return;
            port.postMessage(sum < 0);
            sum = 0;
        });
    }, { capture: true, passive: true });
})();
