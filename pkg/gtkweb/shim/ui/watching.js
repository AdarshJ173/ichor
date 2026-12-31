// Whether somebody watches a video in this page, so that the screen stays on. WebKit itself only sees to that in fullscreen.
// It runs in a world the page can't see, and only in the page itself. What frames play is only known from their sound.
(() => {
    const port = globalThis.webkit?.messageHandlers?.watching;
    if (!port) return;
    const playing = new Set();
    let said = false, sound = false, again = 0;
    // Sound makes it something to watch. Without, it has to be large and must not run forever, as decoration does.
    const counts = v => v.videoWidth > 0 && (!v.muted && v.volume > 0 || !v.loop && v.offsetWidth * v.offsetHeight > innerWidth * innerHeight * .3);
    const framed = () => sound && !playing.size && ![...document.querySelectorAll('audio')].some(a => !a.paused) &&
        [...document.querySelectorAll('iframe')].some(f => (f.allowFullscreen || /fullscreen/.test(f.allow)) && f.offsetWidth >= 200 && f.offsetHeight >= 120);
    function look() {
        clearTimeout(again);
        for (const v of playing) if (!v.isConnected || v.paused || v.ended) playing.delete(v);
        const now = !document.hidden && ([...playing].some(counts) || framed());
        if (now !== said) port.postMessage(said = now);
        // One that is taken out of the page stops without a word.
        if (said) again = setTimeout(look, 20000);
    }
    for (const type of ['playing', 'pause', 'ended', 'emptied', 'volumechange'])
        addEventListener(type, e => {
            if (e.target.localName !== 'video') return;
            if (!e.target.paused) playing.add(e.target);
            look();
        }, { capture: true, passive: true });
    addEventListener('visibilitychange', look);
    addEventListener('pageshow', e => { if (e.persisted) { said = false; look(); } });
    globalThis.ichorSound = on => { sound = on; look(); };
})();
