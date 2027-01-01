"""Long downloads over several connections, from a real server that is slow per connection, picky, forgetful or broken."""
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import random
import re
import threading
import time

from ichor import Ichor, Seat

MB = 1_000_000
FOLDER = Path(os.environ["HOME"]) / "Downloads"
DONE, STOPPED = 2, 4
OLD, NEW = random.Random(1).randbytes(14 * MB), random.Random(2).randbytes(14 * MB)
MEDIUM = OLD[:3 * MB]


class Server(BaseHTTPRequestHandler):
    """Every connection gets 2 MB/s. What a path is called says what is wrong with it."""
    protocol_version = "HTTP/1.1"
    lock = threading.Lock()
    asked, now, peak, refused = {}, {}, {}, {}
    ranges = []
    crawl = True  # halt.bin comes slowly until somebody stopped it: at full speed it can be done before the click

    def log_message(self, *_):
        pass

    def do_GET(self):
        name = self.path.strip("/")
        if not name:
            body = b"<title>Start</title>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Set-Cookie", "key=opens; HttpOnly; Path=/")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        span = re.match(r"bytes=(\d+)-(\d*)$", self.headers.get("Range", ""))
        with self.lock:
            first = name not in self.asked
            self.asked[name] = self.asked.get(name, 0) + 1
            self.now[name] = self.now.get(name, 0) + 1
            self.peak[name] = max(self.peak.get(name, 0), self.now[name])
            crowd = self.now[name]
        try:
            self.answer(name, span, first, crowd)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        finally:
            with self.lock:
                self.now[name] -= 1

    def answer(self, name, span, first, crowd):
        if (name == "two.bin" and crowd > 2) or (name == "members.bin" and self.headers.get("Cookie") != "key=opens"):
            with self.lock:
                self.refused[name] = self.refused.get(name, 0) + 1
            self.send_response(429 if name == "two.bin" else 403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        # This file is another one from the second request on.
        body, tag = (NEW, '"new"') if name == "changed.bin" and not first else (OLD, '"old"')
        if name in ("medium.bin", "single.bin"):
            body = MEDIUM
        if self.headers.get("If-Range", tag) != tag or name == "whole.bin":
            span = None
        start, end = (int(span[1]), int(span[2] or len(body) - 1)) if span else (0, len(body) - 1)
        if name == "medium.bin" and span:
            self.ranges.append(end + 1 - start)
        self.send_response(206 if span else 200)
        if span:
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(body)}")
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("ETag", tag)
        self.send_header("Content-Length", str(end + 1 - start))
        self.end_headers()
        began, at = time.monotonic(), start
        while at <= end:
            if name == "brittle.bin" and span and at - start > 700_000:
                raise ConnectionResetError
            piece = body[at:min(at + 50_000, end + 1)]
            self.wfile.write(piece)
            at += len(piece)
            rate = 800_000 if body is MEDIUM else 300_000 if name == "halt.bin" and self.crawl else 2 * MB
            time.sleep(max(0, began + (at - start) / rate - time.monotonic()))


@contextmanager
def serving():
    class Many(ThreadingHTTPServer):
        daemon_threads, request_queue_size = True, 128

        def handle_error(self, *_):
            pass

    with Many(("127.0.0.1", 0), Server) as server:
        threading.Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


def digest(data):
    return hashlib.sha256(data).hexdigest()


