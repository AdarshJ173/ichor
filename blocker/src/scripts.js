// What the filter rules ##+js(name, ...) do to a page before its own scripts run. Written for Ichor from the public
// descriptions of these rules; no filter project's code is in here. A line that starts with //! gives a function the
// names that lists call it by. Everything under the first one is there for all of them.
//! ichor-help
function icFits(text, pattern) {
    if (!pattern || pattern === '*') return true;
    if (pattern[0] === '!') return !icFits(text, pattern.slice(1));
    const written = /^\/(.+)\/([a-z]*)$/.exec(pattern);
    return written ? new RegExp(written[1], written[2]).test(text) : String(text).includes(pattern);
}
function icWrap(owner, name, apply) {
    if (typeof owner[name] === 'function') owner[name] = new Proxy(owner[name], { apply });
}
// Does `act` to the last part of a.b.c, as soon as the parts before it are there.
function icReach(owner, chain, act) {
    const dot = chain.indexOf('.');
    if (dot < 0) return act(owner, chain);
    const name = chain.slice(0, dot), rest = chain.slice(dot + 1), solid = v => v !== null && (typeof v === 'object' || typeof v === 'function');
    let value = owner[name];
    if (solid(value)) return icReach(value, rest, act);
    const known = Object.getOwnPropertyDescriptor(owner, name);
    if (known && !known.configurable) return;
    Object.defineProperty(owner, name, { configurable: true, enumerable: true, get: () => value, set: v => { value = v; if (solid(v)) icReach(v, rest, act); } });
}
// Runs `check` whenever a script touches a.b.c; otherwise that stays what it is.
function icWatch(chain, check) {
    icReach(window, chain, (owner, name) => {
        let known, value;
        for (let o = owner; o && !known; o = Object.getPrototypeOf(o)) known = Object.getOwnPropertyDescriptor(o, name);
        if (Object.getOwnPropertyDescriptor(owner, name)?.configurable === false) return;
        if (!known?.get) value = owner[name];
        Object.defineProperty(owner, name, { configurable: true, enumerable: true,
            get: () => { check(); return known?.get ? known.get.call(owner) : value; },
            set: v => { check(); if (known?.set) known.set.call(owner, v); else value = v; } });
    });
}
// Ends the script that is running. The page's own error reports, which come after this one, never hear of it.
function icStopper() {
    const sign = 'ic' + Math.random().toString(36).slice(2);
    addEventListener('error', e => { if (String(e.message).includes(sign)) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
    return () => { throw new ReferenceError(sign); };
}
function icTimer(kind, needle, delay, change) {
    icWrap(window, kind, (f, self, a) => {
        const span = /^(\d*)-(\d*)$/.exec(delay || ''), ms = Math.floor(+a[1] || 0);
        const timely = !delay || delay === '*' ? true : span ? ms >= +span[1] && ms <= (+span[2] || Infinity)
            : delay[0] === '!' ? ms !== +delay.slice(1) : ms === +delay;
        if (timely && icFits(String(a[0]), needle)) change(a);
        return Reflect.apply(f, self, a);
    });
}
// "ads.js", or "url:ads.js method:HEAD".
function icAsked(wanted) {
    const parts = wanted.split(/ +/).map(p => /^(url|method|body|mode|credentials):(.*)$/.exec(p) || [0, 'url', p]);
    return seen => parts.every(([, key, pattern]) => icFits(seen[key] ?? '', pattern));
}
function icRequest(a) {
    const whole = a[0] instanceof Request ? a[0] : {}, more = a[1] || {}, pick = k => String(more[k] ?? whole[k] ?? (k === 'method' ? 'GET' : ''));
    return { url: whole.url || new URL(a[0], document.baseURI).href, method: pick('method'), body: pick('body'), mode: pick('mode'), credentials: pick('credentials') };
}
// `change` gets the text a server sent, where the request fits, and gives back the text the page reads. Nothing: as it was.
function icFetched(wanted, change) {
    const fits = icAsked(wanted || '');
    icWrap(window, 'fetch', (f, self, a) => {
        const answer = Reflect.apply(f, self, a);
        try { if (!fits(icRequest(a))) return answer; } catch { return answer; }
        return answer.then(was => was.clone().text().then(text => {
            const now = change(text);
            if (now === undefined) return was;
            const made = new Response(now, { status: was.status, statusText: was.statusText, headers: was.headers });
            for (const k of ['url', 'type', 'redirected']) Object.defineProperty(made, k, { value: was[k] });
            return made;
        }).catch(() => was));
    });
}
function icReceived(wanted, change) {
    const fits = icAsked(wanted || ''), own = XMLHttpRequest.prototype, asked = new WeakMap();
    icWrap(own, 'open', (f, self, a) => {
        asked.delete(self);
        try { if (fits({ url: new URL(a[1], document.baseURI).href, method: String(a[0]) })) asked.set(self, {}); } catch {}
        return Reflect.apply(f, self, a);
    });
    const anew = was => {
        if (typeof was === 'string') return change(was) ?? was;
        if (was instanceof ArrayBuffer) { const now = change(new TextDecoder().decode(was)); return now === undefined ? was : new TextEncoder().encode(now).buffer; }
        if (!was || Object.getPrototypeOf(was) !== Object.prototype && !Array.isArray(was)) return was;
        const now = change(JSON.stringify(was));
        return now === undefined ? was : JSON.parse(now);
    };
    for (const key of ['response', 'responseText']) {
        const known = Object.getOwnPropertyDescriptor(own, key);
        Object.defineProperty(own, key, { ...known, get() {
            const was = known.get.call(this), kept = asked.get(this);
            if (!kept || this.readyState !== 4) return was;
            if (!('now' in kept) || kept.was !== was) { kept.was = was; try { kept.now = anew(was); } catch { kept.now = was; } }
            return kept.now;
        } });
    }
}
function icBody(kind) {
    const size = /^length:(\d+)/.exec(kind);
    return kind === 'emptyObj' ? '{}' : kind === 'emptyArr' ? '[]' : kind === 'true' || size ? 'x'.repeat(Math.min(+size?.[1] || 12, 1e5)) : '';
}
// Whether o has a.b.c, where [] and * stand for every part. With `cut` it is taken out; [-] takes out the whole entry.
function icFind(o, path, cut) {
    if (!o || typeof o !== 'object') return false;
    const dot = path.indexOf('.'), step = dot < 0 ? path : path.slice(0, dot), rest = dot < 0 ? '' : path.slice(dot + 1);
    if (step === '[-]') {
        let found = false;
        for (let i = Array.isArray(o) ? o.length : 0; i--;) if (icFind(o[i], rest, false)) { found = true; if (cut) o.splice(i, 1); }
        return found;
    }
    if (step === '[]' || step === '{}' || step === '*') return Object.keys(o).map(k => rest ? icFind(o[k], rest, cut) : !cut || delete o[k]).some(Boolean);
    if (!Object.hasOwn(o, step)) return false;
    if (rest) return icFind(o[step], rest, cut);
    if (cut) delete o[step];
    return true;
}
// Takes `paths` out of an object that has all of `needed`, and says whether there was anything to take.
function icCutter(paths, needed) {
    const cuts = (paths || '').split(/ +/).filter(Boolean), must = (needed || '').split(/ +/).filter(Boolean);
    return o => !!o && typeof o === 'object' && must.every(p => icFind(o, p, false)) && cuts.map(p => icFind(o, p, true)).some(Boolean);
}
function icJson(cut) {
    return text => { const o = JSON.parse(text); return cut(o) ? JSON.stringify(o) : undefined; };
}
// Written as "propsToMatch, url" among other pairs, or as the address alone.
function icWhere(more) {
    const at = more.indexOf('propsToMatch');
    return at < 0 ? more[0] : more[at + 1];
}
// Only plain words, so that no list can sign anybody in as somebody else.
function icHarmless(value) {
    return /^(\d{1,5}|t|f|y|n|yes|no|on|off|ok|true|false|all|none|accept(ed)?|reject(ed)?|notaccepted|allow(ed)?|disallow|deny|denied|approved|disapproved|checked|unchecked|dismiss(ed)?|enabled?|disabled?|essential|nonessential|necessary|required|mandatory|functional|forbidden|forever|hide|hidden|closed?|declined?|granted|done|next)$/i.test(value);
}
function icCookie(name, value, path) {
    if (!icHarmless(value) || /[;=\s]/.test(name) || document.cookie.split('; ').includes(name + '=' + value)) return false;
    document.cookie = name + '=' + value + '; path=' + (path && path !== 'none' ? path : '/');
    return document.cookie.split('; ').includes(name + '=' + value);
}
function icStore(box, key, value) {
    const said = { emptyObj: '{}', emptyArr: '[]', emptyStr: '', "''": '', undefined: 'undefined', null: 'null', '{}': '{}', '[]': '[]', '': '' };
    if (value === '$remove$') box.removeItem(key);
    else if (Object.hasOwn(said, value) || icHarmless(value)) box.setItem(key, said[value] ?? value);
}
function icOften(act, when) {
    const start = () => {
        act();
        if (/\bstay\b/.test(when)) new MutationObserver(act).observe(document, { subtree: true, childList: true, attributes: true });
        else addEventListener('load', act, { once: true });
    };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true }); else start();
}
//! set-constant set
function icSet(chain, text) {
    const known = { undefined: undefined, false: false, true: true, null: null, "''": '', '': '', emptyStr: '', noopFunc() {}, trueFunc: () => true, falseFunc: () => false,
        emptyArr: [], emptyObj: {}, noopPromiseResolve: () => Promise.resolve(new Response()), noopPromiseReject: () => Promise.reject() };
    if (!Object.hasOwn(known, text) && !/^-?\d{1,5}(\.\d+)?$/.test(text)) return;
    const value = Object.hasOwn(known, text) ? known[text] : +text;
    icReach(window, chain, (owner, name) => {
        const old = owner[name], own = Object.getOwnPropertyDescriptor(owner, name);
        if (own?.configurable === false || (old != null && value != null && typeof old !== typeof value)) return;
        Object.defineProperty(owner, name, { configurable: false, enumerable: true, get: () => value, set: () => {} });
    });
}
//! abort-on-property-read aopr
function icNoRead(chain) {
    const stop = icStopper();
    icReach(window, chain, (owner, name) => {
        if (Object.getOwnPropertyDescriptor(owner, name)?.configurable !== false) Object.defineProperty(owner, name, { configurable: false, get: stop, set: () => {} });
    });
}
//! abort-on-property-write aopw
function icNoWrite(chain) {
    const stop = icStopper();
    icReach(window, chain, (owner, name) => {
        if (Object.getOwnPropertyDescriptor(owner, name)?.configurable !== false) Object.defineProperty(owner, name, { configurable: false, get: () => undefined, set: stop });
    });
}
//! abort-current-script abort-current-inline-script acs acis
function icNoScript(chain, needle, from) {
    const stop = icStopper();
    icWatch(chain, () => {
        const script = document.currentScript;
        if (script instanceof HTMLScriptElement && (!from || icFits(script.src, from)) && icFits(script.textContent, needle)) stop();
    });
}
//! abort-on-stack-trace aost
function icNoStack(chain, needle) {
    const stop = icStopper();
    icWatch(chain, () => {
        const way = String(new Error().stack);
        if (icFits(way + (way.includes('@' + location.href) ? '\ninlineScript' : ''), needle)) stop();
    });
}
//! no-setTimeout-if nostif prevent-setTimeout setTimeout-defuser
function icNoTimeout(needle, delay) {
    if (needle || delay) icTimer('setTimeout', needle, delay, a => { a[0] = () => {}; });
}
//! no-setInterval-if nosiif prevent-setInterval setInterval-defuser
function icNoInterval(needle, delay) {
    if (needle || delay) icTimer('setInterval', needle, delay, a => { a[0] = () => {}; });
}
//! adjust-setTimeout nano-setTimeout-booster nano-stb
function icFastTimeout(needle, delay, boost) {
    icTimer('setTimeout', needle, delay || '1000', a => { a[1] *= Math.min(50, Math.max(.001, +boost || .05)); });
}
//! adjust-setInterval nano-setInterval-booster nano-sib
function icFastInterval(needle, delay, boost) {
    icTimer('setInterval', needle, delay || '1000', a => { a[1] *= Math.min(50, Math.max(.001, +boost || .05)); });
}
//! addEventListener-defuser aeld prevent-addEventListener
function icNoListener(type, needle) {
    if (!type && !needle) return;
    icWrap(EventTarget.prototype, 'addEventListener', (f, self, a) => {
        const kind = !type || type[0] === '/' ? icFits(String(a[0]), type) : String(a[0]) === type;
        if (!kind || !icFits(String(a[1]?.handleEvent ?? a[1]), needle)) return Reflect.apply(f, self, a);
    });
}
//! no-window-open-if nowoif prevent-window-open window.open-defuser
function icNoOpen(pattern) {
    icWrap(window, 'open', (f, self, a) => /^[01]?$/.test(pattern ?? '') || icFits(a.join(' '), pattern) ? null : Reflect.apply(f, self, a));
}
//! no-fetch-if prevent-fetch
function icNoFetch(wanted, body) {
    if (!wanted) return;
    const fits = icAsked(wanted);
    icWrap(window, 'fetch', (f, self, a) => {
        const seen = icRequest(a), url = seen.url;
        if (!fits(seen)) return Reflect.apply(f, self, a);
        const answer = new Response(icBody(body || ''), { status: 200, statusText: 'OK' });
        Object.defineProperty(answer, 'url', { value: url });
        return Promise.resolve(answer);
    });
}
//! no-xhr-if prevent-xhr
function icNoXhr(wanted, body) {
    if (!wanted) return;
    const fits = icAsked(wanted), own = XMLHttpRequest.prototype, caught = new WeakMap(), faked = ['readyState', 'status', 'statusText', 'responseURL', 'response', 'responseText'];
    icWrap(own, 'open', (f, self, a) => {
        const url = new URL(a[1], document.baseURI).href;
        for (const k of faked) delete self[k];
        if (fits({ url, method: String(a[0]) })) caught.set(self, url); else caught.delete(self);
        return Reflect.apply(f, self, a);
    });
    icWrap(own, 'send', (f, self, a) => {
        if (!caught.has(self)) return Reflect.apply(f, self, a);
        const text = icBody(body || ''), json = self.responseType === 'json' ? icBody(body || '') || 'null' : 0;
        const said = [4, 200, 'OK', caught.get(self), json ? JSON.parse(json[0] === 'x' ? 'null' : json) : text, text];
        setTimeout(() => {
            faked.forEach((k, i) => Object.defineProperty(self, k, { value: said[i], configurable: true }));
            for (const type of ['readystatechange', 'load', 'loadend']) self.dispatchEvent(new ProgressEvent(type, { loaded: text.length, total: text.length }));
        }, 1);
    });
}
//! json-prune
function icPrune(paths, needed) {
    const cut = icCutter(paths, needed), tidy = o => { cut(o); return o; };
    if (!paths) return;
    icWrap(JSON, 'parse', (f, self, a) => tidy(Reflect.apply(f, self, a)));
    icWrap(Response.prototype, 'json', (f, self, a) => Reflect.apply(f, self, a).then(tidy));
}
//! json-prune-fetch-response
function icPruneFetched(paths, needed, ...more) {
    if (paths) icFetched(icWhere(more), icJson(icCutter(paths, needed)));
}
//! json-prune-xhr-response
function icPruneReceived(paths, needed, ...more) {
    if (paths) icReceived(icWhere(more), icJson(icCutter(paths, needed)));
}
//! xml-prune
function icPruneXml(gone, needed, where) {
    if (!gone) return;
    const all = (tree, what) => {
        const path = /^xpath\(([^]+)\)$/.exec(what);
        if (!path) return [...tree.querySelectorAll(what)];
        const found = tree.evaluate(path[1], tree, null, XPathResult.UNORDERED_NODE_SNAPSHOT_TYPE);
        return Array.from({ length: found.snapshotLength }, (_, i) => found.snapshotItem(i));
    };
    const change = text => {
        if (!/^\s*</.test(text)) return;
        const tree = new DOMParser().parseFromString(text, 'text/xml');
        if (tree.querySelector('parsererror') || needed && !all(tree, needed).length) return;
        const found = all(tree, gone);
        for (const n of found) if (n.nodeType === Node.ATTRIBUTE_NODE) n.ownerElement?.removeAttributeNode(n); else n.remove();
        return found.length ? new XMLSerializer().serializeToString(tree) : undefined;
    };
    icFetched(where, change);
    icReceived(where, change);
}
//! m3u-prune
function icPruneList(pattern, where) {
    if (!pattern) return;
    const whole = /^\/([^]+)\/([a-z]*m[a-z]*)$/.exec(pattern);
    const change = text => {
        if (!/^\s*#EXTM3U/.test(text)) return;
        if (whole) { const now = text.replace(new RegExp(whole[1], whole[2]), ''); return now === text ? undefined : now; }
        const lines = text.split('\n'), kept = [];
        for (let i = 0; i < lines.length; i++) {
            let end = i;
            if (lines[i].startsWith('#EXTINF')) while (++end < lines.length && /^\s*(#|$)/.test(lines[end]));
            if (end > i && end < lines.length && icFits(lines[end], pattern)) i = lines[end + 1]?.trim() === '#EXT-X-DISCONTINUITY' ? end + 1 : end;
            else kept.push(lines[i]);
        }
        return kept.length < lines.length ? kept.join('\n') : undefined;
    };
    icFetched(where, change);
    icReceived(where, change);
}
//! noeval-if prevent-eval-if
function icNoEval(needle) {
    icWrap(window, 'eval', (f, self, a) => needle && icFits(String(a[0]), needle) ? undefined : Reflect.apply(f, self, a));
}
//! noeval silent-noeval
function icNoEvalAtAll() {
    icWrap(window, 'eval', () => undefined);
}
//! set-cookie
function icSetCookie(name, value, path) { icCookie(name, value, path); }
//! set-cookie-reload
function icSetCookieReload(name, value, path) { if (icCookie(name, value, path)) location.reload(); }
//! set-local-storage-item
function icSetLocal(key, value) { icStore(localStorage, key, value); }
//! set-session-storage-item
function icSetSession(key, value) { icStore(sessionStorage, key, value); }
//! remove-attr ra
function icNoAttr(names, selector, when) {
    const list = names.split(/\s*\|\s*/), where = selector || list.map(n => '[' + CSS.escape(n) + ']').join();
    icOften(() => { for (const e of document.querySelectorAll(where)) for (const n of list) if (e.hasAttribute(n)) e.removeAttribute(n); }, when);
}
//! remove-class rc
function icNoClass(names, selector, when) {
    const list = names.split(/\s*\|\s*/), where = selector || list.map(n => '.' + CSS.escape(n)).join();
    icOften(() => { for (const e of document.querySelectorAll(where)) for (const n of list) if (e.classList.contains(n)) e.classList.remove(n); }, when);
}
//! remove-node-text rmnt
function icNoText(kind, needle) {
    const name = kind.toLowerCase();
    const look = new MutationObserver(all => {
        for (const { addedNodes } of all) for (const n of addedNodes) if (n.nodeName.toLowerCase() === name && icFits(n.textContent, needle)) n.textContent = '';
    });
    look.observe(document, { subtree: true, childList: true });
    addEventListener('load', () => look.disconnect(), { once: true });
}
//! remove-cookie cookie-remover
function icNoCookie(pattern) {
    if (!pattern) return;
    const clear = () => {
        for (const name of document.cookie.split('; ').map(c => c.split('=')[0]).filter(n => n && icFits(n, pattern))) {
            const parts = location.hostname.split('.'), ends = ['', ...parts.map((_, i) => '; domain=' + parts.slice(i).join('.'))];
            for (const path of ['/', location.pathname, location.pathname.replace(/[^/]*$/, '')]) for (const end of ends) document.cookie = name + '=; max-age=0; path=' + path + end;
        }
    };
    clear();
    for (const moment of ['DOMContentLoaded', 'load', 'pagehide']) addEventListener(moment, clear);
}
//! set-attr
function icSetAttr(selector, name, value, when) {
    const other = /^\[([^\]]+)\]$/.exec(value || '');
    if (!selector || /^(on|srcdoc$|style$)/i.test(name) || !other && value && !icHarmless(value)) return;
    icOften(() => {
        for (const e of document.querySelectorAll(selector)) {
            const now = other ? e.getAttribute(other[1]) : value || '';
            if (now !== null && e.getAttribute(name) !== now && !/^\s*(javascript|data|blob)\s*:/i.test(now)) e.setAttribute(name, now);
        }
    }, when);
}
//! href-sanitizer
function icPlainLinks(selector, from) {
    if (!selector) return;
    const real = a => {
        let at = a.getAttribute('href');
        for (const step of (from || 'text').split(/ +/)) {
            if (step === 'text') at = /^\s*https?:\/\/\S+\s*$/.test(a.textContent) ? a.textContent.trim() : null;
            else if (step === '-base64') at = atob(at);
            else if (step[0] === '?') at = new URL(at, document.baseURI).searchParams.get(step.slice(1));
            else if (step[0] === '[') at = a.getAttribute(step.slice(1, -1));
            else return;
            if (!at) return;
        }
        const url = new URL(at, document.baseURI);
        if (/^https?:$/.test(url.protocol) && a.href !== url.href) a.href = url.href;
    };
    icOften(() => { for (const a of document.querySelectorAll(selector)) try { real(a); } catch {} }, 'stay');
}
//! spoof-css
function icSeen(selector, ...pairs) {
    const said = new Map();
    for (let i = 0; i + 1 < pairs.length; i += 2) said.set(pairs[i].replace(/-([a-z])/g, (_, c) => c.toUpperCase()), pairs[i + 1]);
    const meant = e => { try { return e.matches(selector); } catch { return false; } }, plain = name => String(name).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
    icWrap(window, 'getComputedStyle', (f, self, a) => {
        const style = Reflect.apply(f, self, a);
        if (!meant(a[0])) return style;
        return new Proxy(style, { get: (s, k) => k === 'getPropertyValue' ? name => said.get(plain(name)) ?? s.getPropertyValue(name)
            : typeof k === 'string' && said.has(plain(k)) ? said.get(plain(k)) : typeof s[k] === 'function' ? s[k].bind(s) : s[k] });
    });
    if (said.has('_rectw') || said.has('_recth')) icWrap(Element.prototype, 'getBoundingClientRect', (f, self, a) => {
        const r = Reflect.apply(f, self, a);
        return meant(self) ? new DOMRect(r.x, r.y, +(said.get('_rectw') ?? r.width), +(said.get('_recth') ?? r.height)) : r;
    });
}
//! prevent-innerHTML
function icNoHtml(selector, pattern) {
    const known = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
    Object.defineProperty(Element.prototype, 'innerHTML', { ...known, set(html) {
        let meant = !selector;
        try { meant ||= this.matches(selector); } catch {}
        if (!meant || !icFits(String(html), pattern)) known.set.call(this, html);
    } });
}
//! no-requestAnimationFrame-if norafif prevent-requestAnimationFrame
function icNoFrame(needle) {
    if (needle) icWrap(window, 'requestAnimationFrame', (f, self, a) => Reflect.apply(f, self, icFits(String(a[0]), needle) ? [() => {}] : a));
}
//! refresh-defuser prevent-refresh
function icNoRefresh() {
    // This engine keeps one navigation that waits for its time, and a newer one takes its place. This one goes nowhere.
    const stop = () => setTimeout(() => { if (document.querySelector('meta[http-equiv="refresh" i][content]')) location.assign('javascript:void 0'); });
    if (document.readyState === 'complete') stop(); else addEventListener('load', stop, { once: true });
}
//! disable-newtab-links
function icSameTab() {
    document.addEventListener('click', e => { if (e.target.closest?.('a[target]')) { e.preventDefault(); e.stopPropagation(); } }, true);
}
//! alert-buster
function icNoAlert() {
    window.alert = () => {};
}
//! nowebrtc
function icNoCalls() {
    const never = () => new Promise(() => {});
    for (const name of ['RTCPeerConnection', 'webkitRTCPeerConnection']) if (window[name]) window[name] = class extends EventTarget {
        close() {} createDataChannel() { return new EventTarget(); } addIceCandidate() { return Promise.resolve(); }
        setLocalDescription() { return Promise.resolve(); } setRemoteDescription() { return Promise.resolve(); } createOffer() { return never(); } createAnswer() { return never(); }
    };
}
//! nobab
function icNoBlockAdBlock() {
    const wall = code => /blockadblock|babasbm|getItem\('babn'\)/i.test(code) || /AdBlock/.test(code) && /fromCharCode/.test(code) && /sessionStorage/.test(code) && /clientWidth/.test(code);
    icWrap(window, 'eval', (f, self, a) => wall(String(a[0])) ? undefined : Reflect.apply(f, self, a));
    icWrap(window, 'setTimeout', (f, self, a) => Reflect.apply(f, self, typeof a[0] === 'string' && wall(a[0]) ? [() => {}] : a));
}
//! popads-dummy popads.net
function icNoPopAds() {
    for (const name of ['PopAds', 'popns']) try { Object.defineProperty(window, name, { value: Object.freeze({}) }); } catch {}
}
