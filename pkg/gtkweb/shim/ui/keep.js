// What is written on a page, for finding it again. Runs once, after the person has looked at the page for a while, and
// answers with its lines or with nothing. `strict`: the site said that this page must not be stored. Newspapers say so
// too, but what only one person can see doesn't name its public address or have a card for sharing.
const MOST = 60000
if (!document.body || !/html|^text\/plain/.test(document.contentType)) return ''
const seen = e => e.checkVisibility?.({ visibilityProperty: true }) ?? true
if (strict && !document.querySelector('link[rel=canonical],meta[property^="og:"],meta[name^="twitter:"],script[type="application/ld+json"]')) return ''
for (const e of document.querySelectorAll('input[autocomplete*="cc-"],input[autocomplete="one-time-code"]')) if (seen(e)) return ''

const INLINE = /^(a|abbr|b|bdi|bdo|cite|code|data|del|dfn|em|font|i|ins|kbd|label|mark|q|rb|rp|rt|ruby|s|samp|small|span|strong|sub|sup|time|u|var|wbr)$/
const APART = /^(script|style|noscript|template|svg|nav|footer|aside|select|textarea|button|input|iframe|object|canvas|video|audio|dialog|menu)$/
const ROLES = /^(navigation|banner|contentinfo|search|dialog|alertdialog|menu|menubar|toolbar|complementary)$/
// Around the text, and not the text.
const aside = e => APART.test(e.localName) || e.ariaHidden === 'true' || ROLES.test(e.getAttribute('role') ?? '') || e.isContentEditable ||
    (e.localName === 'header' && !e.parentElement?.closest('main,article'))

const read = root => {
    const lines = []
    let line = '', size = 0, steps = 0
    const end = () => {
        line = line.replace(/\s+/g, ' ').trim()
        if (line) { lines.push(line); size += line.length }
        line = ''
    }
    const walk = e => {
        for (let n = e.firstChild; n && size < MOST && steps < 60000; n = n.nextSibling) {
            steps++
            if (n.nodeType === 3) { line += n.data; continue }
            if (n.nodeType !== 1) continue
            if (n.localName === 'br') { end(); continue }
            const inline = INLINE.test(n.localName)
            if (aside(n) || (!inline && !seen(n) && getComputedStyle(n).display !== 'contents')) continue
            if (!inline) end()
            walk(n)
            if (!inline) end()
        }
    }
    walk(root)
    end()
    // Something to read, and not a list of buttons and links. A sign of Chinese or Japanese says as much as a few letters.
    let weight = 0
    for (const l of lines) {
        const signs = l.match(/[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]/g)?.length ?? 0
        const w = l.length + signs * 2
        if (w >= 80) weight += w
    }
    return weight >= 400 ? lines.join('\n').slice(0, MOST) : ''
}
const main = document.querySelectorAll('main,[role=main]')
return (main.length === 1 && read(main[0])) || read(document.body)
