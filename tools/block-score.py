"""Offline host-rule coverage, not a score for a whole ad-block test page.

Feed a JSON object mapping group names to arrays of public hostnames to:
tools/headless.sh bwrap --dev-bind / / --unshare-net -- python3 tools/block-score.py BINARY

No list is bundled or added to the filters. The browser may only reach a local
HTTP proxy. Exclude hosts missing from the shield-off control rather than
counting a network error as a block. This does not test path or cosmetic rules.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit

from compare import command, terminate
from ichor import Seat

CONTROLS = ["static.reading.example", "photos.reading.example", "media.school.example",
            "account.portal.example", "forms.school.example", "updates.portal.example"]
PAGE = """<!doctype html><title>Local network checks</title><script>
(async () => {
    const hosts = HOSTS;
    for (let i = 0; i < hosts.length; i += 6)
        await Promise.allSettled(hosts.slice(i, i+6).map(host =>
            fetch('http://' + host + '/fakepage.html', {method:'HEAD',mode:'no-cors',credentials:'omit'})));
    await fetch('/done');
})();
</script>"""


def sample(binary, shield, targets):
    received, done = set(), threading.Event()
    page = PAGE.replace("HOSTS", json.dumps(targets)).encode()

    class Local(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            data = page if path == "/" else b""
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            if path == "/done":
                done.set()

        def do_HEAD(self):
            uri = urlsplit(self.path)
            if uri.path == "/fakepage.html" and uri.hostname in targets:
                received.add(uri.hostname)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    with tempfile.TemporaryDirectory(dir=os.environ["ICHOR_ROOT"]) as directory, \
         ThreadingHTTPServer(("127.0.0.1", 0), Local) as server:
        home = Path(directory)
        data = home / ".local/share"
        (data / "ichor").mkdir(mode=0o700, parents=True)
        (data / "ichor/preferences.json").write_text(json.dumps({"shield": shield, "updates": False}))
        proxy = f"http://127.0.0.1:{server.server_port}"
        env = dict(os.environ, HOME=directory, XDG_DATA_HOME=str(data), XDG_CONFIG_HOME=str(home / ".config"),
                   XDG_CACHE_HOME=str(home / ".cache"), XDG_STATE_HOME=str(home / ".local/state"),
                   http_proxy=proxy, https_proxy=proxy, no_proxy="127.0.0.1,localhost", GIO_USE_PROXY_RESOLVER="libproxy")
        thread = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        proc = subprocess.Popen(command("Ichor", home, [proxy + "/"], binary), env=env,
                                start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if not done.wait(30):
                raise RuntimeError(f"Page did not complete. Exit {proc.poll()}; {len(received)} hosts received")
        finally:
            terminate(proc)
            server.shutdown()
            thread.join()
    return received


def main():
    if not os.getenv("ICHOR_ROOT") or {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise SystemExit("Run on the hidden display with a loopback-only network namespace.")
    if len(sys.argv) != 2:
        raise SystemExit("Expected the path to the browser as the only argument.")
    groups = json.load(sys.stdin)
    if not isinstance(groups, dict) or not all(isinstance(g, list) and all(isinstance(h, str) for h in g)
                                               for g in groups.values()):
        raise SystemExit("Expected an object mapping category names to arrays of hostnames")
    hosts = [host for group in groups.values() for host in group]
    if not 1 <= len(hosts) <= 2000 or len(set(hosts + CONTROLS)) != len(hosts) + len(CONTROLS):
        raise SystemExit("Expected 1 to 2000 distinct hostnames")
    if any(len(h) > 253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", h)
           for h in hosts):
        raise SystemExit("Input must contain only hostnames, not URLs")
    binary = Path(sys.argv[1]).resolve(strict=True)
    Seat()
    baseline = sample(binary, False, hosts + CONTROLS)
    enabled = sample(binary, True, hosts + CONTROLS)
    for label, seen in (("shield off", baseline), ("shield on", enabled)):
        print(label, "neutral controls", len(seen.intersection(CONTROLS)), "/", len(CONTROLS))
    if not set(CONTROLS) <= baseline & enabled or not baseline.intersection(hosts):
        raise SystemExit("Invalid control; cannot distinguish blocks from network errors")
    for name, group in list(groups.items()) + [("All", hosts)]:
        eligible = baseline.intersection(group)
        print(name, "blocked", len(eligible - enabled), "/", len(eligible), "excluded", len(group) - len(eligible))


if __name__ == "__main__":
    main()
