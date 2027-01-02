"""What a site may do without asking, one site at a time under the shield: make noise, start videos by itself, and, with Ichor's
own engine, run its scripts. Other sites and the settings for all of them stay as they are."""
import os
import time

from asking import picture
from fixture import site
from ichor import Ichor, Seat
from starts import FILM

PAGE = """<!doctype html><title>Page</title><p id=p>written</p><noscript><p id=plain>for readers without scripts</p></noscript>
<a id=js href="javascript:document.title='from a link'" style="position:absolute;left:20px;top:200px;font:30px sans-serif">link</a>
<button id=b onclick="document.title='from a button'" style="position:absolute;left:20px;top:300px;font:30px sans-serif">button</button>
<video id=v muted autoplay loop src=/film.mp4 width=200 style="position:absolute;left:300px;top:200px"></video>
<iframe src="OTHER/frame" width=200 height=50></iframe>
<script>p.textContent = 'run'; document.cookie = 'ran=1'</script>"""
LOUD = """<!doctype html><title>Loud</title><style>button{position:fixed;inset:0;width:100%;font:40px sans-serif}</style><video id=v loop src=/film.mp4></video><button onclick="v.play()">play</button>"""

if __name__ == "__main__":
    seat = Seat()
    own = bool(os.environ.get("ICHOR_EXPECT_ENGINE"))
    with site({"/frame": "<p>frame</p><script>parent.postMessage('hello', '*')</script>", "/loud": LOUD, "/film.mp4": (200, {"Content-Type": "video/mp4"}, FILM)}, "127.0.0.2") as (other, _):
        pages = {"/": PAGE.replace("OTHER", other), "/loud": LOUD, "/film.mp4": (200, {"Content-Type": "video/mp4"}, FILM)}
        with site(pages) as (url, _), Ichor(url + "/") as b:
            front = lambda s: s["tabs"][s["active"]]

            def text(what):
                return b.eval(what)

            def go(where):
                b.ask("open " + where)
                b.until(where, lambda s: front(s)["url"] == where and not front(s)["loading"])

            listed = []

            def flip(kind):
                seat.click(*b.where("shield"))
                # Once asked for, the whole list stays for this site.
                if not listed:
                    listed.append(1)
                    picture(b, "house-before")
                    seat.click(*b.where("rights_more"))
                    b.where("right", kind)
                    picture(b, "house")
                seat.click(*b.where("right", kind))
                time.sleep(.3)
                seat.press("esc")
                time.sleep(.3)

            def usual(on):
                seat.press("ctrl+,")
                b.until("the settings", lambda s: front(s)["url"] == "ichor://settings" or "settings" in front(s)["url"])
                seat.click(*b.section("Tabs"))
                seat.click(*b.option("Starts"))
                b.until("for everybody", lambda s: s["prefs"]["starts"] == on)
                seat.press("ctrl+w")
                b.until("back", lambda s: front(s)["url"].startswith("http"))

            kept = lambda: {p["site"]: (p["yes"], p["no"]) for p in b.state["prefs"]["sites"]}
            b.loaded()
            b.until("the video runs", lambda s: text("String(v.currentTime > .2)") == "true")
            assert text("p.textContent") == "run"

            # No video by itself here, but one click still starts it. Elsewhere all is as before.
            flip(7)
            b.until("no video", lambda s: kept() == {url: (0, 512)} and not front(s)["loading"])
            time.sleep(1.2)
            assert text("String(v.paused) + v.currentTime") == "true0"
            go(other + "/loud")
            b.eval("v.muted = true; v.play().then(() => window.came = 'plays', e => window.came = e.name); 1")
            b.until("elsewhere", lambda s: text("window.came || ''") == "plays")
            go(url + "/loud")
            left, top, *_ = b.bounds(b.tab, "view")
            seat.click(left + 300, top + 300)
            b.until("a click", lambda s: text("String(v.currentTime > .2)") == "true")

            # The same for everybody, and this one may.
            go(url + "/")
            flip(7)
            b.until("as usual", lambda s: kept() == {})
            usual(False)
            go(url + "/")
            time.sleep(1)
            assert text("String(v.paused)") == "true"
            flip(7)
            b.until("only here", lambda s: kept() == {url: (512, 0)})
            b.until("it runs", lambda s: text("String(v.currentTime > .2)") == "true")
            usual(True)

            # A site that may make no noise is quiet at once, in the next tab too, and only there.
            go(url + "/loud")
            left, top, *_ = b.bounds(b.tab, "view")
            seat.click(left + 300, top + 300)
            b.until("loud", lambda s: front(s)["sounds"] and not front(s)["muted"])
            flip(6)
            b.until("quiet", lambda s: front(s)["muted"])
            b.ask("open " + url + "/")
            b.until("quiet from the start", lambda s: front(s)["url"] == url + "/" and front(s)["muted"])
            go(other + "/loud")
            b.until("another site", lambda s: not front(s)["muted"])
            go(url + "/")
            b.until("quiet again", lambda s: front(s)["muted"])
            seat.press("ctrl+m")
            b.until("this tab may, for now", lambda s: not front(s)["muted"])
            b.eval("location = '/loud'; 1")
            b.until("the next page", lambda s: front(s)["url"] == url + "/loud" and not front(s)["loading"])
            assert not front(b.state)["muted"]

            # Without scripts: none of the page's own run, and it shows what it has for that. Ichor's own go on.
            if own:
                go(url + "/")
                flip(8)
                b.until("plain", lambda s: kept()[url][1] & 1024 and not front(s)["loading"] and text("String(!!document.querySelector('#plain'))") == "true")
                assert text("document.querySelector('#p').textContent") == "written"
                left, top, *_ = b.bounds(b.tab, "view")
                for y in (220, 320):
                    seat.click(left + 40, top + y)
                    time.sleep(.3)
                assert front(b.state)["title"] == "Page", front(b.state)["title"]
                go(other + "/loud")
                b.eval("v.muted = true; 1")
                seat.click(left + 300, top + 300)
                b.until("scripts elsewhere", lambda s: text("String(v.currentTime > .1)") == "true")
                go(url + "/")
                assert text("document.querySelector('#p').textContent") == "written"

            go(url + "/")
            seat.click(*b.where("shield"))
            seat.click(*b.where("rights_reset"))
            seat.press("esc")
            b.until("back to normal", lambda s: kept() == {} and not front(s)["muted"] and not front(s)["loading"])
            b.until("everything runs", lambda s: text("p.textContent + String(v.currentTime > .2)") == "runtrue")
    print("Sound, videos that start by themselves" + (" and scripts" if own else "") + " are decided for one site at a time")
