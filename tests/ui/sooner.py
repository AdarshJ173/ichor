"""The connection to another site is made when the button goes down on a link: not while the pointer rests on it, not to a
site the filter lists block, and not in a private tab. The page that comes next uses that same connection."""
import os
import socket
import sys
import threading
import time
from pathlib import Path

from fixture import site
from ichor import LEFT, Ichor, Seat

HOSTS = "127.0.0.1 localhost\n127.0.0.2 friend.example doubleclick.net\n"


def sealed():
    """Starts again where the two names lead to this computer, and nobody outside is asked for them."""
    root = Path(os.environ["ICHOR_ROOT"])
    (root / "hosts").write_text(HOSTS)
    (root / "nsswitch.conf").write_text("passwd: files\ngroup: files\nhosts: files\n")
    os.execvp("bwrap", ["bwrap", "--dev-bind", "/", "/", "--ro-bind", str(root / "hosts"), "/etc/hosts",
                        "--ro-bind", str(root / "nsswitch.conf"), os.path.realpath("/etc/nsswitch.conf"),
                        "env", "SEALED=1", sys.executable, *sys.argv])


def listen(met):
    """A server that notes every connection, also one nobody says anything on."""
    def talk(wire):
        while wire.recv(65536):
            body = b"<title>There</title>"
            wire.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: %d\r\n\r\n" % len(body) + body)

    def accept():
        while True:
            try:
                wire, _ = server.accept()
            except OSError:
                return
            met.append(time.monotonic())
            threading.Thread(target=talk, args=(wire,), daemon=True).start()

    server = socket.create_server(("127.0.0.2", 0))
    threading.Thread(target=accept, daemon=True).start()
    return server, server.getsockname()[1]


if __name__ == "__main__":
    if "SEALED" not in os.environ:
        sealed()
    met = []
    server, port = listen(met)
    link = "<a href='http://%s:{}/' style='position:absolute;left:0;top:%dpx;width:300px;height:80px;background:#ddd'>%s</a>".format(port)
    page = "<!doctype html><title>Here</title>" + link % ("friend.example", 0, "friend") + link % ("doubleclick.net", 100, "blocked")
    repaired = (Path(os.getenv("ICHOR_TEST_BINARY", "/none")).parent / "engine").exists()
    seat = Seat()

    def button(down):
        seat._session("NotifyPointerButton", "(ib)", LEFT, down)

    with server, site({"/": page}) as (url, _), Ichor(url + "/") as b:
        b.loaded()

        def over(y):
            left, top, _, _ = b.bounds(b.tab, "view")
            seat.move(left + 100, top + y)
            time.sleep(.4)

        over(40)
        assert not met, "Connected while the pointer only rested on the link"
        button(True)
        time.sleep(.3)
        assert len(met) == 1, f"{len(met)} connections while the button was down"
        button(False)
        b.until("the page there", lambda s: s["tabs"][s["active"]]["title"] == "There")
        assert not repaired or len(met) == 1, f"{len(met)} connections for one page"
        print("Connected at the press, and the page came over it" if repaired else "Connected at the press")

        seat.press("alt+left")
        b.until("back", lambda s: s["tabs"][s["active"]]["title"] == "Here")
        over(140)
        met.clear()
        button(True)
        time.sleep(.4)
        assert not met, "Connected early to a site the filter lists block"
        button(False)
        b.until("the page there", lambda s: s["tabs"][s["active"]]["title"] == "There")

        seat.press("ctrl+shift+n")
        time.sleep(.3)
        seat.type(url + "/")
        seat.press("enter")
        b.until("a private tab", lambda s: s["tabs"][s["active"]]["title"] == "Here")
        time.sleep(.3)
        over(40)
        met.clear()
        button(True)
        time.sleep(.4)
        assert not met, "A private tab connected early"
        button(False)
        print("Nothing early to a blocked site or from a private tab")
