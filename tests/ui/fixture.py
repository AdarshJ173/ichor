"""A local origin with a request log. Never needs the public internet."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import sys
import threading
from urllib.parse import urlsplit

# First line of a program Ichor starts: it only runs when it got none of the browser's own settings for graphics drivers
# and memory pages (42 is PR_GET_THP_DISABLE).
CLEAN = """[ -z "$__EGL_VENDOR_LIBRARY_FILENAMES$VK_LOADER_DRIVERS_DISABLE$DRIRC_CONFIGDIR" ] || exit 1
[ -z "$ICHOR_ENGINE_DIR" ] || exit 1
python3 -c 'import ctypes; raise SystemExit(ctypes.CDLL(None).prctl(42, 0, 0, 0, 0))' || exit 1
"""


@contextmanager
def site(pages=None, host="127.0.0.1", tls=None):
    pages = pages or {}
    log = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            self.sent = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
            self.do_GET()

        def do_GET(self):
            log.append(self.path)
            path = urlsplit(self.path).path
            response = pages.get(path, "<title>Missing</title>")
            if callable(response):
                response = response(self)
            if isinstance(response, tuple):
                code, headers, text = response
            else:
                code, headers, text = 200, {"Content-Type": "text/html; charset=utf-8"}, response
            body = text.encode() if isinstance(text, str) else text
            self.send_response(code)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            if "Cache-Control" not in headers:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (ConnectionResetError, BrokenPipeError):
                pass

    with ThreadingHTTPServer((host, 0), Handler) as server:
        if tls:
            server.socket = tls.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
            server.handle_error = lambda *_: None  # A browser that doesn't like the certificate hangs up.
        thread = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        try:
            yield f"http{'s' if tls else ''}://{host}:{server.server_port}", log
        finally:
            server.shutdown()
            thread.join()


def sealed(*names, to="127.0.0.2"):
    """Starts the test again where these names lead to this computer, and nobody outside is asked for any."""
    if "SEALED" in os.environ:
        return
    root = os.environ["ICHOR_ROOT"]
    for name, text in (("hosts", f"127.0.0.1 localhost\n{to} {' '.join(names)}\n"), ("nsswitch.conf", "passwd: files\ngroup: files\nhosts: files\n")):
        with open(f"{root}/{name}", "w") as file:
            file.write(text)
    os.execvp("bwrap", ["bwrap", "--dev-bind", "/", "/", "--ro-bind", f"{root}/hosts", "/etc/hosts",
                        "--ro-bind", f"{root}/nsswitch.conf", os.path.realpath("/etc/nsswitch.conf"),
                        "env", "SEALED=1", sys.executable, *sys.argv])
