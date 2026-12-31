"""Ichor is started again while it runs, as every link clicked in another program does. The one that runs opens the
address; the second one ends quietly. One that is closing or was killed leaves its place."""
import os
import subprocess
import threading
import time
from pathlib import Path

from fixture import site
from ichor import ROOT, Ichor, Seat

PAGE = "<!doctype html><title>%s</title><h1>%s</h1>"
PAGES = {"/": PAGE % ("start", "start"), "/mailer": "<title>mailer</title><body style='margin:0'><a href='mailto:x@example.org' style='position:absolute;left:0;top:0;width:400px;height:60px;background:#ccc'>mail</a>"}
PAGES |= {f"/{n}": PAGE % (n, n) for n in range(12)}
PROGRAM = os.getenv("ICHOR_TEST_BINARY") or os.path.join(ROOT, "build", "ichor-driven")
TITLES = lambda s: [t["title"] for t in s["tabs"]]
FRONT = lambda s: s["tabs"][s["active"]]


def again(*addresses):
    """Starts it once more and waits for its end."""
    p = subprocess.run([PROGRAM, "unused", *addresses], capture_output=True, text=True, timeout=12)
    return p.returncode, "".join(l for l in p.stderr.splitlines() if "a11y" not in l and l.strip())


if __name__ == "__main__":
    seat = Seat()
    with site(PAGES) as (url, log):
        with Ichor(url + "/") as b:
            b.loaded()
            began = time.monotonic()
            assert again(url + "/0") == (0, "")
            took = time.monotonic() - began
            b.until("the link", lambda s: FRONT(s)["title"] == "0" and len(s["tabs"]) == 2)
            # Two at once keep their order, and the first is in front. What is no address is left out.
            assert again(url + "/1", "--what", "two words", url + "/2") == (0, "")
            s = b.until("both", lambda s: FRONT(s)["title"] == "1" and len(s["tabs"]) == 4)
            assert s["active"] + 1 < 4 and s["tabs"][s["active"] + 1]["url"] == url + "/2", s["tabs"]
            # Its icon alone opens nothing.
            assert again() == (0, "")
            # Many at the same moment: none is lost and none breaks down.
            results = []
            crowd = [threading.Thread(target=lambda n=n: results.append(again(f"{url}/{n}"))) for n in range(3, 12)]
            for t in crowd: t.start()
            for t in crowd: t.join()
            assert results == [(0, "")] * 9, results
            s = b.until("all of them", lambda s: len(s["tabs"]) == 13)
            assert {t["url"] for t in s["tabs"]} == {url + "/"} | {f"{url}/{n}" for n in range(12)}
            # A private tab in front keeps to itself.
            seat.press("ctrl+shift+n")
            time.sleep(.4)
            seat.type(url + "/5")
            seat.press("enter")
            b.until("a private tab", lambda s: FRONT(s)["ephemeral"] and FRONT(s)["title"] == "5")
            assert again(url + "/3") == (0, "")
            s = b.until("no private one", lambda s: FRONT(s)["url"] == url + "/3")
            assert not FRONT(s)["ephemeral"] and len(s["tabs"]) == 15
            # Another program is in front, and a link in it goes here. Whether this window also comes to the front is not
            # tested: on this hidden desktop it doesn't yet, see tasks.md.
            apps, config = Path(os.environ["XDG_DATA_HOME"]) / "applications", Path(os.environ["XDG_CONFIG_HOME"])
            apps.mkdir(parents=True, exist_ok=True)
            config.mkdir(parents=True, exist_ok=True)
            (apps / "back.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=Back\nExec={PROGRAM} unused {url}/7\nStartupNotify=true\nMimeType=x-scheme-handler/mailto;\n")
            (config / "mimeapps.list").write_text("[Default Applications]\nx-scheme-handler/mailto=back.desktop\n")
            with Ichor("--private", url + "/mailer") as other:
                other.loaded()
                for _ in range(100):
                    if not b.state["awake"] and other.state["awake"]: break
                    time.sleep(.05)
                assert not b.state["awake"]
                time.sleep(.3)
                box = other.bounds(FRONT(other.state)["key"] * 16)
                seat.click(box[0] + 100, box[1] + 30)
                time.sleep(.6)
                # "Open", with the mouse.
                seat.click(722, 458)
                b.until("the page", lambda s: FRONT(s)["title"] == "7")
            # While it closes, somebody clicks a link: a new one starts, with that page.
            b.ask("quit")
            with Ichor(url + "/8") as after:
                after.until("the page in a new one", lambda s: FRONT(s)["title"] == "8")
                assert b.process.wait(5) == 0
                after.process.kill()
                after.process.wait()
        with Ichor(url + "/9") as last:
            last.until("after a sudden end", lambda s: FRONT(s)["title"] == "9")
            assert again(url + "/10") == (0, "")
            last.until("it listens again", lambda s: FRONT(s)["title"] == "10")
    print(f"Twelve second starts, a link from a program in front, one while closing and one after a sudden end: none lost, {took * 1000:.0f} ms")
