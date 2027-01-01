// YouTube's own servers send its ads, so no list of addresses can stop them. But its player is told which ads to show in
// the same answer as the video. This takes them out of the first page and of every later answer, so none is shown.
//
// The video server knows that answer too, and keeps the video back for about as long as the ads would have run: 5 to 12
// seconds, for every video but the first. A request with PLAIN in it gets an answer without ads, and then the first 20
// seconds of the video come at once. Where the first page already came with ads, the player isn't shown that answer and
// asks for its own.
(() => {
    const ADS = ['adPlacements', 'adSlots', 'playerAds', 'adBreakHeartbeatParams', 'shortsAdsRenderer'], PLAIN = 'x\x01`\x01';
    const PLAYERS = ['WEB', 'MWEB', 'WEB_EMBEDDED_PLAYER'], { apply } = Reflect, solid = o => !!o && typeof o === 'object';
    const wrap = (o, k, f) => { o[k] = new Proxy(o[k], { apply: f }); };
    const asked = new Set(), refused = new Set();

    const withAds = o => solid(o) && ADS.slice(0, 3).some(k => Array.isArray(o[k]) ? o[k].length : k in o);
    const without = o => { if (solid(o)) for (const k of ADS) if (k in o) delete o[k]; };
    const again = o => {
        const id = o?.videoDetails?.videoId, status = o?.playabilityStatus?.status;
        if (!solid(o) || !('playabilityStatus' in o) || solid(o.streamingData) || status === 'OK') { if (id) asked.delete(id); return; }
        // Not playable. Perhaps only because of how it was asked for: once more, as the page would have done it.
        for (const one of id ? [id] : asked) if (asked.delete(one)) {
            refused.add(one);
            setTimeout(() => document.querySelector('#movie_player')?.loadVideoById?.(one), 300);
        }
    };
    const tidy = o => {
        if (solid(o)) for (const p of Array.isArray(o) ? o : [o]) if (solid(p)) {
            for (const q of [p, p.playerResponse, p.overlay]) without(q);
            if (asked.size) { again(p); again(p.playerResponse); }
        }
        return o;
    };
    // Who pays for Premium has neither ads nor waiting, and keeps what else Premium's answers have.
    const pays = () => window.ytInitialData?.topbar?.desktopTopbarRenderer?.logo?.topbarLogoRenderer?.iconImage?.iconType === 'YOUTUBE_PREMIUM_LOGO';
    const ask = o => {
        const p = solid(o) && (solid(o.playerRequest) ? o.playerRequest : o), id = p?.videoId;
        if (!id || !solid(p.playbackContext) || refused.has(id) || pays()) return;
        if (!PLAYERS.includes((p.context ?? o.context)?.client?.clientName)) return;
        // A list of numbered fields, packed as text. Some links bring fields of their own, such as where a clip ends.
        const own = atob(decodeURIComponent(p.params || '').replace(/-/g, '+').replace(/_/g, '/'));
        if (own.endsWith(PLAIN)) return;
        p.params = btoa(own + PLAIN).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
        asked.add(id);
    };

    wrap(JSON, 'parse', (f, self, a) => tidy(apply(f, self, a)));
    wrap(JSON, 'stringify', (f, self, a) => { try { ask(a[0]); } catch {} return apply(f, self, a); });
    wrap(Response.prototype, 'json', (f, self, a) => apply(f, self, a).then(tidy));
    // The first page brings its answer along and starts the player with it.
    const held = new WeakSet();
    const fresh = config => {
        const r = config?.args?.raw_player_response, id = r?.videoDetails?.videoId;
        if (!id || !held.has(r) || pays()) return;
        // Somewhere in the middle still takes 2 seconds more. Starting at 0 and going there takes longer.
        const start = r.playerConfig?.playbackStartConfig?.startSeconds;
        config.args = { ...config.args, raw_player_response: undefined, video_id: id, ...(start ? { start } : {}) };
    };
    // Runs `act` on the last part of a.b.c as soon as somebody sets it.
    const reach = (o, [name, ...rest], act) => {
        const meet = v => rest.length ? (solid(v) && reach(v, rest, act), v) : act(v);
        let value = name in o ? meet(o[name]) : undefined;
        Object.defineProperty(o, name, { get: () => value, set: v => { value = meet(v); }, configurable: true, enumerable: true });
    };
    const starts = f => typeof f !== 'function' ? f : new Proxy(f, { apply: (g, self, a) => { try { fresh(a[1]); } catch {} return apply(g, self, a); } });
    reach(window, ['yt', 'player', 'Application'], app => {
        if (solid(app)) for (const name of ['create', 'createAlternate']) reach(app, [name], starts);
        return app;
    });
    let first;
    Object.defineProperty(window, 'ytInitialPlayerResponse', { get: () => first, set: v => { if (withAds(v)) held.add(v); first = tidy(v); }, configurable: true, enumerable: true });
})()
