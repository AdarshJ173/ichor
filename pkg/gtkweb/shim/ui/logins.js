// Sign-in forms. Tells Ichor which field the person is in, and what they typed there once they send it.
// It runs in a world the page can't see, only in the page itself and never in frames, and fills nothing on its own.
(() => {
    const port = globalThis.webkit?.messageHandlers?.logins;
    if (!port || !/^https?:$/.test(location.protocol)) return;
    const say = (kind, more) => port.postMessage({ kind, name: '', word: '', x: 0, y: 0, width: 0, height: 0, most: 0, ...more });
    const typed = new WeakSet();  // what the person or Ichor wrote, and not the page
    const TEXT = /^(text|email|tel)$/, NAMED = /user|login|e-?mail|identifier|account|signin/i;
    const input = el => el instanceof HTMLInputElement;
    const seen = el => el.isConnected && !el.disabled && el.checkVisibility({ visibilityProperty: true }) && el.offsetWidth > 20 && el.offsetHeight > 8;
    const hint = el => el.autocomplete || el.getAttribute('autocomplete') || '';
    const wantsName = el => input(el) && TEXT.test(el.type) && (/\busername\b/.test(hint(el)) || el.type === 'email' || NAMED.test(el.name + ' ' + el.id));

    // The fields that belong together: those of a form, or all of the page when there is none. Shadow roots are looked into.
    const deep = root => [...root.querySelectorAll('*')].flatMap(el => el.shadowRoot ? deep(el.shadowRoot) : input(el) ? [el] : []);
    const fields = el => el.form ? [...el.form.elements].filter(input) : el.getRootNode() === document ? [...document.querySelectorAll('input')] : deep(document);
    const words = list => list.filter(el => (el.type === 'password' || revealed.has(el)) && (seen(el) || typed.has(el)));
    // An eye button turns a password field into a plain one.
    const revealed = new WeakSet();
    globalThis.ichorRevealed = el => revealed.has(el);

    function nameFor(list, word) {
        const before = list.slice(0, word ? list.indexOf(word) : undefined).filter(el => TEXT.test(el.type) && !revealed.has(el));
        return before.findLast(el => /\busername\b/.test(hint(el))) || before.findLast(el => seen(el) && wantsName(el)) || before.findLast(seen) || before.findLast(el => el.value && wantsName(el));
    }

    // Of several filled ones the new one counts: it is marked as such, or there twice, or the last.
    function newest(list) {
        const full = words(list).filter(el => el.value && typed.has(el));
        return full.find(el => /new-password/.test(hint(el))) || full.find(el => full.some(other => other !== el && other.value === el.value)) || full.at(-1);
    }

    // Is this a place for a password that doesn't exist yet? The page says so, or there are two of them, or it is the only
    // one on a form for new accounts.
    const JOIN = /sign.?up|regist|create.{0,12}account|join|new.?user/i, OLD = /old|current|existing/i;
    function fresh(el) {
        if (el.type !== 'password' && !revealed.has(el) || /current-password/.test(hint(el))) return false;
        if (/new-password/.test(hint(el))) return true;
        const list = fields(el), all = words(list), at = all.indexOf(el);
        if (OLD.test(el.name + ' ' + el.id)) return false;
        // Many pages only mark the first of the two, and the second one asks for it again.
        if (all.some(other => /new-password/.test(hint(other)))) return at > 0 && /new-password/.test(hint(all[at - 1]));
        if (all.some(other => /current-password/.test(hint(other)))) return at > 0 && all.length === 3;
        if (all.length > 1) return all.length < 4 && (at > 0 || all.length === 2 && !OLD.test(all[0].name + ' ' + all[0].id));
        const button = el.form?.querySelector('button:not([type=button]),input[type=submit]');
        return JOIN.test(location.pathname) || JOIN.test(button?.value || button?.textContent || '');
    }

    // ---- where the person is

    let here = null, shown = false, filling = false;
    const real = e => e.composedPath()[0];
    const away = () => { if (shown) say('leave'); shown = false; };
    function look(el) {
        if (!input(el) || el.readOnly || !seen(el)) return;
        const list = fields(el), secret = el.type === 'password' || revealed.has(el);
        if (!secret && !(TEXT.test(el.type) && (/\busername\b/.test(hint(el)) || words(list).some(w => nameFor(list, w) === el) || wantsName(el) && NAMED.test(location.host + location.pathname)))) return;
        const isNew = fresh(el);
        if (isNew && el.value) return;
        here = el;
        shown = true;
        const r = el.getBoundingClientRect();
        say(isNew ? 'new' : 'field', { x: r.left, y: r.top, width: r.width, height: r.height, most: el.maxLength });
    }
    addEventListener('focusin', e => { const el = real(e); if (!filling && (el !== here || !shown)) { away(); look(el); } }, true);
    addEventListener('focusout', () => setTimeout(() => { if (here && !(here.matches(':focus') || here.getRootNode().activeElement === here)) away(); }), true);
    addEventListener('pointerdown', e => { if (e.isTrusted && real(e) === here && !shown) look(here); }, true);
    addEventListener('scroll', away, { capture: true, passive: true });
    addEventListener('resize', away, { passive: true });
    addEventListener('input', e => {
        const el = real(e);
        if (!input(el)) return;
        if (e.isTrusted) typed.add(el);
        if (el.type === 'password' && watched) { watched = null; say('forget'); }
        if (e.isTrusted && el === here && !filling) away();
    }, true);
    new MutationObserver(all => { for (const { target: el, oldValue } of all) if (oldValue === 'password' && el.type === 'text') revealed.add(el); })
        .observe(document, { subtree: true, attributes: true, attributeFilter: ['type'], attributeOldValue: true });

    // ---- what they sent

    let watched = null, last = '';
    function sent(list) {
        const word = newest(list), name = nameFor(list, word);
        if (!word) {
            if (name?.value && wantsName(name) && !words(list).length) say('name', { name: name.value });
            return;
        }
        const both = JSON.stringify([name?.value, word.value]);
        if (both === last && watched) return;
        last = both;
        watched = word;
        say('sent', { name: name?.value ?? '', word: word.value });
        // An app takes its form away without going anywhere. When it is still there after a while, the password was wrong.
        let left = 40;
        const wait = setInterval(() => {
            if (watched !== word) clearInterval(wait);
            else if (!seen(word)) { clearInterval(wait); watched = null; say('gone'); }
            else if (!--left) { clearInterval(wait); watched = null; say('forget'); }
        }, 500);
    }
    addEventListener('submit', e => { const form = real(e); if (form instanceof HTMLFormElement) sent([...form.elements].filter(input)); }, true);
    addEventListener('keydown', e => { const el = real(e); if (e.isTrusted && e.key === 'Enter' && input(el)) sent(fields(el)); }, true);
    addEventListener('click', e => {
        const el = real(e).closest?.('button,input[type=submit],input[type=image],input[type=button],[role=button]');
        if (!e.isTrusted || !el || el.closest('a[href]') || !here) return;
        // Not the buttons inside a field, such as the eye.
        const field = here.getBoundingClientRect(), at = el.getBoundingClientRect();
        if (at.top >= field.top - 4 && at.bottom <= field.bottom + 4 && at.left < field.right + 8 && at.width < 60) return;
        sent(el.form ? [...el.form.elements].filter(input) : fields(here));
    }, true);

    // ---- what Ichor asks

    function write(el, text) {
        if (!el || el.readOnly) return;
        el.focus({ preventScroll: true });
        el.select();
        // An edit like the person's own: the page hears about it.
        if (!document.execCommand('insertText', false, text) || el.value !== text) {
            el.value = text;
            el.dispatchEvent(new InputEvent('input', { bubbles: true, composed: true, inputType: 'insertText', data: text }));
        }
        typed.add(el);
        el.dispatchEvent(new Event('change', { bubbles: true }));
    }
    globalThis.ichorLogins = {
        // Whether this page still wants a password. 2 when it is not there yet.
        wants: () => document.readyState === 'loading' ? 2 : deep(document).some(el => el.type === 'password' && seen(el)) ? 1 : 0,
        // Only for a click of the person on one of their own logins, and only where they made it.
        fill(origin, name, word) {
            if (location.origin !== origin || !here?.isConnected) return false;
            const list = fields(here), secret = here.type === 'password' ? here : words(list).find(el => !/new-password/.test(hint(el)));
            filling = true;
            shown = false;
            const user = here === secret ? nameFor(list, secret) : here;
            if (user && (name || !user.value)) write(user, name);
            if (secret) write(secret, word);
            filling = false;
            return true;
        },
        // A password Ichor made up, for the field the person is in and the one that asks for it again.
        make(origin, word) {
            if (location.origin !== origin || !here?.isConnected || !fresh(here)) return false;
            const at = here;
            filling = true;
            shown = false;
            for (const el of words(fields(at)).filter(fresh)) write(el, word);
            at.focus({ preventScroll: true });
            filling = false;
            return true;
        },
    };
})();
