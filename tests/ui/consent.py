"""Sign-in and consent choices are not adverts. Keep both, even when inserted late."""
from fixture import site
from ichor import Ichor, Seat

PAGE = """<!doctype html><title>Choices</title>
<div id="credential_picker_container"></div>
<section id="cookie-banner"><button id="refuse">Reject optional cookies</button></section>
<div class="ad-wrapper">Advert</div><script src="/ads.bundle.js"></script>
<script>
const send = e => document.title = e.data;
addEventListener('message', send);
document.querySelector('#refuse').onclick = () => document.title = 'Refused';
setTimeout(() => {
    const frame = document.createElement('iframe');
    frame.id = 'credential_picker_iframe';
    frame.src = 'OTHER/choice';
    document.querySelector('#credential_picker_container').appendChild(frame);
    const consent = document.createElement('div');
    consent.id = 'onetrust-banner-sdk';
    consent.textContent = 'Choose';
    document.body.appendChild(consent);
    const ad = document.createElement('div');
    ad.className = 'ad-wrapper--sidebar';
    document.body.appendChild(ad);
}, 100);
</script>"""
CHOICE = """<style>body{margin:0}button{width:100%;height:60px}</style>
<button onclick="parent.postMessage('Provider chosen','*')">Continue</button>"""


if __name__ == "__main__":
    seat = Seat()
    with site({"/choice": CHOICE}, host="127.0.0.3") as (provider, visits), \
         site({"/": PAGE.replace("OTHER", provider), "/ads.bundle.js": ""}, host="127.0.0.2") as (url, requests), \
         Ichor(url) as b:
        b.loaded()
        b.until("late ad filtered", lambda _: "/choice" in visits and b.eval(
            "document.querySelector('.ad-wrapper--sidebar')?.getBoundingClientRect().height === 0"))
        visible = b.eval("""['#credential_picker_container','#credential_picker_iframe','#cookie-banner',
            '#onetrust-banner-sdk','.ad-wrapper'].map(s=>document.querySelector(s).getBoundingClientRect().height>0)""")
        assert visible == [True, True, True, True, False], visible
        assert "/ads.bundle.js" not in requests
        assert b.tab["title"] == "Choices", "no choice belongs to the browser"
        x, y, _, _ = b.bounds(b.tab, "view")
        for selector, title in [("iframe", "Provider chosen"), ("#refuse", "Refused")]:
            left, top = b.eval(f"""(()=>{{ const r=document.querySelector('{selector}').getBoundingClientRect();
                return [r.left+20, r.top+10] }})()""")
            seat.click(x + left, y + top)
            b.until(title, lambda _: b.tab["title"] == title)
        print("Sign-in iframe and cookie choices usable, no automatic agreement, ad and network rules still active")
