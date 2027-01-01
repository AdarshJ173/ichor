"""A device at home with a certificate of its own: Ichor says so, opens it when asked to, and remembers that one
certificate. Another one in its place, a page that presses the button itself, and a site on the internet get nowhere."""
import os
from pathlib import Path
import ssl
import subprocess
import time

from fixture import site
from ichor import Ichor, Seat


def own(name):
    """A new certificate that only vouches for itself."""
    made = Path(os.environ["ICHOR_ROOT"]) / name
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-days", "2", "-noenc", "-subj", f"/CN={name}",
                    "-keyout", f"{made}.key", "-out", f"{made}.crt"], check=True, capture_output=True)
    shows = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    shows.load_cert_chain(f"{made}.crt", f"{made}.key")
    shows.num_tickets = 0  # Every connection shows the certificate.
    return shows


def front(s):
    return s["tabs"][s["active"]]


def says(b, words, seconds=8):
    b.until(words, lambda s: not front(s)["loading"] and words in b.eval("document.body?.innerText ?? ''"), seconds)


def offered(b):
    return b.eval("!!document.getElementById('anyway')")


def press(b, seat):
    """A real click on "Open anyway"."""
    time.sleep(.4)
    spot = b.eval("(() => { const r = document.getElementById('anyway').getBoundingClientRect(); return (r.x + r.width / 2) + ' ' + (r.y + r.height / 2) })()").split()
    box = b.bounds(front(b.state)["key"] * 16)
    seat.click(box[0] + float(spot[0]), box[1] + float(spot[1]))


if __name__ == "__main__":
    shows = own("router")
    own("other")
    seat, home = Seat(), Path(os.environ["ICHOR_ROOT"])
    pages = {"/": "<title>router</title>the router's own page", "/more": "<title>more</title>one page further"}
    with site(pages, tls=shows) as (url, log), site({"/": "<title>plain</title>plain"}) as (plain, _):
        far = url.replace("127.0.0.1", "[::ffff:127.0.0.1]")
        with Ichor(plain + "/") as b:
            b.loaded()
            b.eval(f"(location.href = '{url}/', 1)")
            says(b, "vouches for itself")
            assert offered(b) and not log, log
            if "PICTURES" in os.environ:
                time.sleep(.6)
                b.shot(os.environ["PICTURES"] + "/device.png")
            # No script presses this button, whatever it pretends, and no address does.
            b.eval("(document.getElementById('anyway').click(), 1)")
            b.eval("(window.webkit?.messageHandlers?.anyway?.postMessage(true), 1)")
            time.sleep(.6)
            assert "vouches for itself" in b.eval("document.body.innerText") and not log, log
            # Not accepted yet, so a reload says the same.
            seat.press("ctrl+r")
            time.sleep(1)
            says(b, "vouches for itself")
            press(b, seat)
            b.until("the router", lambda s: front(s)["title"] == "router" and front(s)["url"] == url + "/")
            # Everything else there opens at once, and the way back leads past the question.
            b.eval(f"(location.href = '{url}/more', 1)")
            b.until("another page of it", lambda s: front(s)["title"] == "more")
            seat.press("alt+left")
            b.until("back at the router", lambda s: front(s)["title"] == "router")
            seat.press("alt+left")
            b.until("back where it began", lambda s: front(s)["title"] == "plain")
            # An address on the internet can have a real certificate, so there is nothing to press.
            b.ask(f"open {far}/")
            says(b, "isn’t safe")
            assert not offered(b)
        # After a restart it opens by itself, with the same certificate only.
        n = len(log)
        with Ichor(plain + "/") as b:
            b.loaded()
            b.ask(f"open {url}/")
            b.until("the router after a restart", lambda s: front(s)["title"] == "router")
            assert len(log) > n
        shows.load_cert_chain(home / "other.crt", home / "other.key")
        n = len(log)
        with Ichor(plain + "/") as b:
            b.loaded()
            # A private tab opens it for itself and remembers nothing.
            seat.press("ctrl+shift+n")
            time.sleep(.3)
            seat.type(url + "/")
            seat.press("enter")
            says(b, "not the same as before")
            assert front(b.state)["ephemeral"] and len(log) == n
            press(b, seat)
            b.until("the router in private", lambda s: front(s)["title"] == "router")
            n = len(log)
            seat.press("ctrl+t")
            time.sleep(.3)
            seat.type(url + "/")
            seat.press("enter")
            says(b, "not the same as before")
            assert offered(b) and not front(b.state)["ephemeral"], log[n:]
            assert "/" not in log[n:], log[n:]
            press(b, seat)
            b.until("the router with its new one", lambda s: front(s)["title"] == "router")
    print("A device at home: asked once, opened, remembered, asked again about another certificate, and no way in for anyone else")
