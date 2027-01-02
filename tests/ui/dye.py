"""The bar above a page has the colour of the page's upper edge, and what is written on it stays readable."""
import os
import time

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

from fixture import site
from ichor import Ichor, Seat
from options import Settings

TEXT = "<p>" + "Some words about bread. " * 400
PAGES = {
    "/plain": "<title>Plain</title>" + TEXT,
    "/dark": "<title>Dark</title><body style='margin:0'><header id=h style='background:#0d1117;height:90px'></header>" + TEXT,
    "/new": "<title>New</title><body style='margin:0;background:oklch(0.5 0.2 260)'>" + TEXT,
    "/picture": "<title>Picture</title><body style='margin:0'><div style='height:90px;background:linear-gradient(90deg,red,blue)'></div>" + TEXT,
}


def light(c):
    return sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for w, v in zip((.2126, .7152, .0722), [x / 255 for x in c]))


def contrast(a, b):
    a, b = sorted((light(a), light(b)))
    return (b + .05) / (a + .05)


if __name__ == "__main__":
    seat = Seat()
    path = os.environ["ICHOR_ROOT"] + "/dye.png"
    with site(PAGES) as (url, log), Ichor() as b:
        def bar():
            """The colour of the bar, and the colour on it that differs most: the address."""
            b.shot(path)
            p = GdkPixbuf.Pixbuf.new_from_file(path)
            data, row, step = p.get_pixels(), p.get_rowstride(), p.get_n_channels()
            at = lambda x, y: tuple(data[y * row + x * step:y * row + x * step + 3])
            x, y = map(int, b.where("address"))
            ground = at(x - 190, y)
            return ground, max((at(i, j) for i in range(x - 50, x + 50) for j in range(y - 6, y + 6)), key=lambda c: contrast(c, ground))

        def becomes(want, near=2):
            for _ in range(60):
                ground, ink = bar()
                if all(abs(v - w) <= near for v, w in zip(ground, want)):
                    assert contrast(ground, ink) >= 4.5, (ground, ink)
                    return
                time.sleep(.05)
            raise AssertionError(f"the bar is {ground}, not {want}")

        for name, want in (("/plain", (255, 255, 255)), ("/dark", (13, 17, 23))):
            b.ask("open " + url + name)
            b.loaded()
            becomes(want)
        # Scrolled away from the header, and back.
        b.eval("scrollTo(0, 500)")
        becomes((255, 255, 255))
        b.eval("scrollTo(0, 0)")
        becomes((13, 17, 23))
        # An app that switches between light and dark says so on one of the two outer elements.
        b.eval("h.style.background = '#ffe08a', document.body.className = 'light'")
        becomes((255, 224, 138))
        b.ask("show 0")
        becomes((255, 255, 255))
        # However a colour is written. And where there is no one colour, the bar is that of the window.
        b.ask("open " + url + "/new")
        b.loaded()
        want = tuple(b.eval("(() => { const c = new OffscreenCanvas(1, 1).getContext('2d'); c.fillStyle = 'oklch(0.5 0.2 260)'; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3) })()"))
        becomes(want)
        b.ask("open " + url + "/picture")
        b.loaded()
        becomes((250, 250, 250))
        # Nobody has to have it.
        title = lambda name: [t["title"] for t in b.state["tabs"]].index(name)
        b.ask(f"show {title('Dark')}")
        becomes((255, 224, 138))
        with Settings(b, seat) as s:
            s.section("Look")
            s.click("Dye")
            b.until("off", lambda st: not st["prefs"]["dye"])
        becomes((250, 250, 250))
        print("plain, dark, scrolled, switched, any way to write a colour, a picture, switched off; always readable")
