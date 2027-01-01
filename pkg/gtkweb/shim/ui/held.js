// Whether something would be lost if this page ended now: words the person typed and never sent. A tab behind the others
// may only sleep when there is nothing. The words themselves go along, so that they are there again after a restart or a crash.
// It runs in a world the page can't see, and only in the page itself.
(() => {
    const port = globalThis.webkit?.messageHandlers?.held;
    if (!port) return;
    // Fields the person changed, and frames they were in: what is typed into those can't be seen from here.
    const touched = new Set();
    let said = false, waiting = 0;
    // What somebody searched for is in the address as well.
    const search = el => el.type === 'search' || el.getAttribute('role') === 'searchbox' || /^(q|query|search|search_query)$/i.test(el.name || '') || el.closest('[role=search]');
    function holds(el) {
        switch (el.localName) {
        case 'iframe': case 'frame': return true;
        case 'select': return [...el.options].some(o => o.selected !== o.defaultSelected);
        case 'input': if (el.type === 'checkbox' || el.type === 'radio') return el.checked !== el.defaultChecked;  // falls through
        case 'textarea': return el.value !== '' && el.value !== el.defaultValue && !search(el);
        }
        // What only looks like a field from outside may hide a real one.
        return !el.isContentEditable || el.textContent.trim() !== '';
    }
    // What must never be written down: passwords, also shown ones, numbers of cards, and codes for one use.
    const hidden = new WeakSet();
    const SECRET = /pass|pwd|kennwort|secret|token|otp|\bpin\b|cvv|cvc|csc|ssn|iban|card.?n|account.?n|security.?code/i;
    function secret(el) {
        if (el.type === 'password') hidden.add(el);
        return hidden.has(el) || /cc-|password|one-time/.test(el.autocomplete || '') || (el.inputMode === 'numeric' && el.maxLength > 0 && el.maxLength < 9) ||
            [el.name, el.id, el.placeholder, el.getAttribute('aria-label')].some(name => SECRET.test(name || ''));
    }
    // Where a field is, so that it is found again in the same page loaded anew.
    function place(el) {
        const by = el.id ? '#' + CSS.escape(el.id) : el.getAttribute('name') ? `${el.localName}[name="${CSS.escape(el.getAttribute('name'))}"]` : el.localName;
        const query = by === el.localName && el.isContentEditable ? '[contenteditable]' : by;
        const at = [...document.querySelectorAll(query)].indexOf(el);
        return at < 0 ? null : [query, at];
    }
    const lines = el => el.querySelector('p') ? el.innerText.replace(/\n\n/g, '\n') : el.innerText;
    function words(el) {
        switch (el.localName) {
        case 'select': return [...el.options].map((o, i) => o.selected ? i : -1).filter(i => i >= 0);
        case 'input': if (el.type === 'checkbox' || el.type === 'radio') return el.checked;  // falls through
        case 'textarea': return el.value;
        }
        return el.isContentEditable ? lines(el) : null;
    }
    const MOST = 100000;
    // Words from before whose field isn't there yet, like a reply that only opens with a click.
    let later = [];
    const here = () => location.href.split('#')[0];
    function all() {
        const fields = [];
        let left = MOST;
        for (const el of touched) {
            if (!holds(el) || secret(el)) continue;
            const at = place(el), now = words(el);
            if (!at || now === null || (left -= now.length ?? 0) < 0) continue;
            fields.push([...at, now]);
        }
        const text = JSON.stringify({ at: here(), fields: [...fields, ...later] });
        return fields.length ? text : !later.length ? true : [...touched].some(holds) ? text : '-' + text;
    }
    function look() {
        clearTimeout(waiting);
        waiting = 0;
        let now = false;
        for (const el of touched) if (!el.isConnected) touched.delete(el); else now ||= holds(el);
        if (now || later.length) now = all();
        if (now !== said) port.postMessage(said = now);
    }
    function touch(el) {
        secret(el);
        touched.add(el);
        if (!said) look(); else waiting ||= setTimeout(look, 1000);
    }
    // Words from before, for the fields nobody has touched since. Many pages only make their fields after they have loaded, and
    // some empty them once more when they wake up.
    function fill(el, want) {
        const now = words(el);
        if (now === null || JSON.stringify(now) === JSON.stringify(want)) return;
        if (el.localName === 'select') [...el.options].forEach((o, i) => o.selected = want.includes(i));
        else if (typeof want === 'boolean') el.checked = want;
        else if (!el.isContentEditable) el.value = want;
        else if (!now.trim()) {
            const before = document.activeElement;
            el.focus({ preventScroll: true });
            want.split('\n').forEach((line, i) => {
                if (i) document.execCommand('insertParagraph');
                if (line) document.execCommand('insertText', false, line);
            });
            el.blur();
            if (before && before !== document.body) before.focus({ preventScroll: true });
        }
        el.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
    }
    globalThis.ichorTyped = text => {
        const { at, fields } = JSON.parse(text);
        if (at !== here()) return false;
        const own = new Set(), done = new Set();
        const put = () => {
            later = [];
            for (const field of fields) {
                const [query, i, want] = field, el = document.querySelectorAll(query)[i];
                if (!el) { if (!done.has(field)) later.push(field); continue; }
                done.add(field);
                if (secret(el) || (touched.has(el) && !own.has(el))) continue;
                fill(el, want);
                own.add(el);
                touched.add(el);
            }
            look();
        };
        addEventListener('input', e => { if (e.isTrusted) { const el = e.composedPath()[0]; own.delete(el); touched.add(el); } }, { capture: true, passive: true });
        put();
        for (const ms of [500, 1500, 4000, 9000]) setTimeout(put, ms);
        addEventListener('click', e => { if (later.length && e.isTrusted) for (const ms of [300, 1500]) setTimeout(put, ms); }, { capture: true, passive: true });
        return true;
    };
    // The page is there. Was something typed in it before?
    let asked = false;
    const ask = () => { if (!asked) { asked = true; port.postMessage(null); } };
    addEventListener('load', ask);
    addEventListener('DOMContentLoaded', () => setTimeout(ask, 3000));
    addEventListener('input', e => { if (e.isTrusted) touch(e.composedPath()[0]); }, { capture: true, passive: true });
    addEventListener('blur', e => { if (e.target === window && /^i?frame$/.test(document.activeElement?.localName)) touch(document.activeElement); });
    // The page sends or clears a field by itself, so the last look is when the person leaves.
    addEventListener('visibilitychange', () => { if (document.hidden) look(); });
    // Back from the engine's cache of whole pages, where Ichor has forgotten what it was told.
    addEventListener('pageshow', e => { if (e.persisted) { said = false; look(); } });
})();
