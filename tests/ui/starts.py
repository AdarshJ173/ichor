"""A video with sound starts by itself when somebody opens its own address in front: by typing it, by a click on a link on
another site, in a new window, or through a short address. Not behind other tabs, not because a page went there on its own,
not in a tab that came back after a restart, and nowhere but on a video's own address."""
import os
import subprocess
import time

from fixture import site
from ichor import MIDDLE, Ichor, Seat

FILM = subprocess.check_output(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15:duration=8", "-f", "lavfi", "-i",
                                "sine=frequency=330:duration=8", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart+frag_keyframe+empty_moov", "-f", "mp4", "-"])
WATCH = """<title>Film</title><video id=v src=/film.mp4 width=320></video><script>v.play().then(() => window.came = 'plays', e => window.came = e.name)</script>"""
LINKS = """<title>Links</title><style>a{position:absolute;left:20px;font:30px sans-serif}</style><a style="top:20px" href="http://www.youtube.com/watch?v=1">here</a>
<a style="top:100px" href="http://www.youtube.com/watch?v=2" target=_blank>new</a><a style="top:180px" href="http://youtu.be/3">short</a><a style="top:260px" href="http://films.example/watch?v=4">elsewhere</a>"""
PAGES = {"/watch": WATCH, "/links": LINKS, "/film.mp4": (200, {"Content-Type": "video/mp4"}, FILM), "/3": (302, {"Location": "http://www.youtube.com/watch?v=3"}, ""),
         "/goes": "<title>Goes</title><script>setTimeout(() => location = 'http://www.youtube.com/watch?v=5', 300)</script>"}

if __name__ == "__main__":
    keys = Seat()
    with site(PAGES) as (proxy, _):
        os.environ.update(http_proxy=proxy, https_proxy=proxy, GIO_USE_PROXY_RESOLVER="libproxy")
        front = lambda s: s["tabs"][s["active"]]

        def came(b, number, wanted, what):
            b.until(what, lambda s: f"watch?v={number}" in front(s)["url"] and b.eval("window.came || ''") != "", 10)
            said = b.eval("window.came")
            print(f"{what}: {said}", flush=True)
            assert said == wanted, (what, said)

        def links(b, line, *button):
            b.ask("open http://links.example/links")
            b.until("the links", lambda s: front(s)["title"] == "Links" and not front(s)["loading"])
            time.sleep(.3)
            left, top, *_ = b.bounds(b.tab, "view")
            keys.click(left + 45, top + line, *button)

        with Ichor("http://links.example/links") as b:
            b.until("the links", lambda s: front(s)["title"] == "Links")
            keys.press("ctrl+l"); keys.type("http://www.youtube.com/watch?v=0"); keys.press("enter")
            came(b, 0, "plays", "typed")
            links(b, 40)
            came(b, 1, "plays", "a click on another site")
            links(b, 200)
            came(b, 3, "plays", "a short address")
            links(b, 120)
            came(b, 2, "plays", "a new window")
            links(b, 280)
            came(b, 4, "NotAllowedError", "an address that isn't known for videos")
            b.ask("open http://links.example/goes")
            came(b, 5, "NotAllowedError", "a page that goes there on its own")
            known = {t["key"] for t in b.state["tabs"]}
            links(b, 40, MIDDLE)
            behind = lambda s: [t for n, t in enumerate(s["tabs"]) if t["key"] not in known and n != s["active"] and "watch?v=1" in t["url"]]
            b.until("a tab behind", lambda s: behind(s) and not behind(s)[0]["loading"])
            time.sleep(1.5)
            assert not behind(b.state)[0]["sounds"]
            print("behind: quiet", flush=True)
            keys.press("ctrl+l"); keys.type("http://www.youtube.com/watch?v=6"); keys.press("enter")
            came(b, 6, "plays", "typed again")
            time.sleep(1.5)
        with Ichor() as b:
            came(b, 6, "NotAllowedError", "back after a restart")
    print("A video's own address starts it, and only when somebody goes there")
