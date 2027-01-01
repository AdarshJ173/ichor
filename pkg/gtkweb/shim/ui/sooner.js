// The connection to another site is made when the button goes down on a link, not when the next page asks for it. Until then
// it takes a tenth of a second for the finger to come up, and as long again for the engine to get a process for that site.
// Nothing happens while the pointer only rests on a link: whoever looks where a link in a mail leads must not be noticed there.
(() => {
    let last = '', when = 0;
    addEventListener('pointerdown', e => {
        if (!e.isTrusted || e.button > 1) return;
        const a = e.composedPath().find(el => el instanceof HTMLAnchorElement && el.href);
        if (!a || a.hasAttribute('download') || !/^https?:$/.test(a.protocol) || a.origin === location.origin) return;
        if (a.origin === last && e.timeStamp - when < 5000) return;
        last = a.origin;
        when = e.timeStamp;
        // The engine asks the filter lists first, as for everything a page loads.
        const link = document.createElement('link');
        link.rel = 'preconnect';
        link.href = a.origin;
        (document.head ?? document.documentElement).append(link);
        link.remove();
    }, { capture: true, passive: true });
})();
