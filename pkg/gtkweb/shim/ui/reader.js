// The reading view: only the article, in Ichor's own type. The page waits underneath and comes back as it was.
// Follows Readability.js as the body of a function that gets `black` and `style`. It says "on", "off" or "none".
if (globalThis.ichorReading) { ichorReading(); return 'off'; }
const article = new Readability(document.cloneNode(true), { serializer: el => el, charThreshold: 250 }).parse();
if (!article?.content || article.length < 250) return 'none';

// Nothing but text, pictures and links comes along.
const KEEP = new Set(['href', 'src', 'srcset', 'sizes', 'alt', 'title', 'width', 'height', 'colspan', 'rowspan', 'lang', 'dir', 'datetime', 'controls', 'poster', 'allowfullscreen', 'start', 'reversed', 'type']);
for (const el of article.content.querySelectorAll('script,style,link,object,embed,form,input,button,select,textarea,template')) el.remove();
for (const el of article.content.querySelectorAll('*')) for (const { name } of [...el.attributes]) if (!KEEP.has(name)) el.removeAttribute(name);
for (const el of article.content.querySelectorAll('[href],[src]')) if (/^\s*(javascript|data:text)/i.test(el.getAttribute('href') || el.getAttribute('src'))) el.remove();

const make = (name, text, more = {}) => Object.assign(document.createElement(name), { textContent: text ?? '' }, more);
const host = make('ichor-reader'), room = host.attachShadow({ mode: 'open' }), main = make('main');
// Without the name of the site, which many put into the title.
const head = [...document.querySelectorAll('h1')].map(h => h.textContent.trim()).find(h => h.length > 3 && article.title.includes(h)) || article.title;
const words = article.textContent.trim().split(/\s+/).length, day = article.publishedTime && new Date(article.publishedTime);
const facts = [article.byline, article.siteName || location.hostname.replace(/^www\./, ''), day && !isNaN(day) && day.toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' }), `${Math.max(1, Math.round(words / 230))} min`];
main.append(make('h1', head), make('p', [...new Set(facts.filter(Boolean).map(f => f.trim()))].join('  ·  '), { className: 'facts' }), article.content);
main.lang = article.lang || document.documentElement.lang;
main.dir = article.dir || 'auto';
main.className = black;
// The page often says its title once more.
const again = main.querySelector('h1 ~ * h1, h1 ~ * h2');
if (again && again.textContent.trim() === head.trim()) again.remove();

const own = new CSSStyleSheet(), page = new CSSStyleSheet(), root = document.documentElement;
own.replaceSync(style);
page.replaceSync(`html > body { display: none !important } html { background: ${black ? '#000' : 'light-dark(#fcfcfb, #1a1a1a)'} !important; color-scheme: light dark !important;
    overflow: auto !important; height: auto !important; margin: 0 !important; padding: 0 !important; font-size: 16px !important }
    html > ichor-reader { all: initial !important; display: block !important; color-scheme: light dark !important }`);
room.adoptedStyleSheets = [own];
room.append(main);
const was = [scrollX, scrollY];
document.adoptedStyleSheets = [...document.adoptedStyleSheets, page];
root.append(host);
scrollTo({ top: 0, behavior: 'instant' });
globalThis.ichorReading = () => {
    delete globalThis.ichorReading;
    host.remove();
    document.adoptedStyleSheets = document.adoptedStyleSheets.filter(s => s !== page);
    scrollTo({ left: was[0], top: was[1], behavior: 'instant' });
};
return 'on';
