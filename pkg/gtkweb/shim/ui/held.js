// Whether something would be lost if this page ended now: words the person typed and never sent. A tab behind the others
// may only sleep when there is nothing. It runs in a world the page can't see, and only in the page itself.
(() => {
    const port = globalThis.webkit?.messageHandlers?.held;
    if (!port) return;
    // Fields the person changed, and frames they were in: what is typed into those can't be seen from here.
    const touched = new Set();
    let said = false;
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
    function look() {
        let now = false;
        for (const el of touched) if (!el.isConnected) touched.delete(el); else now ||= holds(el);
        if (now !== said) port.postMessage(said = now);
    }
    function touch(el) {
        touched.add(el);
        if (!said) look();
    }
    addEventListener('input', e => { if (e.isTrusted) touch(e.composedPath()[0]); }, { capture: true, passive: true });
    addEventListener('blur', e => { if (e.target === window && /^i?frame$/.test(document.activeElement?.localName)) touch(document.activeElement); });
    // The page sends or clears a field by itself, so the last look is when the person leaves.
    addEventListener('visibilitychange', () => { if (document.hidden) look(); });
    // Back from the engine's cache of whole pages, where Ichor has forgotten what it was told.
    addEventListener('pageshow', e => { if (e.persisted) { said = false; look(); } });
})();
