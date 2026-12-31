"""Check embedded HTTPS sessions with WebKit's real network process and sandbox."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import ssl
import sys
import threading
import time
from urllib.parse import urlsplit

sys.path.insert(0, "tests/ui")
from ichor import Ichor, Seat
from options import Settings

TLS = Path(os.environ["ICHOR_ROOT"]) / "tls"
IFRAME = """<title>Page</title>
<script>onmessage=e=>{if(e.origin==='{origin}')window.received=e.data}</script>
<iframe sandbox="allow-scripts allow-same-origin" src="{origin}/{action}"></iframe>"""
INSIDE = """<script>
(async () => {
    const get = async (path, credentials) => (await fetch(path, {credentials})).text();
    const before = document.cookie;
    document.cookie = "action=save; Secure; SameSite=None; Partitioned; Path=/";
    document.cookie = "other=bad; Secure; SameSite=None; Path=/";
    document.cookie = "__Http-forged=bad; Secure; SameSite=None; Partitioned; Path=/";
    document.cookie = "hidden=bad; Secure; SameSite=None; Partitioned; Path=/; HttpOnly";
    if (before.includes("color=blue"))
        document.cookie = "__Host-ticket=bad; Secure; SameSite=None; Partitioned; Path=/";
    const dom = document.cookie;
    const sent = await get("/echo", "include");
    const omit = await get("/ignore", "omit");
    const after = await get("/echo", "include");
    parent.postMessage({before, dom, sent, omit, after, enabled: navigator.cookieEnabled}, "*");
})();
</script>"""


@contextmanager
def https(host, respond):
    log = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            cookie = self.headers.get("Cookie", "")
            log.append((path, cookie))
            body, headers = respond(path, cookie)
            self.send_response(302 if "Location" in dict(headers) else 200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body.encode())

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(TLS / "cert", TLS / "key")
    with ThreadingHTTPServer((host, 0), Handler) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        try:
            yield f"https://{host}:{server.server_port}", log
        finally:
            server.shutdown()
            thread.join()


def embed(path, cookie):
    suffix = "; Secure; Path=/; SameSite=None; Partitioned"
    if path in ("/one", "/two"):
        return "", [
            ("Set-Cookie", "__Host-ticket=" + path[1:] + suffix + "; HttpOnly"),
            ("Set-Cookie", "color=blue; Secure; Path=/; SameSite=None; pArTiTiOnEd"),
            ("Set-Cookie", "ad=bad; Path=/; Secure; SameSite=None"),
            ("Set-Cookie", "bad=Partitioned; Path=/; Secure; SameSite=None"),
            ("Set-Cookie", "insecure=bad; Path=/; SameSite=None; Partitioned"),
            ("Set-Cookie", "strict=bad; Path=/; Secure; SameSite=Strict; Partitioned"),
            ("Set-Cookie", "conflict=bad" + suffix + "; SameSite=invalid"),
            ("Set-Cookie", "empty=bad; Path=/; Secure; SameSite=None; Partitioned=false"),
            ("Set-Cookie", "bad name=x" + suffix),
            ("Set-Cookie", "__Host-invalid=bad; Secure; SameSite=None; Partitioned"),
            ("Set-Cookie", "__Host-Http-invalid=bad" + suffix),
            ("Set-Cookie", "wrong=bad; Path=/else; Secure; SameSite=None; Partitioned"),
            ("Location", "/inside"),
        ]
    if path == "/inside":
        return INSIDE, []
    if path == "/expire":
        return "", [("Set-Cookie", "color=gone" + suffix + "; Max-Age=0"), ("Location", "/inside")]
    if path == "/ignore":
        return cookie, [("Set-Cookie", "ignored=bad" + suffix)]
    if path == "/first":
        return "<title>First party</title>", [("Set-Cookie", "first=personal; Secure; SameSite=None; Path=/")]
    return cookie, []


def tokens(line):
    return set(line.split("; ")) if line else set()


def visit(b, url, ticket=None, color=False, saved=False):
    b.ask("open " + url)
    b.loaded()
    b.until("frame reply", lambda _: b.eval("!!window.received"))
    result = b.eval("received")
    before = {"color=blue"} if color else set()
    if saved:
        before.add("action=save")
    assert result["enabled"] and tokens(result["before"]) == before, result
    visible = before | {"action=save"}
    assert tokens(result["dom"]) == visible, result
    expected = visible | ({"__Host-ticket=" + ticket} if ticket else set())
    assert tokens(result["sent"]) == tokens(result["after"]) == expected, result
    assert not result["omit"], result


def exercise(seat, frame, requests, a, b, hops):
    with Ichor(frame + "/first") as browser:
        browser.loaded()
        assert browser.eval("document.cookie") == "first=personal"
        visit(browser, a + "/one", "one", True)
        assert ("/one", "") in requests
        assert any(p == "/inside" and tokens(c) == {"__Host-ticket=one", "color=blue"} for p, c in requests), requests
        visit(browser, b + "/two", "two", True)
        assert ("/two", "") in requests
        visit(browser, a + "/cross", "one", True, True)
        assert ("/hop", "") in hops, hops
        visit(browser, a + "/expire", "one", False, True)
        visit(browser, b + "/inside", "two", True, True)
        browser.ask("show 0")
        assert browser.eval("document.cookie") == "first=personal"
        with Settings(browser, seat) as settings:
            settings.section("Privacy")
            settings.click("Signed")
            time.sleep(.5)
            seat.press("tab")
            seat.press("enter")
        browser.until("cookies cleared", lambda _: browser.eval("document.cookie") == "")
        visit(browser, a + "/inside")
        visit(browser, b + "/inside")
        visit(browser, a + "/one", "one", True, True)
    # No embedded credentials persist between browser sessions.
    with Ichor("--private", a + "/inside") as private:
        private.loaded()
        private.until("private reply", lambda _: private.eval("!!window.received"))
        assert private.eval("received.before === '' && received.sent === 'action=save'")
    with Ichor(frame + "/first") as browser:
        browser.loaded()
        visit(browser, a + "/inside")


if __name__ == "__main__":
    seat = Seat()

    def redirect(path, cookie):
        if path == "/cross":
            return "", [("Location", other + "/hop")]
        return embed(path, cookie)

    def page(path, _):
        return IFRAME.replace("{origin}", frame).replace("{action}", path[1:]), []

    def hop(path, _):
        return "", [("Location", frame + "/inside")]

    with https("127.0.0.2", redirect) as (frame, requests), https("127.0.0.4", hop) as (other, hops):
        with https("127.0.0.1", page) as (a, _), https("127.0.0.3", page) as (b, _):
            exercise(seat, frame, requests, a, b, hops)
    print("HTTPS redirects, HttpOnly, credential omission, site isolation, clearing, expiry and restart passed")
