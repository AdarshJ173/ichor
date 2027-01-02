"""The sync server as a device sees it: opening, waiting for news, two devices at once, going back in time, and leaving."""
import http.client
import json
import os
import subprocess
import tempfile
import threading
import time

ACCOUNT, TOKEN = "a" * 24, "t" * 44
BINARY = os.path.join(os.environ.get("CARGO_TARGET_DIR") or os.path.join(os.path.dirname(__file__), "..", "sync", "target"), "release", "ichor-sync")


def call(port, method, path, body=None, token=TOKEN, **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=70)
    c.request(method, path, json.dumps(body) if body is not None else None,
              {"Authorization": f"Bearer {ACCOUNT}.{token}", "Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}})
    r = c.getresponse()
    text = r.read().decode()
    return r.status, json.loads(text) if text.startswith("{") else text


def item(name, base, data):
    return {"id": name.ljust(22, "x"), "base": base, "data": data}


def start(folder, *more):
    server = subprocess.Popen([BINARY, "--file", folder + "/sync.db", "--on", "127.0.0.1:0", *more], stdout=subprocess.PIPE, text=True)
    return server, int(server.stdout.readline().rsplit(":", 1)[1])


with tempfile.TemporaryDirectory(prefix="ichor-sync-") as folder:
    server, port = start(folder)
    try:
        assert call(port, "GET", "/v1/items")[0] == 401
        assert call(port, "PUT", "/v1/account")[0] == 204 and call(port, "PUT", "/v1/account")[0] == 204
        assert call(port, "PUT", "/v1/account", token="u" * 44)[0] == 401
        # One computer waits. What the other one writes reaches it at once.
        heard = []
        waiting = threading.Thread(target=lambda: heard.append((call(port, "GET", "/v1/items?since=0&wait=40"), time.monotonic())))
        waiting.start()
        time.sleep(.5)
        assert not heard
        wrote = time.monotonic()
        status, w = call(port, "POST", "/v1/items", {"items": [item("task", 0, "sealed")]})
        assert status == 200 and w["done"][0]["seq"] == 1 and not w["clash"], w
        waiting.join(5)
        (status, news), when = heard[0]
        assert status == 200 and news["items"][0]["data"] == "sealed" and when - wrote < .5, (news, when - wrote)
        # Nothing new: the answer comes when the time is over, not before.
        began = time.monotonic()
        status, news = call(port, "GET", "/v1/items?since=1&wait=1")
        assert news == {"seq": 1, "more": False, "items": []} and time.monotonic() - began > .9
        # Twenty devices take the same task at the same moment. Exactly one gets it.
        got = []
        many = [threading.Thread(target=lambda n=n: got.append(call(port, "POST", "/v1/items", {"items": [item("task", 1, f"mine{n}")]})[1])) for n in range(20)]
        [t.start() for t in many], [t.join() for t in many]
        assert sum(len(g["done"]) for g in got) == 1 and sum(len(g["clash"]) for g in got) == 19, got
        before = int(time.time())
        time.sleep(1.1)
        call(port, "POST", "/v1/items", {"items": [item("task", 2, "ruined")]})
        assert call(port, "GET", f"/v1/items?at={before}")[1]["items"][0]["data"].startswith("mine")
        assert call(port, "POST", "/v1/items", {"items": [item("bad id!", 0, "x")]})[0] == 400
        assert call(port, "POST", "/v1/items", {"items": [item("big", 0, "x" * 300_000)]})[0] == 400
        assert call(port, "DELETE", "/v1/account")[0] == 400
        # It is all there after a restart, and a closed server takes nobody new.
        server.kill()
        server.wait()
        server, port = start(folder, "--closed")
        assert call(port, "GET", "/v1/items")[1]["items"][0]["data"] == "ruined" and call(port, "PUT", "/v1/account")[0] == 204
        ACCOUNT = "b" * 24
        assert call(port, "PUT", "/v1/account")[0] == 401
        ACCOUNT = "a" * 24
        assert call(port, "DELETE", "/v1/account", x_delete_everything="yes")[0] == 204
        assert call(port, "GET", "/v1/items")[0] == 401
        server.terminate()
        server.wait()
        assert b"ruined" not in b"".join(open(os.path.join(folder, f), "rb").read() for f in os.listdir(folder)), "deleted means gone from the disk"
    finally:
        server.kill()
print("Opening, waiting, twenty at once, the past, a restart, a closed server and leaving passed")
