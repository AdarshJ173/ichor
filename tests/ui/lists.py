"""Real compiled rules: live replacement, clean fallback, and a local phishing warning."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import time

from fixture import site
from ichor import Ichor, Seat, ROOT
from options import Settings


def packet(data):
    return hashlib.sha256(data).digest() + data


if __name__ == "__main__":
    seat = Seat()
    root = Path(os.environ["ICHOR_ROOT"])
    published = Path(os.environ["XDG_CACHE_HOME"]) / "ichor/protection-v1/published"
    published.mkdir(mode=0o700, parents=True)
    hosts = published / "hosts.bin"
    hosts.write_bytes(packet(hashlib.sha256(b"127.0.0.3").digest()[:16]))
    hosts.chmod(0o600)
    build = Path(ROOT) / "build"
    binary = root / "ichor-driven"
    shutil.copy(build / "ichor-driven", binary)
    shutil.copytree(build / "extensions", root / "extensions")
    (root / "local.txt").write_text("/ichor-check-2026.js$script\n")
    subprocess.run([Path(ROOT) / "blocker/target/release/ichor-filter", root / "out", root / "local.txt"], check=True)
    (root / "new").write_bytes(packet((root / "out").read_bytes()))
    (root / "new").chmod(0o600)
    # A valid cache from the old policy must not override our new built-ins.
    shutil.copy(root / "new", published / "rules.bin")
    helper = root / "protection.py"
    helper.write_text("""#!/usr/bin/python3 -I
from pathlib import Path
import sys, os
assert sys.argv[1:] == ["--refresh"]
root = Path(__file__).parent
cache = Path(os.environ["XDG_CACHE_HOME"]) / "ichor/protection-v1"
(root/"new").replace(cache/"published/rules-v2.bin")
(cache/"checked").touch()
""")
    helper.chmod(0o700)
    path = "/ichor-check-2026.js"
    with site({"/": "<title>Never</title>"}, host="127.0.0.3") as (bad, seen), site({
        "/": f"""<title>Guide</title><a href="{bad}">Go</a><script>window.ran=false</script>
                   <script src="{path}"></script><script>window.finished=true</script>""",
        path: (200, {"Content-Type": "text/javascript"}, "window.ran=true"),
        "/via": (302, {"Location": bad}, "")
    }, host="127.0.0.2") as (url, log):
        with Ichor(url, binary=binary) as b:
            b.loaded()
            assert b.eval("ran") and path in log
            b.eval("document.querySelector('a').click();1")
            time.sleep(.3)
            assert not seen and b.tab["title"] == "Guide"
            with Settings(b, seat) as s:
                s.section("About")
                s.click("Updates")
                b.until("off", lambda st: not st["prefs"]["updates"])
                s.click("UpdateNow")
                b.until("published", lambda st: (published / "rules-v2.bin").exists())
                time.sleep(.35)
            log.clear()
            seat.press("ctrl+r")
            b.until("reload", lambda st: "/" in log and not b.tab["loading"] and b.eval("window.finished || false"))
            assert not b.eval("ran") and path not in log, log
            b.ask("open " + url + "/via")
            b.until("redirect", lambda st: "/via" in log)
            time.sleep(.4)
            assert not seen, seen
        with Ichor("--private", bad, binary=binary) as b:
            b.until("warning", lambda s: b.tab["title"] == "Suspected phishing site")
            assert not seen and "Phishing Army" in b.eval("document.body.innerText")
        with Ichor("--private", url, binary=binary) as b:
            b.loaded()
            assert not b.eval("ran"), "the updated rules survive a restart"
        (published / "rules-v2.bin").write_bytes(b"broken download" * 10)
        with Ichor("--private", url, binary=binary) as b:
            b.loaded()
            assert b.eval("ran") and b.tab["blocked"] >= 0, "invalid data must use the built-in engine"
    print("Live rule reload, on-disk validation, private fallback and phishing blocks on first load, link and redirect passed")
