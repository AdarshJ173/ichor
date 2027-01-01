"""The functions behind the lists' script rules, each on a page that does what they are for; and one rule of our own list
that has to arrive on its site before the page's own scripts, and nowhere else. No public sites."""
import json
import os
from pathlib import Path

from fixture import site
from ichor import Ichor, Seat

FUNCTIONS = (Path(__file__).parents[2] / "blocker/src/scripts.js").read_text()
DATA = '{"ads":1,"ok":1,"list":[{"ad":1},{"b":2}]}'
# What a rule does, what the page then tries, and what has to come out.
CASES = {
    "set a value": ("icSet('ads.shown', 'false')", "window.ads = {shown: true}; ads.shown = true; out(ads.shown)", False),
    "set a function": ("icSet('check', 'trueFunc')", "var check = () => false; out(check())", True),
    "set a number": ("icSet('wait', '3')", "wait = 30; out(wait)", 3),
    "refuse a value": ("icSet('name2', 'alert(1)')", "out(typeof window.name2)", "undefined"),
    "no reading": ("icNoRead('spy.go')", "try { window.spy = {go: 1}; spy.go; out('read') } catch (e) { out(e.name) }", "ReferenceError"),
    "no writing": ("icNoWrite('wall')", "try { window.wall = 1; out('written') } catch (e) { out(e.name) }", "ReferenceError"),
    "no script": ("icNoScript('setTimeout', 'badWord')", "window.good = 1; setTimeout(() => out([window.bad, good].join()), 30)</script><script>/* badWord */ setTimeout(() => {}, 1); window.bad = 1", ",1"),
    "no stack": ("icNoStack('Math.max', 'evil')", "const evil = () => Math.max(1, 2), fine = () => Math.max(1, 2); let r = ''; try { r += evil() } catch { r += 'x' } out(r + fine())", "x2"),
    "no timeout": ("icNoTimeout('wall', '50')", "let n = 0; setTimeout(function wall() { n += 1 }, 50); setTimeout(function wall() { n += 10 }, 40); setTimeout(() => out(n), 120)", 10),
    "no interval": ("icNoInterval('wall')", "let n = 0; const t = setInterval(() => { wall: n++ }, 5); setTimeout(() => { clearInterval(t); out(n) }, 60)", 0),
    "fast timeout": ("icFastTimeout('count', '2000', '0.02')", "const t = performance.now(); setTimeout(function count() { out(performance.now() - t < 900) }, 2000)", True),
    "fast interval": ("icFastInterval('count', '*', '0.02')", "const t = performance.now(); const i = setInterval(function count() { clearInterval(i); out(performance.now() - t < 900) }, 2000)", True),
    "no listener": ("icNoListener('click', 'popup')", "let n = 0; document.addEventListener('click', () => { /* popup */ n += 1 }); document.addEventListener('click', () => { n += 10 }); document.dispatchEvent(new Event('click')); out(n)", 10),
    "no window": ("icNoOpen('ads')", "out(window.open('https://ads.test/'))", None),
    "no fetch": ("icNoFetch('/ads\\\\.js/ method:HEAD', 'emptyObj')", "fetch('/ads.js', {method: 'HEAD'}).then(async r => { const a = [r.ok, r.url.endsWith('/ads.js'), await r.text()]; const b = await (await fetch('/ads.js')).text(); out([...a, b].join()) })", "true,true,{},real"),
    "no request": ("icNoXhr('ads.js')", "const go = (u, f) => { const x = new XMLHttpRequest(); x.open('GET', u); x.onload = () => f(x.status + x.responseText); x.send() }; go('/ads.js', a => go('/other.js', b => out(a + ' ' + b)))", "200 200other"),
    "prune": ("icPrune('ads list.[-].ad deep.[].x', 'video')", "const s = {video: 1, ads: 2, list: [{ad: 1}, {ok: 1}], deep: [{x: 1, y: 2}]}; out(JSON.stringify(JSON.parse(JSON.stringify(s))) + JSON.stringify(JSON.parse('{\"ads\":1}')))", '{"video":1,"list":[{"ok":1}],"deep":[{"y":2}]}{"ads":1}'),
    "prune fetched": ("icPruneFetched('ads list.[-].ad', '', 'propsToMatch', '/player/')", "Promise.all(['/player', '/data'].map(u => fetch(u).then(async r => [r.url.endsWith(u), r.status, await r.text()].join()))).then(a => out(a.join(' ')))", 'true,200,{"ok":1,"list":[{"b":2}]} true,200,{"ads":1,"ok":1,"list":[{"ad":1},{"b":2}]}'),
    "prune received": ("icPruneReceived('ads list.[-].ad', '', 'propsToMatch', '/player')", "const go = (u, t) => new Promise(r => { const x = new XMLHttpRequest(); x.open('GET', u); x.responseType = t; x.onload = () => r(t ? JSON.stringify(x.response) : x.responseText); x.send() }); Promise.all([go('/player', ''), go('/player', 'json'), go('/data', 'json')]).then(a => out(a.map(s => s.length).join()))", "25,25,42"),
    "prune schedule": ("icPruneXml('[breakId]', '', 'ads.xml'); icPruneXml('xpath(//*[name()=\"Late\"]/@start)', '', 'ads.xml')", "const x = new XMLHttpRequest(); x.open('GET', '/ads.xml'); x.onload = async () => out(x.responseText + await (await fetch('/ads.xml')).text()); x.send()", "<Plan><Late/></Plan>" * 2),
    "prune list": ("icPruneList('/ads\\\\.test/', '.m3u8')", "const x = new XMLHttpRequest(); x.open('GET', '/film.m3u8'); x.responseType = 'arraybuffer'; x.onload = async () => out([new TextDecoder().decode(x.response), await (await fetch('/film.m3u8')).text()].map(s => s.replace(/\\n/g, ' ')).join('|')); x.send()", "|".join(["#EXTM3U #EXTINF:4, one.ts #EXTINF:4, two.ts "] * 2)),
    "no cookie": ("document.cookie = 'wall=1'; document.cookie = 'mine=1'; icNoCookie('wall')", "addEventListener('load', () => { out(document.cookie); document.cookie = 'mine=; max-age=0' })", "mine=1"),
    "attribute": ("icSetAttr('p', 'data-a', '1'); icSetAttr('p', 'title', '[data-t]'); icSetAttr('p', 'onclick', '1'); icSetAttr('p', 'data-b', 'some text'); icSetAttr('p', 'data-c', '[data-evil]')", "document.body.innerHTML = '<p data-t=x data-evil=\"javascript:1\"></p>'; addEventListener('load', () => setTimeout(() => out(document.querySelector('p').outerHTML), 20))", '<p data-t="x" data-evil="javascript:1" data-a="1" title="x"></p>'),
    "plain links": ("icPlainLinks('a', '?to'); icPlainLinks('a.b', '?in -base64')", "document.body.innerHTML = '<a href=\"/go?to=https://a.test/\"></a><a href=\"/go?to=javascript:1\"></a><a class=b href=\"/go?in=aHR0cHM6Ly9iLnRlc3Qv\"></a>'; addEventListener('load', () => setTimeout(() => out([...document.links].map(a => a.getAttribute('href')).join(' ')), 20))", "https://a.test/ /go?to=javascript:1 https://b.test/"),
    "seen": ("icSeen('p', 'display', 'block', '_rectw', '468', '_recth', '60')", "const p = document.body.appendChild(document.createElement('p')); p.style.display = 'none'; const s = getComputedStyle(p), r = p.getBoundingClientRect(); out([s.display, s.getPropertyValue('display'), s.visibility, r.width, r.height, getComputedStyle(document.body).display].join())", "block,block,visible,468,60,block"),
    "no html": ("icNoHtml('p', 'wall')", "const p = document.createElement('p'), d = document.createElement('div'); p.innerHTML = 'wall'; d.innerHTML = 'wall'; const q = p.innerHTML; p.innerHTML = 'fine'; out([q, p.innerHTML, d.innerHTML].join())", ",fine,wall"),
    "no frame": ("icNoFrame('wall')", "let n = 0; requestAnimationFrame(() => { /* wall */ n += 1 }); requestAnimationFrame(() => { n += 10; setTimeout(() => out(n), 20) })", 10),
    "no refresh": ("icNoRefresh()", "document.head.insertAdjacentHTML('beforeend', '<meta http-equiv=refresh content=\"1;url=/other.js\">'); setTimeout(() => out('still here'), 1500)", "still here"),
    "same tab": ("icSameTab()", "document.body.innerHTML = '<a target=_blank href=/other.js>a</a>'; const went = document.querySelector('a').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true})); out(went)", False),
    "no alert": ("icNoAlert()", "out(String(alert('Turn it off')))", "undefined"),
    "no calls": ("icNoCalls()", "const c = new RTCPeerConnection(); c.onicecandidate = () => out('address'); c.createDataChannel(''); c.createOffer().then(o => c.setLocalDescription(o)); setTimeout(() => out(c instanceof RTCPeerConnection), 50)", True),
    "no wall": ("icNoBlockAdBlock()", "let n = 0; eval('/* BlockAdBlock */ n += 1'); eval('n += 10'); setTimeout(() => out(n), 20)", 10),
    "no popads": ("icNoPopAds()", "window.PopAds = {bad: 1}; out(typeof PopAds.bad + typeof popns)", "undefinedobject"),
    "no eval": ("icNoEval('adblock')", "out([eval('1 + 1'), eval('\"adblock\"')].join())", "2,"),
    "cookie": ("icSetCookie('consent', 'rejected'); icSetCookie('session', 'abc123stolen')", "out(document.cookie)", "consent=rejected"),
    "storage": ("icSetLocal('consent', 'true'); icSetLocal('token', 'abc123stolen'); icSetSession('seen', '1')", "out([localStorage.consent, localStorage.token, sessionStorage.seen].join())", "true,,1"),
    "no attribute": ("icNoAttr('data-wall', 'p')", "document.body.innerHTML = '<p data-wall=1>text</p>'; addEventListener('load', () => setTimeout(() => out(document.querySelector('p').outerHTML), 20))", "<p>text</p>"),
    "no class": ("icNoClass('locked', '', 'stay')", "addEventListener('load', () => { document.body.className = 'locked wide'; setTimeout(() => out(document.body.className), 40) })", "wide"),
    "no text": ("icNoText('script', 'badWord')", "window.good = 1; addEventListener('load', () => out([window.bad, good].join()))</script><script>/* badWord */ window.bad = 1", ",1"),
    "quiet": ("icNoRead('wall')", "let said = 0; window.onerror = () => { said++ }; setTimeout(() => out(said), 40)</script><script>wall", 0),
}


