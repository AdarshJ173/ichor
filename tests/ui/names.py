"""The bar names the page that is there. A page on its way to another site stays under its own name until that site answers."""
import os
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if not (Path(os.environ["ICHOR_ROOT"]) / "tls").exists():
    os.execv("tests/engine/https.sh", ["https.sh", sys.executable, *sys.argv])

import links
from ichor import Ichor, Seat

PAGE = """<title>Sign in</title><style>body{margin:0;font:20px sans-serif}input,a,button{position:absolute;left:20px;width:300px;height:40px}</style>
<input id=field style='top:20px'><a id=mail href='mailto:x@example.org' style='top:80px'>mail</a>
<button style='top:140px' onclick="w = window.open('/away'); w.document.write('<title>Fake</title><h1>Fake</h1>')">window</button>
<button style='top:200px' onclick="window.open('/away')">honest window</button>"""


class Site(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, host, pages):
        tls = Path(os.environ["ICHOR_ROOT"]) / "tls"
        outer = self

        class Answer(BaseHTTPRequestHandler):
            def do_GET(self):
                code, headers, body = pages(self.path)
                self.send_response(code)
                for name, value in {"Content-Type": "text/html", **headers}.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body.encode())
                except OSError:
                    pass

            def log_message(self, *_):
                pass
        super().__init__((host, 0), Answer)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(tls / "cert", tls / "key")
        self.socket = context.wrap_socket(self.socket, server_side=True)
        self.name = f"{host}:{self.server_port}"
        self.url = f"https://{self.name}"
        threading.Thread(target=self.serve_forever, args=(.05,), daemon=True).start()


late = threading.Event()


def slow(_):
    late.wait(20)
    return 200, {}, "<title>The bank</title>Welcome"


note = links.handler()
bank = Site("localhost", slow)
other = Site("127.0.0.2", lambda _: (200, {}, "<title>Other</title>Other"))


def evil_pages(path):
    if path.startswith("/away"):
        return 302, {"Location": bank.url + "/"}, ""
    return 200, {}, PAGE


evil = Site("127.0.0.1", evil_pages)
seat = Seat()
bar = lambda b: b.words("address")


def on_page(b, x, y):
    left, top, *_ = b.bounds(b.tab, "view")
    seat.click(left + x, top + y)


with Ichor(evil.url + "/") as b:
    b.loaded()
    b.until("a verified name", lambda _: evil.name in bar(b) and "Secure" in bar(b))

    # It sends itself to its own address, which leads to a site that takes its time. The old page is still the one in use.
    b.eval("setTimeout(() => { location.href = '/away' }, 30); 1")
    b.until("on its way", lambda s: s["tabs"][0]["loading"])
    time.sleep(.6)
    assert b.eval("location.host") == evil.name, "the old page has to be there still"
    assert evil.name in bar(b) and bank.name not in bar(b) and "Secure" in bar(b), bar(b)
    assert b.tab["url"] == evil.url + "/", b.tab["url"]

    # The question before another app opens names the page that asks, and Enter alone doesn't say yes.
    on_page(b, 60, 100)
    b.until("asked", lambda _: "wants to open a link" in b.words())
    assert "127.0.0.1" in b.words() and "localhost" not in b.words(), b.words()
    time.sleep(.6)
    seat.press("enter")
    b.until("answered", lambda _: "wants to open a link" not in b.words())
    time.sleep(.3)
    assert not note.exists(), "the Enter key opened another app"

    # What the person asked for is named at once, but never as if it had been checked.
    seat.press("ctrl+l")
    seat.type(bank.url + "/typed")
    seat.press("enter")
    b.until("named early", lambda _: bank.name in bar(b))
    assert "Secure" not in bar(b) and b.eval("location.host") == evil.name, bar(b)
    b.until("it set out", lambda s: s["tabs"][0]["loading"])
    seat.press("esc")

    # That load is given up for one of the page's own: back to the name of the page that is there.
    b.eval("setTimeout(() => { location.href = '/away?again' }, 30); 1")
    b.until("its own name again", lambda _: evil.name in bar(b) and "Secure" in bar(b))

    # And once the site answers it has its name.
    late.set()
    b.until("the bank", lambda s: s["tabs"][0]["title"] == "The bank" and bank.name in bar(b) and "Secure" in bar(b))
    assert b.tab["url"] == bank.url + "/"

    # A window that a page opened and wrote in has no name to borrow.
    late.clear()
    b.ask("open " + evil.url + "/")
    b.until("back", lambda s: s["tabs"][s["active"]]["title"] == "Sign in")
    on_page(b, 60, 160)
    b.until("a window of its own", lambda s: s["tabs"][s["active"]]["title"] == "Fake")
    assert "New page" in bar(b) and bank.name not in bar(b) and "Secure" not in bar(b), bar(b)
    seat.press("ctrl+w")
    b.until("back", lambda s: s["tabs"][s["active"]]["title"] == "Sign in")
    on_page(b, 60, 220)
    b.until("another window", lambda s: s["tabs"][s["active"]]["title"] != "Sign in" and "New page" in bar(b))
    late.set()
    b.until("named when it is there", lambda _: bank.name in bar(b) and "Secure" in bar(b))

    # A link to another site, and the way back.
    b.ask("open " + evil.url + "/")
    b.loaded()
    b.eval(f"location.href = '{other.url}/'; 1")
    b.until("other", lambda s: s["tabs"][s["active"]]["title"] == "Other" and other.name in bar(b))
    seat.press("alt+left")
    b.until("back again", lambda s: s["tabs"][s["active"]]["title"] == "Sign in" and evil.name in bar(b))
    # A page may change its own address without a load.
    b.eval("history.pushState(0, '', '/inside'); 1")
    b.until("inside", lambda s: s["tabs"][s["active"]]["url"] == evil.url + "/inside")
print("ok: the bar, the lock and the question before another app name only the page that is there")
