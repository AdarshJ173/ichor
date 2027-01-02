"""Devices in step: Ichor against a real server and a real keyring of this test, and a second computer that is played by this
file. That one seals with code of its own (sync/vectors.py), so both only understand each other when both follow the protocol."""
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from ichor import ROOT, SETTINGS, Ichor, Seat
from logins import keyring

sys.path.insert(0, ROOT + "/sync")
import vectors  # noqa: E402

BINARY = next(p for p in (ROOT + "/build/ichor-sync", ROOT + "/sync/target/release/ichor-sync") if os.path.exists(p))
FOLDER = Path(os.environ["XDG_DATA_HOME"]) / "ichor"


class Server:
    def __init__(self, port=0):
        self.file = os.environ["ICHOR_ROOT"] + "/sync.db"
        self.run = subprocess.Popen([BINARY, "--file", self.file, "--on", f"127.0.0.1:{port}"], stdout=subprocess.PIPE, text=True)
        self.port = int(self.run.stdout.readline().rsplit(":", 1)[1])

    def stop(self):
        self.run.terminate()
        self.run.wait()


class Other:
    def __init__(self, port, code):
        self.port, self.secret, self.seq, self.all, self.versions = port, vectors.secret_of(code), 0, {}, {}

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=70)
        c.request(method, path, json.dumps(body) if body else None,
                  {"Authorization": f"Bearer {vectors.account(self.secret)}.{vectors.token(self.secret)}", "Content-Type": "application/json"})
        r = c.getresponse()
        text = r.read().decode()
        return r.status, json.loads(text) if text.startswith("{") else text

    def take(self, items):
        for i in items:
            one = json.loads(vectors.unseal(self.secret, i["id"], i["data"]))
            assert vectors.name(self.secret, one["kind"], one["key"]) == i["id"]
            self.versions[one["key"]] = i["seq"]
            self.all[one["key"]] = one

    def hear(self):
        status, a = self.call("GET", f"/v1/items?since={self.seq}")
        assert status == 200, (status, a)
        self.take(a["items"])
        self.seq = a["seq"]
        return self.all

    def until(self, what, test, seconds=8):
        end = time.monotonic() + seconds
        while not test(self.hear()):
            assert time.monotonic() < end, f"the other one never saw {what}: {self.all}"
            time.sleep(.05)
        return self.all

    def task(self, text):
        return next((t for t in self.hear().values() if not t.get("gone") and t["body"]["text"] == text), None)

    def say(self, key, rank=None, gone=False, **body):
        """Changes what it knows, or writes down something new. Returns whether the server took it."""
        old = self.all.get(key, {"kind": "task", "key": key, "rank": (1 << 39) + int(key), "body": {"text": ""}})
        new = {"kind": "task", "key": key, "at": max(int(time.time() * 1000), old.get("at", 0) + 1)}
        new |= {"gone": True} if gone else {"rank": rank or old["rank"], "body": {**old["body"], **body}}
        id = vectors.name(self.secret, "task", key)
        status, a = self.call("POST", "/v1/items", {"items": [{"id": id, "base": self.versions.get(key, 0), "data": vectors.seal(self.secret, id, json.dumps(new), os.urandom(12))}]})
        assert status == 200, (status, a)
        self.take(a["clash"])
        if a["done"]:
            self.all[key], self.versions[key] = new, a["done"][0]["seq"]
        return bool(a["done"])


def texts(s):
    return [t["text"] for t in s["tasks"]]


def words(b, key, part=3):
    return b.ask(f"words {SETTINGS + 0x1000 + b.state['options'].index(key) * 16 + part}")["words"]


def shot(b, name):
    if os.getenv("PICTURES"):
        time.sleep(.5)
        b.shot(f"{os.environ['PICTURES']}/{name}.png")


def says(b, key, part):
    end = time.monotonic() + 8
    while part not in words(b, key):
        assert time.monotonic() < end, f"{key} says {words(b, key)!r}, not {part!r}"
        time.sleep(.05)


def devices(seat, b):
    seat.press("ctrl+,")
    b.until("settings", lambda s: s["options"])
    seat.click(*b.section("Devices"))
    time.sleep(.3)


