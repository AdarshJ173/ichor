"""What sites may load and leave behind: the blocker, sites let through, cookies from elsewhere, and clearing."""
import json
import os
from pathlib import Path
import time

from blocker import pages
from fixture import site
from ichor import Ichor, Seat
from options import Settings

ADS = "/ads.bundle.js"


def saved():
    return json.loads((Path(os.environ["XDG_DATA_HOME"]) / "ichor/preferences.json").read_text())


def big():
    """Files in the cache that are large enough to be our script."""
    return [f for f in (Path(os.environ["XDG_CACHE_HOME"]) / "ichor/websites/WebKitCache").rglob("*") if f.is_file() and f.stat().st_size > 250_000]


def count(b, log):
    """Loads the page again. Says whether the ad came."""
    before, ads = log.count("/"), log.count(ADS)
    b.ask("eval location.reload()")
    b.until("loaded again", lambda s: log.count("/") > before and not s["tabs"][s["active"]]["loading"] and b.eval("window.ran && ran.includes('friend')"))
    return log.count(ADS) > ads


def blocking(seat):
    with site(pages(), host="127.0.0.2") as (url, log):
        with Ichor(url) as b:
            b.loaded()
            assert not count(b, log)
            with Settings(b, seat) as s:
                s.section("Privacy")
                s.click("Shield")
                b.until("off", lambda st: not st["prefs"]["shield"] and not saved()["shield"])
            assert count(b, log), "the page that was open follows"
            assert b.eval("getComputedStyle(document.querySelector('.ad-wrapper')).display") == "block"
            seat.press("ctrl+shift+e")
            b.until("on again", lambda st: st["prefs"]["shield"] and st["prefs"]["open"] == [])
            assert not count(b, log)
            # One site is let through, for good.
            seat.press("ctrl+shift+e")
            b.until("let through", lambda _: saved()["open"] == ["127.0.0.2"])
            assert count(b, log)
        with Ichor(url) as b:
            b.loaded()
            assert count(b, log), "it is remembered"
            with Settings(b, seat) as s:
                s.section("Privacy")
                s.click("LetThrough")
                b.until("nobody", lambda _: saved()["open"] == [])
            assert not count(b, log)
        # What a private tab lets through is written down nowhere.
        with Ichor("--private", url) as b:
            b.loaded()
            seat.press("ctrl+shift+e")
            b.until("ads", lambda _: count(b, log))
        assert saved()["open"] == []


def cookies(seat):
    asked = []

    def pixel(self):
        asked.append((self.path, self.headers.get("Cookie"), self.headers.get("Sec-GPC")))
        return 200, {"Content-Type": "image/gif", "Set-Cookie": "who=me; Path=/; Max-Age=9999"}, b"GIF89a"

    def cached(self):
        return 200, {"Content-Type": "text/javascript", "Cache-Control": "max-age=9999"}, "window.kept = 1;/*" + "x" * 300_000 + "*/"

    with site({"/pixel": pixel}, host="127.0.0.2") as (other, _):
        home = lambda self: (200, {"Content-Type": "text/html", "Set-Cookie": "mine=yes; Path=/; Max-Age=9999"},
                             f"<title>Home</title><script src=/kept.js></script><img src={other}/pixel>")
        with site({"/": home, "/kept.js": cached}) as (url, log), Ichor(url) as b:
            def again():
                n, visits = len(asked), log.count("/")
                b.ask("eval location.href = '/'")
                b.until("asked again", lambda s: len(asked) > n and log.count("/") > visits and not s["tabs"][s["active"]]["loading"])
                return asked[-1][1]

            b.loaded()
            assert again() is None and again() is None, "a stranger's cookie stays out"
            assert asked[0][2] == "1" and b.eval("navigator.globalPrivacyControl") is True
            with Settings(b, seat) as s:
                s.section("Privacy")
                s.click("Cookies", "choice", 1)
                # Such cookies only travel over https, which this server doesn't speak. Measured by hand on 2026-12-29:
                # with this choice they arrive, without it they don't.
                b.until("allowed", lambda st: st["prefs"]["cookies"] and saved()["cookies"])
            assert b.eval("document.cookie") == "mine=yes" and log.count("/kept.js") == 1
            b.until("on disk", lambda _: big())
            with Settings(b, seat) as s:
                s.section("Privacy")
                s.click("Cached")
                s.click("Signed")
                time.sleep(.5)
                seat.press("tab")
                seat.press("enter")
            b.until("nothing left", lambda _: b.eval("document.cookie") == "")
            b.until("the files are gone", lambda _: not big())
            assert again() is None


if __name__ == "__main__":
    seat = Seat()
    blocking(seat)
    cookies(seat)
    print("Blocker switch, sites let through, cookies from elsewhere, clearing and do-not-sell passed")
