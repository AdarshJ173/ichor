"""A page that waits for a blocked script, picture, film or answer gets a harmless one in its place and goes on. Nothing is asked
of the real server, and what no stand-in is known for stays blocked."""
import json
import time

from fixture import sealed, site
from ichor import Ichor

ADS = ["imasdk.googleapis.com", "securepubads.g.doubleclick.net", "www.googletagservices.com", "pagead2.googlesyndication.com", "c.amazon-adsystem.com",
       "www.google-analytics.com", "ssl.google-analytics.com", "www.googletagmanager.com"]
HEAD = "<!doctype html><title>Waiting</title><script>window.got = {}; const out = (name, value) => { got[name] = value; }; onerror = (e) => out('error', String(e));</script>"

# What a player does with Google's ads: nothing plays before the ads are over.
PLAYER = HEAD + """<video id=v></video><div id=ads></div><script src="http://imasdk.googleapis.com:PORT/js/sdkloader/ima3.js"></script><script>
google.ima.settings.setLocale('en'); google.ima.settings.setVpaidMode(google.ima.ImaSdkSettings.VpaidMode.ENABLED);
const box = new google.ima.AdDisplayContainer(ads, v), loader = new google.ima.AdsLoader(box), steps = [];
loader.getSettings().setPlayerType('mine'); out('kept', loader.getSettings().getPlayerType());
loader.addEventListener(google.ima.AdErrorEvent.Type.AD_ERROR, e => steps.push('error ' + e.getError()), false);
loader.addEventListener(google.ima.AdsManagerLoadedEvent.Type.ADS_MANAGER_LOADED, e => {
  const how = new google.ima.AdsRenderingSettings(); how.restoreCustomPlaybackStateOnAdBreakComplete = true;
  const ad = e.getAdsManager(v, how), T = google.ima.AdEvent.Type;
  for (const t of [T.LOADED, T.STARTED, T.COMPLETE, T.CONTENT_RESUME_REQUESTED, T.ALL_ADS_COMPLETED]) ad.addEventListener(t, e => { steps.push(e.type); e.getAd().getAdPodInfo().getTotalAds();
    if (e.type === T.LOADED) ad.start(); if (e.type === T.ALL_ADS_COMPLETED) out('steps', steps.join()); });
  ad.init(640, 360, google.ima.ViewMode.NORMAL); ad.resize(1, 1, google.ima.ViewMode.NORMAL);
}, false);
const ask = new google.ima.AdsRequest(); ask.adTagUrl = 'https://ads.example/vast'; ask.setAdWillAutoPlay(true);
box.initialize(); loader.requestAds(ask);</script>"""

TAGS = HEAD + """<ins class=adsbygoogle style=display:block></ins>
<script>window.googletag = {cmd: []}; googletag.cmd.push(() => { const s = googletag.defineSlot('/1/a', [300, 250], 'box').addService(googletag.pubads()).setTargeting('a', 'b');
  googletag.pubads().enableSingleRequest(); googletag.pubads().collapseEmptyDivs(); googletag.pubads().setTargeting('k', 'v').setPrivacySettings({});
  googletag.pubads().addEventListener('slotRenderEnded', e => out('slot', [e.isEmpty, e.slot.getSlotElementId(), e.slot === s].join()));
  googletag.enableServices(); googletag.display('box'); });
window.ga = window.ga || function () { (ga.q = ga.q || []).push(arguments); }; ga('create', 'UA-1', 'auto'); ga('send', 'event', 'a', 'b', {hitCallback: () => out('ga', 1)});
window.dataLayer = [{event: 'start', eventCallback: () => out('before', 1)}]; window._gaq = [['_setAccount', 'UA-1'], () => out('gaq', 1)];
window.apstag = {_Q: [], init() { apstag._Q.push(['i', arguments]); }, fetchBids() { apstag._Q.push(['f', arguments]); }}; apstag.fetchBids({}, bids => out('bids', bids.length));</script>
<script async src="http://securepubads.g.doubleclick.net:PORT/tag/js/gpt.js"></script><script async src="http://www.google-analytics.com:PORT/analytics.js"></script>
<script src="http://ssl.google-analytics.com:PORT/ga.js"></script><script src="http://www.googletagmanager.com:PORT/gtm.js?id=GTM-1"></script>
<script src="http://c.amazon-adsystem.com:PORT/aax2/apstag.js"></script><script src="http://pagead2.googlesyndication.com:PORT/pagead/js/adsbygoogle.js"></script>
<script>dataLayer.push({event: 'buy', eventCallback: () => out('after', 1)}); (adsbygoogle = window.adsbygoogle || []).push({}); out('ins', document.querySelector('ins').dataset.adStatus);</script>"""

