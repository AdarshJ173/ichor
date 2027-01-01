"""Downloads that wait and go on: after a click, after a restart, after a crash, after the connection broke. Never a mix of two versions."""
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import re
import signal
import threading
import time

from ichor import Ichor, Seat

MB = 1_000_000
FOLDER = Path(os.environ["HOME"]) / "Downloads"
PROFILE = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
RUNNING, DONE, FAILED, STOPPED, PAUSED = 1, 2, 3, 4, 6
OLD, NEW = random.Random(1).randbytes(24 * MB), random.Random(2).randbytes(24 * MB)
SMALL = OLD[:3 * MB // 2]


class Server(BaseHTTPRequestHandler):
    """Every connection gets 1 MB/s. `mood` says what the server does from now on with a path."""
    protocol_version = "HTTP/1.1"
    lock = threading.Lock()
    asked, sent, now, mood = {}, {}, {}, {}
    fast = False

    def log_message(self, *_):
        pass

    def reply(self, status, body, **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        name = self.path.strip("/")
        if not name:
            self.reply(200, b"<title>Start</title>", Content_Type="text/html")
            return
        with self.lock:
            self.asked[name] = self.asked.get(name, 0) + 1
            self.now[name] = self.now.get(name, 0) + 1
        try:
            self.answer(name)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        finally:
            with self.lock:
                self.now[name] -= 1

    def answer(self, name):
        mood = self.mood.get(name)
        if mood == "gone":
            self.reply(404, b"no")
            return
        if mood == "sign in":
            self.reply(200, b"<title>Who are you?</title>", Content_Type="text/html")
            return
        if mood == "down":
            raise ConnectionResetError
        body, tag = (NEW, '"new"') if mood == "changed" else (OLD, '"old"')
        if name.startswith("small"):
            body = SMALL
        span = re.match(r"bytes=(\d+)-(\d*)$", self.headers.get("Range", ""))
        if self.headers.get("If-Range", tag) != tag:
            span = None
        start, end = (int(span[1]), int(span[2] or len(body) - 1)) if span else (0, len(body) - 1)
        self.send_response(206 if span else 200)
        if span:
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(body)}")
        self.send_header("Content-Type", "application/octet-stream")
        if name != "small-plain.bin":
            self.send_header("ETag", tag)
            self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end + 1 - start))
        self.end_headers()
        began, at = time.monotonic(), start
        while at <= end:
            if self.mood.get(name) == "down":
                raise ConnectionResetError
            piece = body[at:min(at + 25_000, end + 1)]
            self.wfile.write(piece)
            at += len(piece)
            with self.lock:
                self.sent[name] = self.sent.get(name, 0) + len(piece)
            rate = 300_000 if name.startswith("small") else 250_000 if name.startswith("quit") else 100_000 if name.startswith("crash") else MB
            if not self.fast:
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


def here(name):
    return sorted(p.name for p in FOLDER.iterdir() if p.name.startswith(name)) if FOLDER.is_dir() else []


def row(state, name):
    return next((f for f in state["files"] if f["name"] == name), None)


def begin(b, name, enough, ours=None):
    seat.press("shift")
    b.eval(f"location.href = '/{name}'")
    return row(b.until(f"{name} on its way", lambda s: (f := row(s, name)) and f["got"] >= enough and (ours is None or (f["ours"] and f["lanes"] > 1))), name)


def shelf(b, open):
    if b.state["files_open"] != open:
        seat.press("ctrl+j")
        b.until("list", lambda s: s["files_open"] == open)
        time.sleep(.3)


def press(b, name, part):
    shelf(b, True)
    seat.click(*b.where(row(b.state, name), part))


def state(b, name, wanted, seconds=20):
    return row(b.until(f"{name} in state {wanted}", lambda s: (f := row(s, name)) and f["state"] == wanted, seconds), name)


def quiet(name):
    end = time.monotonic() + 4
    while Server.now.get(name):
        assert time.monotonic() < end, f"{name} still comes over {Server.now[name]} connections"
        time.sleep(.05)


def whole(b, name, body):
    f = state(b, name, DONE, 30)
    got = (FOLDER / name).read_bytes()
    assert hashlib.sha256(got).digest() == hashlib.sha256(body).digest(), f"{name} arrived damaged, first at {next((i for i in range(len(body)) if got[i:i + 1] != body[i:i + 1]), None)}"
    assert here(name) == [name], here(name)
    extra = Server.sent[name] - len(body)
    return f, extra