with serving() as url, Ichor(url + "/") as b:
    b.loaded()
    seat = Seat()

    def ask(name):
        """Every one follows a key press, so none of them counts as pushed by the page."""
        seat.press("shift")
        b.eval(f"location.href = '/{name}'")
        b.until(f"{name} in the list", lambda s: any(f["name"] == name for f in s["files"]))

    def fetch(*names):
        """Asks for files and waits until they are here. Returns the last state of each, and the seconds."""
        began, ours = time.monotonic(), set()
        for name in names:
            ask(name)
        while True:
            files = {f["name"]: f for f in b.state["files"] if f["name"] in names}
            ours |= {n for n, f in files.items() if f["ours"]}
            if len(files) == len(names) and all(f["state"] >= DONE for f in files.values()):
                break
            assert time.monotonic() - began < 25, f"never came: {files}"
            time.sleep(.05)
        for name, f in files.items():
            path = FOLDER / name
            assert f["state"] == DONE, f
            assert digest(path.read_bytes()) == digest(MEDIUM if name == "medium.bin" else OLD), f"{name} arrived damaged: {f}"
            assert path.stat().st_mode & 0o777 == 0o600
            assert sorted(p.name for p in FOLDER.iterdir() if name in p.name) == [name], os.listdir(FOLDER)
            f["ours"] = name in ours
        return files, time.monotonic() - began

    # A short tail used to be split into thousands of tiny requests on a slow connection.
    files, elapsed = fetch("medium.bin")
    print(f"3 MB in {elapsed:.2f} s, {Server.asked['medium.bin']} requests, smallest range {min(Server.ranges, default=0)} bytes", flush=True)
    assert files["medium.bin"]["ours"] and len(Server.ranges) <= 12 and min(Server.ranges) >= 65536

    # 2 MB/s per connection: 7 seconds for one, much less for many.
    files, fast = fetch("big.bin")
    assert files["big.bin"]["ours"] and files["big.bin"]["good"] > 2, files
    assert fast < 4.5, f"{fast:.1f} s over {Server.peak['big.bin']} connections"
    assert os.getxattr(FOLDER / "big.bin", "user.xdg.origin.url").decode() == url + "/big.bin"

    # whole: knows nothing of parts and sends everything, once, so the engine finishes that alone.
    # two: stands two at a time. changed: becomes another file meanwhile, and the two may never mix.
    # brittle: its connections keep breaking. members: wants to see the sign-in.
    files, _ = fetch("whole.bin", "two.bin", "changed.bin", "brittle.bin", "members.bin")
    assert files["whole.bin"]["note"].startswith("14 MB"), files["whole.bin"]
    assert files["two.bin"]["ours"] and files["two.bin"]["most"] <= 2 and Server.refused["two.bin"] < 8, (files["two.bin"], Server.refused)
    assert files["brittle.bin"]["ours"], files["brittle.bin"]
    assert files["members.bin"]["ours"] and "members.bin" not in Server.refused, Server.refused

    # Stopped half way: nothing stays, and every connection is let go.
    ask("halt.bin")
    b.until("on several connections", lambda s: s["files"][-1]["lanes"] > 3 and s["files"][-1]["got"] > 3 * MB)
    seat.press("ctrl+j")
    s = b.until("list open", lambda s: s["files_open"])
    seat.click(*b.where(s["files"][-1], "no"))
    b.until("stopped", lambda s: s["files"][-1]["state"] == STOPPED)
    end = time.monotonic() + 3
    while Server.now["halt.bin"] or any("halt" in n for n in os.listdir(FOLDER)):
        assert time.monotonic() < end, (Server.now, os.listdir(FOLDER))
        time.sleep(.05)
    # And from the beginning again.
    Server.crawl = False
    seat.click(*b.where(b.state["files"][-1], "again"))
    b.until("here after all", lambda s: s["files"][-1]["state"] == DONE)
    assert digest((FOLDER / "halt.bin").read_bytes()) == digest(OLD)

# Same file and bandwidth, but Ichor's parallel loader is switched off at startup.
profile = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "flags.json"
profile.write_text('{"changes":[{"id":"IchorParallelDownloads","enabled":false}]}')
with serving() as url, Ichor(url + "/") as b:
    b.loaded()
    ask("single.bin")
    b.until("single request", lambda s: any(f["name"] == "single.bin" and f["state"] == DONE for f in s["files"]))
    assert Server.asked["single.bin"] == 1
    assert digest((FOLDER / "single.bin").read_bytes()) == digest(MEDIUM)
print(f"14 MB in {fast:.1f} s over {Server.peak['big.bin']} connections; small ranges, retries, refusal, cookies, cancel and single-connection flag passed")