def begins(seat, b, server):
    devices(seat, b)
    seat.click(*b.option("SyncStart"))
    says(b, "SyncServer", "https://")
    seat.type("http://example.org")  # Without TLS only on this computer.
    seat.click(*b.option("SyncStart"))
    time.sleep(.3)
    assert b.state["sync"] == "off" and "https://" in words(b, "SyncServer")
    seat.click(*b.option("SyncServer"))
    seat.press("ctrl+a")
    seat.type(f"http://127.0.0.1:{server.port}")
    shot(b, "devices-off")
    seat.click(*b.option("SyncStart"))
    b.until("in step", lambda s: "2 tasks" in s["sync"])
    code = words(b, "SyncCode").split("\n")[0]
    assert len(code) == 39 and vectors.secret_of(code), code
    assert subprocess.run(["secret-tool", "lookup", "use", "sync"], capture_output=True, text=True).stdout == code
    shot(b, "devices-on")
    return code


def both_ways(seat, b, other, server):
    other.until("the tasks", lambda a: len(a) == 2)
    rye, ann = other.task("buy rye"), other.task("call ann")
    assert rye["rank"] < ann["rank"] and ann["body"]["important"], (rye, ann)
    # Nothing on the server says what it is.
    for end in ("", "-wal"):
        if os.path.exists(server.file + end):
            raw = Path(server.file + end).read_bytes()
            assert b"rye" not in raw and b"task" not in raw and other.secret not in raw
    # The other one writes, marks, moves and deletes.
    assert other.say("77", rank=rye["rank"] - 5000, text="water the plants", made=1_700_000_000)
    b.until("there", lambda s: texts(s) == ["water the plants", "buy rye", "call ann"], 3)
    assert other.say(ann["key"], rank=rye["rank"] - 90, text="call ann back", important=False)
    s = b.until("changed and moved", lambda s: texts(s) == ["water the plants", "call ann back", "buy rye"], 3)
    assert not s["tasks"][1]["important"]
    assert other.say("77", gone=True)
    b.until("deleted", lambda s: texts(s) == ["call ann back", "buy rye"], 3)
    # And what happens here gets there. What came from the other one isn't sent back to it.
    seq = other.hear() and other.seq
    time.sleep(.6)
    assert other.hear() and other.seq == seq
    seat.press("ctrl+t")
    b.until("the field", lambda s: s["field_open"])
    seat.type("/todo")
    b.until("understood", lambda s: s["hits"])
    seat.press("enter")
    number = b.until("the list", lambda s: s["tabs"][s["active"]]["url"] == "ichor:todo")["tasks"][1]["id"]
    seat.click(*b.where(0x30000000 + number * 16 + 1))
    other.until("the tick", lambda a: a[rye["key"]]["body"]["stage"] == 2)
    shot(b, "devices-todo")
    seat.press("ctrl+z")
    other.until("the undo", lambda a: a[rye["key"]]["body"]["stage"] == 0)


def one_of_them(b, other):
    """A task of Ichor's is done by one device, and only after it said so."""
    b.ask("rehearse")
    now = int(time.time())
    # The other one is about to do it. This one leaves it alone, and hears what came of it.
    assert other.say("88", text="look at the news", ichor=True, alarm=now - 5, by="other", till=now + 60)
    b.until("there", lambda s: "look at the news" in texts(s))
    time.sleep(1.2)
    assert b.ask("asked") == [] and b.state["ai"] == []
    assert other.say("88", alarm=0, how=1, said="All quiet.", by="other", till=0)
    b.until("the other one's answer", lambda s: any(t["said"] == "All quiet." for t in s["tasks"]))
    # Nobody has this one, so this device takes it, and says so before it begins.
    assert other.say("89", text="look at the weather", ichor=True, alarm=now - 5)
    ticket, _ = b.asked(6)
    theirs = other.hear()["89"]["body"]
    assert theirs["by"] not in ("", "other") and theirs["till"] > now, theirs
    b.answer(ticket, "say It stays dry.\ndone")
    other.until("the answer", lambda a: a["89"]["body"].get("said") == "It stays dry.")
    assert other.all["89"]["body"]["alarm"] == 0 and other.all["89"]["body"]["how"] == 1


