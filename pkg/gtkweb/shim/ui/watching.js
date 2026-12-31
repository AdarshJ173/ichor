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

    // No polling, addresses or player messages. Feeds often remove a failed
    // element before the shield opens, so keep its error code, not the node.
    const why = ['', 'aborted', 'network error', 'decode error', 'unsupported source'];
    let failure = 0;
    const waits = new WeakMap();
    addEventListener('error', e => {
        if (e.isTrusted && e.target instanceof HTMLVideoElement && e.target.error)
            failure = e.target.error.code;
    }, {capture:true, passive:true});
    addEventListener('waiting', e => {
        const v = e.target;
        if (e.isTrusted && v instanceof HTMLVideoElement && !v.paused && !v.seeking && v.played.length)
            waits.set(v, (waits.get(v) || 0) + 1);
    }, {capture:true, passive:true});
    addEventListener('emptied', e => { if (e.isTrusted) waits.delete(e.target); }, {capture:true, passive:true});

    // Only inspect layout and counters when asked. A preloaded player
    // below the viewport shouldn't take the place of the one in view.
    globalThis.ichorPlayback = () => {
        let best = 0, v;
        const videos = document.getElementsByTagName('video');
        for (let i = 0; i < 64 && i < videos.length; i++) {
            const el = videos[i], r = el.getBoundingClientRect();
            const area = Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0)) *
                         Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0));
            if (area > best) { best = area; v = el; }
        }
        const lines = [];
        if (v instanceof HTMLVideoElement) {
            const state = v.error ? why[v.error.code] || 'error' : v.ended ? 'ended' : v.paused ? 'paused' :
                v.seeking ? 'seeking' : v.readyState < 3 ? 'buffering' : 'playing';
            lines.push('Video: ' + state + (v.videoWidth ? '  ·  ' + v.videoWidth + ' × ' + v.videoHeight : ''));
            if (!v.error && v.readyState) {
                const q = v.getVideoPlaybackQuality?.(), at = v.currentTime, ranges = v.buffered;
                let ahead = 0;
                for (let i = 0; i < ranges.length; i++) {
                    if (ranges.start(i) <= at && at <= ranges.end(i)) { ahead = ranges.end(i) - at; break; }
                }
                lines.push(ahead.toFixed(1) + ' s buffered  ·  ' + (waits.get(v) || 0) + ' waits');
                if (q?.totalVideoFrames) lines.push(q.droppedVideoFrames + ' of ' + q.totalVideoFrames + ' frames dropped');
            }
        }
        if (why[failure] && !v?.error) lines.push('Last video error on page: ' + why[failure]);
        return lines.join('\n');
    };
})();
