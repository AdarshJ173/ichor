"""Three local origins: a site, an embedded sign-in button, a redirector.
No real accounts or external requests. Test the popup's whole life cycle."""
from fixture import site
from ichor import Ichor, Seat

PAGE = """<!doctype html><title>Site</title>
<style>body{margin:0}iframe{border:0;width:400px;height:420px}</style>
<iframe src="PROVIDER/embed"></iframe>
<script>
onmessage = e => {
    if (e.origin === 'PROVIDER' && e.source === document.querySelector('iframe').contentWindow)
        document.title = e.data;
};
</script>"""
EMBED = """<!doctype html><style>body{margin:0}button{display:block;width:350px;height:60px}</style>
<button onclick="begin('direct')">Choose</button>
<button onclick="begin('delay')">Wait for redirect</button>
<button onclick="begin('fast')">Already done</button>
<button onclick="begin('retry')">Try again</button>
<button onclick="begin('cancel')">Cancel before loading</button>
<button onclick="begin('idle')">Keep open</button>
<script>
let popup;
function begin(mode) {
    const target = 'BROKER/' + mode;
    const wait = mode === 'delay' || mode === 'cancel';
    popup = window.open(wait ? '' : target, 'providerWindow', 'popup,width=460,height=520');
    if (!popup) { parent.postMessage('Refused', 'SITE'); return; }
    if (mode === 'cancel') { popup.close(); parent.postMessage('cancel', 'SITE'); }
    if (mode === 'delay') setTimeout(()=>popup.location.replace(target), 180);
}
onmessage = e => {
    if (e.origin === location.origin && e.source === popup)
        parent.postMessage(e.data, 'SITE');
};
</script>"""
CHOICE = """<!doctype html><title>Choose MODE</title>
<style>body{margin:0}button{display:block;width:380px;height:80px}</style>
<button onclick="finish()">Continue</button>
<script>
function finish() {
    opener.postMessage('MODE', location.origin);
    window.close();
}
if (!opener) document.title = 'No opener';
else if ('MODE' === 'fast') finish();
else if ('MODE' === 'idle') setTimeout(()=>location.replace('/quiet'), 1500);
</script>"""


def check(seat, app, carry, private):
    args = ["--private", app] if private else [app]
    with Ichor(*args) as b:
        b.loaded()
        closed = b.state["closed"]

        def click(row=0):
            x, y = b.bounds(b.tab, "view")[:2]
            seat.click(x + 100, y + 30 + row * 60)

        for row, mode in enumerate(("direct", "delay", "fast", "retry", "cancel")):
            if mode == "retry":
                click()
                b.until("first window", lambda s: len(s["tabs"]) == 2 and b.tab["title"] == "Choose direct")
                b.ask("show 0")
                b.until("back to site", lambda s: s["active"] == 0)
            click(row)
            if mode not in ("fast", "cancel"):
                b.until("provider " + mode, lambda s: len(s["tabs"]) == 2 and any(
                    t["title"] == "Choose " + mode for t in s["tabs"]))
                assert b.tab["title"] == "Choose " + mode, ("provider behind", mode)
                assert b.eval("!!window.opener && document.visibilityState === 'visible' && document.querySelector('button').offsetHeight > 0")
                click()
            b.until("return " + mode, lambda s: len(s["tabs"]) == 1 and s["tabs"][0]["title"] == mode)
            assert b.state["closed"] == closed
            assert not b.tab["crashed"]
            print("private" if private else "normal", mode, flush=True)
        assert "/delay" in carry and "/fast" in carry
        click(5)
        b.until("open provider", lambda s: len(s["tabs"]) == 2 and b.tab["title"] == "Choose idle")
        b.ask("show 0")
        b.until("a background navigation", lambda s: any(t["title"] == "Choose quiet" for t in s["tabs"]))
        assert b.state["active"] == 0, "a timer must not bring a popup to the front"
        print("Background navigation stayed behind", flush=True)


if __name__ == "__main__":
    seat = Seat()
    pages, buttons = {}, {}
    with site({"/": lambda _: pages["/"]}, host="127.0.0.2") as (app, _), \
         site({"/embed": lambda _: buttons["/embed"], **{"/" + m: CHOICE.replace("MODE", m)
             for m in ("direct", "delay", "fast", "retry", "idle", "quiet")}}, host="127.0.0.3") as (provider, _), \
         site({"/" + m: (302, {"Location": provider + "/" + m}, "") for m in
               ("direct", "delay", "fast", "retry", "idle")}, host="127.0.0.4") as (broker, log):
        pages["/"] = (200, {"Cross-Origin-Opener-Policy": "same-origin-allow-popups"}, PAGE.replace("PROVIDER", provider))
        buttons["/embed"] = EMBED.replace("SITE", app).replace("BROKER", broker)
        for private in (False, True):
            check(seat, app, log, private)