KINDS = HEAD + """<img src=/a.gif onload="out('img', this.naturalWidth)" onerror="out('img', 'blocked')"><link rel=stylesheet href=/a.css onload="out('css', 1)" onerror="out('css', 'blocked')">
<iframe src=/a.html onload="out('frame', 1)"></iframe><video src=/a.mp4 muted onloadeddata="out('film', Math.round(this.duration))" onerror="out('film', 'blocked')" preload=auto></video>
<audio src=/a.mp3 onloadeddata="out('sound', this.duration < 1)" onerror="out('sound', 'blocked')" preload=auto></audio><script src=/unknown.js onload="out('unknown', 'ran')" onerror="out('unknown', 'blocked')"></script>
<script>fetch('/a.json').then(r => r.json()).then(j => out('fetch', JSON.stringify(j)), e => out('fetch', String(e)));
const x = new XMLHttpRequest(); x.open('GET', '/a.json'); x.onload = () => out('xhr', x.status + x.responseText); x.onerror = () => out('xhr', 'blocked'); x.send();</script>"""

WANTED = {
    "player": {"kept": "mine", "steps": "loaded,start,complete,contentResumeRequested,allAdsCompleted"},
    "tags": {"slot": "true,box,true", "ga": 1, "gaq": 1, "before": 1, "after": 1, "bids": 0, "ins": "unfilled"},
    "kinds": {"img": 2, "css": 1, "frame": 1, "film": 1, "sound": True, "unknown": "blocked", "fetch": "{}", "xhr": "200{}"},
}


if __name__ == "__main__":
    sealed("page.example", "standins.ichor.example", *ADS)
    pages = {"/": "<title>Start</title>"}
    with site(pages, host="127.0.0.2") as (url, log):
        port = url.rsplit(":", 1)[1]
        pages.update({f"/{name}": text.replace("PORT", port) for name, text in (("player", PLAYER), ("tags", TAGS), ("kinds", KINDS))})
        wrong = []
        with Ichor(f"http://page.example:{port}/player") as b:
            for name, wanted in WANTED.items():
                b.eval(f"(location.href = 'http://{'standins.ichor' if name == 'kinds' else 'page'}.example:{port}/{name}', 1)")
                b.until(name, lambda s: s["tabs"][s["active"]]["url"].endswith("/" + name) and not s["tabs"][s["active"]]["loading"])
                end = time.monotonic() + 4
                while (got := b.eval("JSON.stringify(window.got ?? {})")) and not all(f'"{key}"' in got for key in wanted) and time.monotonic() < end:
                    time.sleep(.05)
                got = json.loads(got)
                print(name, got, b.state["tabs"][0]["title"])
                if got != wanted:
                    wrong.append((name, {k: (got.get(k), wanted.get(k)) for k in got.keys() | wanted.keys() if got.get(k) != wanted.get(k)}))
            b.until("counted in the shield", lambda s: s["tabs"][0]["blocked"] >= 8, 3)
        asked = [p for p in log if p not in ("/player", "/tags", "/kinds", "/favicon.ico")]
        assert not wrong, wrong
        assert not asked, asked
        print("Every page went on, and no ad server was asked")