def apart(seat, b, other, server):
    """The server is away for a while. Both go on, and the later change wins."""
    port = server.port
    server.stop()
    b.until("alone", lambda s: "doesn’t answer" in s["sync"], 15)
    number = next(t["id"] for t in b.state["tasks"] if t["text"] == "buy rye")
    seat.click(*b.where(0x30000000 + number * 16 + 1))
    b.until("ticked", lambda s: any(t["text"] == "buy rye" and t["stage"] == 2 for t in s["tasks"]))
    server = Server(port)
    key = other.task("buy rye")["key"]
    other.until("what was done meanwhile", lambda a: a[key]["body"]["stage"] == 2, 15)
    b.until("in step again", lambda s: "the same on all" in s["sync"])
    return server


if __name__ == "__main__":
    daemon = keyring()
    seat = Seat()
    FOLDER.mkdir(exist_ok=True, parents=True)
    (FOLDER / "preferences.json").write_text(json.dumps({"ai_consent": True, "theme": 1}))
    (FOLDER / "todo.json").write_text(json.dumps({"tasks": [{"id": 16, "text": "buy rye"}, {"id": 17, "text": "call ann", "important": True}], "view": 0, "next": 18}))
    server = Server()
    try:
        with Ichor() as b:
            assert b.state["sync"] == "off" and not (FOLDER / "sync.json").exists()
            code = begins(seat, b, server)
            other = Other(server.port, code)
            both_ways(seat, b, other, server)
            one_of_them(b, other)
            server = apart(seat, b, other, server)
            log = Path(b.log.name).read_text()
            assert "CRITICAL" not in log and "Gtk-WARNING" not in log, log
        for file in FOLDER.glob("*.json"):
            assert code not in file.read_text() and code.replace("-", "") not in file.read_text(), file
        # While Ichor is closed. And then its list is damaged: it is fetched again, and deleted nowhere.
        assert other.say("90", text="from the train")
        with Ichor() as b:
            b.until("the news", lambda s: "from the train" in texts(s))
            many = sorted(texts(b.state))
        (FOLDER / "todo.json").write_text("{broken")
        with Ichor() as b:
            b.until("all of them again", lambda s: sorted(texts(s)) == many)
            assert all(not t.get("gone") or k == "77" for k, t in other.hear().items())
            # Leaving, and coming back with the code.
            devices(seat, b)
            seat.click(*b.option("SyncState"))
            time.sleep(.5)
            seat.press("esc")  # The question goes, and its yes comes from here.
            time.sleep(.4)
            assert b.state["sync"] != "off"
            b.ask(f"click {SETTINGS + 7}")
            b.until("alone", lambda s: s["sync"] == "off")
            assert sorted(texts(b.state)) == many
            assert not subprocess.run(["secret-tool", "lookup", "use", "sync"], capture_output=True, text=True).stdout
            assert other.say("90", text="from the boat")
            seat.click(*b.option("SyncJoin"))
            seat.type(code[:-1] + ("2" if code[-1] != "2" else "3"))
            seat.press("enter")
            says(b, "SyncJoin", "whole code")
            seat.press("ctrl+a")
            seat.type(vectors.code(b"\x07" * 19).upper())
            seat.press("enter")
            says(b, "SyncJoin", "Nobody is in step")
            assert b.state["sync"] == "off"
            seat.press("ctrl+a")
            seat.type(code.replace("-", " ").upper())
            seat.press("enter")
            b.until("joined", lambda s: "the same on all" in s["sync"] and "from the boat" in texts(s))
            assert len(texts(b.state)) == len(many), texts(b.state)
            # Everything goes, for all devices, and what is here stays.
            b.ask(f"click {SETTINGS + 8}")
            b.until("off", lambda s: s["sync"] == "off")
            assert other.call("GET", "/v1/items")[0] == 401 and len(texts(b.state)) == len(many)
    finally:
        server.stop()
        daemon.terminate()
    print("Started, both ways, one device for each task, a server that was away, a lost list, leaving, joining and deleting passed")