seat = Seat()
with serving() as url:
    with Ichor(url + "/") as b:
        b.loaded()
        # Over several connections, and while only the engine works on it.
        for name, enough, ours, body in (("big.bin", 4 * MB, True, OLD), ("small.bin", 300_000, None, SMALL)):
            begin(b, name, enough, ours)
            press(b, name, "hold")
            f = state(b, name, PAUSED)
            quiet(name)
            assert here(name) == [name + ".ichorpart"] and enough <= f["got"] < len(body) and f["note"].startswith("Paused"), (here(name), f)
            b.shot(f"{os.environ.get('PICTURES', '/tmp')}/paused.png") if "PICTURES" in os.environ else None
            asked = Server.asked[name]
            time.sleep(.6)
            assert Server.asked[name] == asked and row(b.state, name)["got"] == f["got"]
            press(b, name, "hold")
            f, extra = whole(b, name, body)
            assert extra < 2.5 * MB, f"{name}: {extra} bytes came twice"
            print(f"{name}: paused and went on, {extra:,} bytes came twice", flush=True)

        # Broken off by the server, which then stays away for a while. Nothing is lost.
        begin(b, "broken.bin", 4 * MB, True)
        Server.mood["broken.bin"] = "down"
        f = state(b, "broken.bin", PAUSED, 30)
        assert "Broke off" in f["note"] and here("broken.bin") == ["broken.bin.ichorpart"], f
        # It answers again, but with something else. What is here stays.
        for mood, words in (("gone", "hand it out"), ("down", "No answer"), ("sign in", "hand it out"), ("changed", "another file")):
            Server.mood["broken.bin"] = mood
            press(b, "broken.bin", "hold")
            f = row(b.until(f"{mood}: {words}", lambda s: words in row(s, "broken.bin")["note"]), "broken.bin")
            assert f["state"] == PAUSED and here("broken.bin") == ["broken.bin.ichorpart"] and f["got"] > 3 * MB, (mood, f, here("broken.bin"))
        Server.mood.clear()
        press(b, "broken.bin", "hold")
        whole(b, "broken.bin", OLD)

        # It really changed: from the beginning, and nothing of the old one in it.
        begin(b, "changed.bin", 4 * MB, True)
        press(b, "changed.bin", "hold")
        state(b, "changed.bin", PAUSED)
        Server.mood["changed.bin"] = "changed"
        press(b, "changed.bin", "hold")
        b.until("another file", lambda s: "another file" in row(s, "changed.bin")["note"])
        press(b, "changed.bin", "again")
        whole(b, "changed.bin", NEW)
        # Taken out of the list while it waits: gone from the folder too.
        begin(b, "unwanted.bin", 2 * MB, True)
        press(b, "unwanted.bin", "hold")
        state(b, "unwanted.bin", PAUSED)
        press(b, "unwanted.bin", "no")
        b.until("out of the list", lambda s: not row(s, "unwanted.bin"))
        assert not here("unwanted.bin"), here("unwanted.bin")
        print("Broken off, refused, changed and unwanted passed", flush=True)

        # Ichor closes: one runs over several connections, one in the engine, one waits because the person said so.
        begin(b, "waits.bin", 2 * MB, True)
        press(b, "waits.bin", "hold")
        state(b, "waits.bin", PAUSED)
        shelf(b, False)
        # One in a private tab, which leaves nothing at all.
        seat.press("ctrl+shift+n")
        time.sleep(.4)
        seat.type(url + "/")
        seat.press("enter")
        b.until("a private tab", lambda s: s["tabs"][s["active"]]["ephemeral"] and not s["tabs"][s["active"]]["loading"])
        begin(b, "secret.bin", 2 * MB, True)
        press(b, "secret.bin", "hold")
        state(b, "secret.bin", PAUSED)
        shelf(b, False)
        # Back to the ordinary tab, for the two that are running.
        seat.press("ctrl+2")
        b.until("the ordinary tab", lambda s: not s["tabs"][s["active"]]["ephemeral"])
        begin(b, "quit.bin", 2 * MB, True)
        begin(b, "small-quit.bin", 200_000)
        seat.press("ctrl+q")
        b.process.wait(8)
    for name in ("waits.bin", "quit.bin", "small-quit.bin"):
        assert here(name) == [name + ".ichorpart"], here(name)
    assert not here("secret") and "secret" not in (PROFILE / "downloads.json").read_text(), here("secret")
    for name in ("quit.bin", "small-quit.bin", "waits.bin"):
        quiet(name)

    with Ichor(url + "/") as b:
        for name, body in (("quit.bin", OLD), ("small-quit.bin", SMALL)):
            _, extra = whole(b, name, body)
            assert extra < 3 * MB, f"{name}: {extra} bytes came twice"
            print(f"{name}: went on by itself after a restart, {extra:,} bytes came twice", flush=True)
        assert row(b.state, "waits.bin")["state"] == PAUSED
        press(b, "waits.bin", "hold")
        whole(b, "waits.bin", OLD)
        shelf(b, False)
        # A sudden end, without a word.
        begin(b, "crash.bin", 2 * MB, True)
        begin(b, "small-crash.bin", 200_000)
        begin(b, "small-plain.bin", 100_000)
        time.sleep(3.5)
        before = {name: row(b.state, name)["got"] for name in ("crash.bin", "small-crash.bin")}
        os.killpg(b.process.pid, signal.SIGKILL) if os.getpgid(b.process.pid) == b.process.pid else b.process.kill()
        b.process.wait()
    for name in ("crash.bin", "small-crash.bin"):
        quiet(name)
    with Ichor(url + "/") as b:
        kept = row(b.state, "crash.bin")["got"]
        # Three seconds of work are the most that may be lost.
        assert before["crash.bin"] < len(OLD) and kept > before["crash.bin"] / 3 and kept > 2 * MB, (before, kept)
        Server.fast = True
        # The small one was with the engine, which leaves nothing. It comes again by itself.
        for name, body in (("crash.bin", OLD), ("small-crash.bin", SMALL)):
            whole(b, name, body)
        print(f"After a sudden end: went on with {kept:,} of {before['crash.bin']:,} bytes, and a small one came again", flush=True)
        # This server names no version, so nobody can know whether the rest would fit.
        assert row(b.state, "small-plain.bin")["state"] == FAILED and not here("small-plain.bin"), (row(b.state, "small-plain.bin"), here("small-plain.bin"))
print("Pause, broken connection, changed file, restart, sudden end and private tabs passed")