def page(rule, tries):
    return f"<!doctype html><title>Case</title><body><script>{FUNCTIONS}\n{rule};</script><script>const out = value => {{ window.came = JSON.stringify([value]) }}; {tries}</script>"


if __name__ == "__main__":
    pages = {f"/{n}": page(rule, tries) for n, (rule, tries, _) in enumerate(CASES.values())}
    pages |= {"/ads.js": (200, {}, "real"), "/other.js": (200, {}, "other"), "/player": (200, {}, DATA), "/data": (200, {}, DATA), "/ads.xml": (200, {}, '<Plan><Ad breakId="1"/><Late start="5"/></Plan>'),
              "/film.m3u8": (200, {}, "#EXTM3U\n#EXTINF:4,\none.ts\n#EXTINF:4,\n#EXT-X-X:1\nhttps://ads.test/1.ts\n#EXT-X-DISCONTINUITY\n#EXTINF:4,\ntwo.ts\n"), "/proof": "<title>Proof</title><script>window.first = window.proof; window.proof = 'mine'; window.came = JSON.stringify([first, proof])</script>"}
    Seat()
    with site(pages, "127.0.0.2") as (url, _), Ichor(url + "/0") as b:
        wrong = []
        for n, (name, (_, _, wanted)) in enumerate(CASES.items()):
            if n:
                b.eval(f"location='{url}/{n}',1")
            b.until(name, lambda s: s["tabs"][0]["url"] == f"{url}/{n}" and b.eval("window.came || ''"), 6)
            came = json.loads(b.eval("window.came"))[0]
            if came != wanted:
                wrong.append(f"{name}: {came!r}, not {wanted!r}")
        assert not wrong, "\n".join(wrong)
    with site(pages) as (proxy, _):
        os.environ.update(http_proxy=proxy, https_proxy=proxy, GIO_USE_PROXY_RESOLVER="libproxy")
        for address, wanted in (("http://www.ichor.example/proof", [True, True]), ("http://other.example/proof", [None, "mine"])):
            with Ichor("--private", address) as b:
                b.until(address, lambda s: s["tabs"][0]["url"] == address and b.eval("window.came || ''") == json.dumps(wanted, separators=(",", ":")))
    print(f"{len(CASES)} script rules did what they are for, and ours arrived on its site only")
