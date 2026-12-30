"""Check promoted containers by host, leaving news, ordinary lists and other sites intact."""
from fixture import site
from ichor import Ichor, Seat
import os

NEWS = """<title>News</title><main id="news">Today's story about a masterclass</main>
    <div class="slick_UI"><a href="/toi/writing-masterclass">Sign up</a></div>
    <div class="slick_UI"><a href="/news/cover">Top stories</a></div>
    <div id="mutual_fund_widget"><span class="sponsored">Sponsored</span></div>
    <div id="mf_sip_perf"><span>Normal table</span></div>
    <ytd-ad-slot-renderer style="display:block">Sponsored</ytd-ad-slot-renderer>
    <ytd-video-renderer style="display:block">A video</ytd-video-renderer>"""
if __name__ == "__main__":
    keys = Seat()
    with site({"/": NEWS}) as (proxy, _):
        os.environ.update(http_proxy=proxy, https_proxy=proxy, GIO_USE_PROXY_RESOLVER="libproxy")
        for host, hide in (("timesofindia.indiatimes.com", [1]), ("moneycontrol.com", [3]),
                           ("www.youtube.com", [5]), ("another.example", [])):
            with Ichor("--private", "http://" + host + "/") as b:
                b.loaded()
                hidden = "[...document.body.children].flatMap((e,i)=>getComputedStyle(e).display==='none'?[i]:[])"
                b.until("only sponsored containers hidden on " + host, lambda _: b.eval(hidden) == hide)
                if hide:
                    keys.press("ctrl+shift+e")
                    b.until("pause on " + host, lambda _: b.eval(hidden) == [])
    print("Ad-only carousels, fund promos and YouTube ad slots hidden by host. Ordinary content and pause preserved.")
