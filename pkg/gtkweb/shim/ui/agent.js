// The AI's eyes and hands in a page: the body of an async function that gets `moves`, text with one on each line.
// It runs in a WebKit world of its own, which the page can't see or change.
// `see` turns the page into short text with numbers. `turn` does moves, waits until the page is calm, and looks again.
globalThis.ichor ??= (() => {
    const numbers = new WeakMap(), things = [];
    const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'HEAD', 'LINK', 'META', 'OBJECT', 'EMBED']);
    const KINDS = {
        button: 'button', link: 'link', checkbox: 'box', switch: 'box', radio: 'choice', tab: 'tab', option: 'option',
        menuitem: 'item', menuitemcheckbox: 'box', menuitemradio: 'choice', combobox: 'field', textbox: 'field',
        searchbox: 'field', slider: 'slider', spinbutton: 'field', treeitem: 'item'
    };
    const PLAIN = new Set(['button', 'submit', 'reset', 'image']);
    // Text of the page never looks like one of our numbers, not even when it comes in pieces. Ours are written with
    // letters no page gets through, and turn into numbers once a line is whole.
    const safe = s => s.replace(/[\uE000\uE001]/g, '').replace(/\[(\d+)\]/g, '($1)');
    const whole = s => s.replace(/\[(\d+)\]/g, '($1)').replace(/\uE000(\d+)\uE001/g, '[$1]');
    const flat = (s, n = 200) => {
        s = safe(s || '').replace(/\s+/g, ' ').replace(/"/g, '”').trim();
        return s.length > n ? s.slice(0, n - 1) + '…' : s;
    };
    const editable = el => el.isContentEditable && !el.parentElement?.isContentEditable;
    // Passwords and cards are the person's to type. They are never read either, not even once a page shows them in
    // plain letters. Many pages don't say what a field is for, but its name does. A PIN code can be a postal one.
    const were = new WeakSet();
    const MARKED = /(^|\s)(cc-|one-time-code|(new|current)-password)/i;
    const NAMED = /pass ?(word|code|phrase)|(^|[^a-z])(passwd|pwd|cvv2?|cvc2?|csc|otp|2fa|pin(?!.?code))(?![a-z])|(card|cc) ?(number|num|no)(?![a-z])|security code|verification code|one time (code|password)/i;
    const plain = s => (s || '').replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[-_.:\s]+/g, ' ');
    function secret(el) {
        if (were.has(el)) return true;
        if (el.type !== 'password' && !globalThis.ichorRevealed?.(el) && !MARKED.test(el.getAttribute?.('autocomplete') || '') &&
            !('value' in el && /^(input|textarea)$/.test(el.localName) && !/^(checkbox|radio|submit|button|reset|image|file|range|color)$/.test(el.type) &&
              NAMED.test(plain([el.name, el.id, el.placeholder, el.getAttribute('aria-label'), ...[...el.labels || []].map(l => l.textContent.slice(0, 80))].join(' | '))))) return false;
        were.add(el);
        return true;
    }

    function kind(el) {
        switch (el.localName) {
        case 'a': if (el.hasAttribute('href')) return 'link'; break;
        case 'button': case 'summary': return KINDS[el.getAttribute('role')] || 'button';
        case 'select': return 'list';
        case 'textarea': return 'field';
        case 'input':
            if (el.type === 'hidden') return '';
            return PLAIN.has(el.type) ? 'button' : el.type === 'checkbox' ? 'box' : el.type === 'radio' ? 'choice'
                : el.type === 'range' ? 'slider' : el.type === 'file' ? 'file' : 'field';
        }
        if (editable(el)) return 'field';
        return KINDS[el.getAttribute('role')] || (el.hasAttribute('onclick') ? 'button' : '');
    }

    // What a label says, without what is in the fields inside it.
    const said = el => el.nodeType === 3 ? el.data : /^(SELECT|TEXTAREA|BUTTON|SCRIPT|STYLE)$/.test(el.nodeName) ? '' : [...el.childNodes].map(said).join(' ');

    // The name of a picture or an icon in something that has no words of its own.
    function inside(el) {
        const named = el.querySelector?.('img[alt]:not([alt=""]),[aria-label],[title],svg title');
        return named ? flat(named.getAttribute('alt') || named.getAttribute('aria-label') || named.getAttribute('title') || named.textContent) : '';
    }

    function label(el, own) {
        const by = (el.getAttribute('aria-labelledby') || '').split(/\s+/).map(id => id && el.getRootNode().getElementById?.(id)?.textContent).join(' ');
        return flat(by) || flat(el.getAttribute('aria-label')) || own && flat(el.innerText)
            || el.labels?.length && flat([...el.labels].map(said).join(' '))
            || PLAIN.has(el.type) && flat(el.value) || flat(el.placeholder) || flat(el.title) || flat(el.alt)
            || inside(el) || flat(el.getAttribute('data-tooltip')) || flat(el.name) || '';
    }

    // Not the silent loops that only decorate.
    const plays = el => /^(video|audio)$/.test(el.localName) && !(el.muted && el.loop);
    const clock = s => isFinite(s) ? `${s / 60 | 0}:${String(s % 60 | 0).padStart(2, '0')}` : '?';

    function state(el, what) {
        const out = [], on = el.getAttribute('aria-checked') ?? el.getAttribute('aria-pressed');
        if (what === 'box' || what === 'choice') out.push((el.checked ?? on === 'true') ? 'on' : 'off');
        else if (on) out.push(on === 'true' ? 'on' : 'off');
        const open = el.getAttribute('aria-expanded') ?? (el.localName === 'summary' ? String(el.parentElement?.open) : null);
        if (open) out.push(open === 'true' ? 'open' : 'closed');
        if (el.getAttribute('aria-selected') === 'true' || el.getAttribute('aria-current') && el.getAttribute('aria-current') !== 'false') out.push('chosen');
        if (el.disabled || el.getAttribute('aria-disabled') === 'true') out.push('disabled');
        if (el.required && !el.value) out.push('required');
        if (what === 'list') {
            const all = [...el.options].map(o => flat(o.text, 40));
            out.push(`= "${flat(el.selectedOptions[0]?.text, 60)}" of ${all.slice(0, 12).join(' / ')}${all.length > 12 ? ` / … ${all.length} in all` : ''}`);
        } else if (what === 'field' || what === 'slider') {
            const value = 'value' in el ? el.value : el.innerText;
            if (secret(el)) out.push(value ? 'filled, private' : 'empty, private');
            else if (value) out.push(`= "${flat(value, 300)}"`);
        }
        return out.length ? ' ' + out.join(' ') : '';
    }

    function number(el) {
        let n = numbers.get(el);
        if (!n) numbers.set(el, n = things.push(new WeakRef(el)));
        return n;
    }

    // Text that is on the page for the AI and not for the person: too small to read, without a color, or put where nobody
    // sees it. Words in the color of what is behind them still get through.
    function dark(el) {
        const s = getComputedStyle(el), clear = s.webkitTextFillColor.match(/^rgba\(.*, (0|0?\.0\d*)\)$/);
        if (parseFloat(s.fontSize) < 4 || clear && !/text/.test(s.webkitBackgroundClip || s.backgroundClip)) return true;
        // A page that was never on the screen has no size yet, and nothing on it has a place.
        if (innerWidth < 50 || innerHeight < 50) return false;
        for (let e = el, n = 0; e && n < 4; e = e.parentElement, n++) {
            const r = e.getBoundingClientRect(), view = e.ownerDocument.defaultView, box = getComputedStyle(e);
            if (box.display === 'contents' || box.display === 'inline') continue;
            if ((r.width <= 1 || r.height <= 1) && box.overflow !== 'visible') return true;
            if (r.right + view.scrollX < 0 || r.bottom + view.scrollY < 0) return true;
        }
        return false;
    }

    // The page as text. When it is too long, from line `start` on, or what is on the screen first.
    function see(start = 0, limit = 12000) {
        const lines = [];
        let text = '', from = null;
        const flush = () => {
            const line = text.replace(/\s+/g, ' ').trim();
            // A bullet or a number waits for what it belongs to.
            if (/^(#|-|\d+\.)$/.test(line)) { text = line + ' '; return; }
            if (/[^|\s]/.test(line)) lines.push({ line: whole(line).replace(/( \|)+$/, ''), el: from });
            text = '';
            from = null;
        };
        const put = (s, el) => { text += s; from ??= el; };
        // `hand` is true inside something that already has a number, `mute` inside a label, whose field says the same.
        const walk = (node, hand, mute) => {
            if (node.nodeType === 3) {
                if (mute) return;
                if (node.data.trim()) { if (hand || !dark(node.parentElement)) put(safe(node.data), node.parentElement); }
                else if (text) text += ' ';
                return;
            }
            if (node.nodeType !== 1 || SKIP.has(node.nodeName)) return;
            const el = node, style = getComputedStyle(el);
            if (style.display === 'none' || el.getAttribute('aria-hidden') === 'true' && !el.matches(':focus-within')) return;
            if (el.localName === 'br') return flush();
            const inline = style.display.startsWith('inline') || style.display === 'contents';
            const cell = style.display === 'table-cell';
            const seen = style.visibility === 'visible' && el.getClientRects().length > 0;
            let what = seen ? kind(el) : '';
            if (seen && !what && !hand && style.cursor === 'pointer' && el.localName !== 'label' && el.localName !== 'body') what = 'button';
            if (style.opacity === '0' && !what) return;
            if (!inline && !cell) flush();
            if (what) {
                hand = true;
                const field = what === 'field' || what === 'list' || what === 'slider' || what === 'file';
                const inner = !field && !!el.querySelector('a[href],button,input,select,textarea,[role=button],[role=link],[contenteditable]');
                const name = inner ? flat(el.getAttribute('aria-label') || el.querySelector('h1,h2,h3,h4,h5,h6')?.textContent || el.innerText, 40) : label(el, !field);
                put(` \uE000${number(el)}\uE001 ${what}${name ? ` "${name}"` : ''}${state(el, what)} `, el);
                if (!inner) return;
            }
            if (el.localName === 'label' && el.control?.checkVisibility()) mute = true;
            if (/^h[1-6]$/.test(el.localName)) put('# ', el);
            else if (el.localName === 'li') put('- ', el);
            else if (el.localName === 'img' && el.alt && el.width >= 40) put(` (picture: ${flat(el.alt, 120)}) `, el);
            else if (plays(el)) put(` (${el.localName} ${el.paused ? 'paused' : el.readyState < 3 ? 'starting' : 'playing'}, ${clock(el.currentTime)} of ${clock(el.duration)}) `, el);
            else if (el.localName === 'iframe') {
                flush();
                let doc = null;
                try { doc = el.contentDocument; } catch { /* another site */ }
                if (doc?.body) walk(doc.body);
                else if (el.src && seen && el.clientHeight > 40) put(`(a part from ${new URL(el.src, location.href).host}, not readable)`, el);
                return flush();
            }
            const inside = el.localName === 'slot' ? el.assignedNodes({ flatten: true }) : (el.shadowRoot || el).childNodes;
            for (const child of inside.length ? inside : el.localName === 'slot' ? el.childNodes : []) if (seen || child.nodeType === 1) walk(child, hand, mute);
            if (cell) text += ' | ';
            else if (!inline) flush();
        };
        if (document.body) walk(document.body);
        flush();
        const head = `PAGE ${flat(document.title)}\nADDRESS ${safe(location.href.slice(0, 300))}\n`;
        if (lines.reduce((n, l) => n + l.line.length + 1, 0) <= limit) return head + lines.map(l => l.line).join('\n');
        // Too long: what is on the screen first, then what follows it, then what came before.
        const on = lines.map(({ el }) => {
            const r = el?.getBoundingClientRect(), top = el?.ownerDocument.defaultView?.frameElement?.getBoundingClientRect().top ?? 0;
            return !!r && r.bottom + top > 0 && r.top + top < innerHeight;
        });
        const keep = new Set(), first = start ? Math.min(start, lines.length) - 1 : Math.max(0, on.indexOf(true));
        let left = limit;
        const take = i => keep.has(i) || (left -= lines[i].line.length + 1) >= 0 && !!keep.add(i);
        if (!start) on.forEach((yes, i) => yes && take(i));
        for (let i = first; i < lines.length && take(i);) i++;
        for (let i = first - 1; i >= 0 && take(i);) i--;
        let out = head, gap = 0;
        const skipped = to => { if (gap) out += `(${to - gap + 1} lines left out, read ${gap} shows them)\n`; gap = 0; };
        lines.forEach(({ line }, i) => {
            if (keep.has(i)) { skipped(i); out += line + '\n'; } else gap ||= i + 1;
        });
        skipped(lines.length);
        return out.trimEnd();
    }

    const pause = ms => new Promise(done => setTimeout(done, ms));

    // Until nothing has changed for a moment, or that takes too long.
    const calm = (quiet = 150, most = 1500) => new Promise(done => {
        const end = () => { watch.disconnect(); clearTimeout(soon); clearTimeout(late); done(); };
        let soon = setTimeout(end, quiet);
        const late = setTimeout(end, most);
        const watch = new MutationObserver(() => { clearTimeout(soon); soon = setTimeout(end, quiet); });
        watch.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
    });

    function thing(n) {
        const el = things[n - 1]?.deref();
        if (!el?.isConnected) throw 'is not on the page any more';
        if (el.disabled || el.getAttribute('aria-disabled') === 'true') throw 'is disabled';
        const r = el.getBoundingClientRect();
        if (r.top < 0 || r.bottom > innerHeight || r.left < 0 || r.right > innerWidth) el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' });
        return el;
    }

    function click(el) {
        const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
        const top = el.getRootNode().elementFromPoint?.(x, y), at = top && el.contains(top) ? top : el;
        const point = { bubbles: true, cancelable: true, composed: true, view: el.ownerDocument.defaultView, clientX: x, clientY: y, detail: 1 };
        const finger = { ...point, pointerId: 1, pointerType: 'mouse', isPrimary: true };
        at.dispatchEvent(new PointerEvent('pointerover', finger));
        at.dispatchEvent(new MouseEvent('mouseover', point));
        at.dispatchEvent(new PointerEvent('pointerdown', { ...finger, buttons: 1 }));
        if (at.dispatchEvent(new MouseEvent('mousedown', { ...point, buttons: 1 }))) el.focus?.({ preventScroll: true });
        at.dispatchEvent(new PointerEvent('pointerup', finger));
        at.dispatchEvent(new MouseEvent('mouseup', point));
        if (at.click) at.click(); else at.dispatchEvent(new MouseEvent('click', point));
    }

    function write(el, words) {
        if (secret(el)) throw 'is private, the person has to fill it in';
        words = words.replaceAll('\\n', '\n');
        if (!('value' in el) && !el.isContentEditable) {
            el = el.querySelector('input,textarea,[contenteditable]') || el;
            if (!('value' in el) && !el.isContentEditable) throw 'is not something to type in';
        }
        const doc = el.ownerDocument;
        el.focus({ preventScroll: true });
        if (/^(date|time|month|week|datetime-local|color|range|number)$/.test(el.type)) {
            const day = new Date(words + ' UTC');
            // "3 January 2027" is fine for a person, but not for the field.
            el.value = el.type === 'date' && !/^\d{4}-\d\d-\d\d$/.test(words) && !isNaN(day) ? day.toISOString().slice(0, 10) : words;
            const wants = { date: '2026-12-31', time: '18:30', month: '2026-12', week: '2026-W52', 'datetime-local': '2026-12-31T18:30', color: '#ff8800' }[el.type];
            if (words && !el.value) throw `wants ${wants ? 'something like ' + wants : 'a number'}`;
            el.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
        } else {
            if (el.select) el.select(); else doc.getSelection().selectAllChildren(el);
            // An edit like the person's own: the page hears about it and Ctrl+Z works.
            if (!doc.execCommand(words ? 'insertText' : 'delete', false, words) && 'value' in el && el.value !== words) {
                el.value = words;
                el.dispatchEvent(new InputEvent('input', { bubbles: true, composed: true, inputType: 'insertText', data: words }));
            }
        }
        if ('value' in el) el.dispatchEvent(new Event('change', { bubbles: true }));
        return el;
    }

    const CODES = { Enter: 13, Escape: 27, Tab: 9, Backspace: 8, Delete: 46, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40, ' ': 32 };
    function press(key, el = document.activeElement || document.body) {
        while (el.shadowRoot?.activeElement) el = el.shadowRoot.activeElement;
        key = Object.keys(CODES).find(k => k.toLowerCase().replace('arrow', '') === key.toLowerCase().replace('arrow', '')) || (/^space$/i.test(key) ? ' ' : key);
        const code = CODES[key] || key.toUpperCase().charCodeAt(0);
        const e = { key, code: key.length === 1 ? 'Key' + key.toUpperCase() : key, keyCode: code, which: code, bubbles: true, cancelable: true, composed: true };
        const free = el.dispatchEvent(new KeyboardEvent('keydown', e)) && (key.length > 1 && key !== 'Enter' || el.dispatchEvent(new KeyboardEvent('keypress', e)));
        el.dispatchEvent(new KeyboardEvent('keyup', e));
        if (free && key === 'Enter') {
            if (el.form && el.localName === 'input') el.form.requestSubmit();
            else if (el.localName === 'a' || el.localName === 'button') el.click();
        } else if (free && (key === 'Backspace' || key === 'Delete')) el.ownerDocument.execCommand(key === 'Delete' ? 'forwardDelete' : 'delete');
        return free;
    }

    // Text, then Enter. Where Enter does nothing, the button that sends it.
    async function send(el, words) {
        el = write(el, words);
        await pause(30);
        const now = () => 'value' in el ? el.value : el.innerText;
        const before = now(), here = location.href;
        const free = press('Enter', el);
        if (!free || el.form && el.localName === 'input') return;
        await pause(120);
        if (!el.isConnected || location.href !== here || now() !== before) return;
        for (let box = el.parentElement, up = 0; box && up < 6; box = box.parentElement, up++) {
            const button = [...box.querySelectorAll('button,[role=button],input[type=submit]')].filter(b =>
                el.form && b.form === el.form && b.type === 'submit' || /send|submit|search|\bgo\b|post|reply/i.test(label(b, true) + ' ' + (b.getAttribute('data-testid') || '')));
            // The first one after the field, or else the last one before it.
            if (button.length) return click(button.find(b => el.compareDocumentPosition(b) & 4) || button.at(-1));
        }
    }

    function pick(el, wish) {
        if (el.localName !== 'select') throw 'is not a list, click it instead';
        const low = wish.toLowerCase(), all = [...el.options], text = o => flat(o.text).toLowerCase();
        const found = all.find(o => text(o) === low || o.value.toLowerCase() === low) || all.find(o => text(o).startsWith(low)) || all.find(o => text(o).includes(low));
        if (!found) throw `has no "${wish}"`;
        el.focus({ preventScroll: true });
        el.value = found.value;
        found.selected = true;
        el.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
    }

    // The page stays, and the browser opens the link in a tab behind it.
    function open(el) {
        const link = el.closest('a[href]') || el.querySelector('a[href]');
        if (!link || !/^https?:$/.test(link.protocol)) throw 'is not a link, click it instead';
        notes.push('+ ' + link.href);
    }

    // The biggest one on the page. Saying it twice does no harm, unlike a button that does both.
    async function player(on) {
        const size = v => v.clientWidth * v.clientHeight;
        const main = [...document.querySelectorAll('video,audio')].filter(plays).sort((a, b) => size(b) - size(a))[0];
        if (!main) throw 'there is no video or sound on this page';
        if (on) await Promise.race([main.play(), pause(1500)]); else main.pause();
    }

    function scroll(where) {
        if (/^\d+$/.test(where)) return void thing(+where).scrollIntoView({ block: 'center', behavior: 'instant' });
        let box = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
        while (box && !(box.scrollHeight > box.clientHeight + 40 && /auto|scroll|overlay/.test(getComputedStyle(box).overflowY))) box = box.parentElement;
        box ??= document.scrollingElement || document.documentElement;
        const step = box.clientHeight * .85;
        box.scrollTo({ top: where === 'top' ? 0 : where === 'bottom' ? box.scrollHeight : box.scrollTop + (where === 'up' ? -step : step), behavior: 'instant' });
    }

    async function move(line) {
        const [, what, rest] = /^(\w+)\s*(.*)$/s.exec(line) || [], [, n, words] = /^(\d+)\s*(.*)$/s.exec(rest || '') || [];
        switch (what) {
        case 'click':
            // One finger per number, all in the same moment.
            return void rest.split(/[\s,]+/).filter(Boolean).forEach(n => tell(`click ${n}`, () => click(thing(+n))));
        case 'open': return void rest.split(/[\s,]+/).filter(Boolean).forEach(n => tell(`open ${n}`, () => open(thing(+n))));
        case 'type': return void write(thing(+n), words);
        case 'send': return send(thing(+n), words);
        case 'pick': return pick(thing(+n), words);
        case 'press': return void press(rest);
        case 'scroll': return scroll(rest || 'down');
        case 'play': return player(true);
        case 'pause': return player(false);
        case 'wait': return calm(400, 2500);
        case 'read': from = +rest; return;
        case 'ready': return ready();
        }
        throw 'is not a move';
    }

    // A page that just began: until there is something to read.
    async function ready() {
        for (let i = 0; document.readyState === 'loading' && i < 100; i++) await pause(50);
        for (let i = 0; document.readyState !== 'complete' && i < 12 && see().length < 500; i++) await calm(250, 500);
    }

    let notes = [], from = 0;
    async function tell(name, act) {
        try { await act(); } catch (why) { notes.push(`${name}: ${typeof why === 'string' ? why : why?.message || 'did not work'}`); }
    }

    // All moves at once. The answer is what went wrong and which links to open, a line of dashes, and the page as it is now.
    async function turn(moves) {
        notes = [];
        from = 0;
        await Promise.all(moves.split('\n').filter(Boolean).map(line => tell(line.split(/\s+/).slice(0, 2).join(' '), () => move(line))));
        await calm();
        return notes.join('\n') + '\n---\n' + see(from);
    }

    return { see, turn };
})();
return moves ? ichor.turn(moves) : '\n---\n' + ichor.see();
