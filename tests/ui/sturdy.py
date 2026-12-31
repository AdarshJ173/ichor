"""What once ended or blocked the whole browser: closing tabs and sleeping pins with previews over them, files of an
impossible size, a page that asks for another app a hundred times, and one that keeps asking to be printed. Ctrl+P
prints to a file while other pages load."""
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from fixture import site
from ichor import RIGHT, Ichor, Seat

LINK = "<!doctype html><title>%s</title><body style='margin:0'><a href=/look style='position:absolute;left:0;top:0;width:400px;height:60px;background:#ccc'>look at %s</a>"
DO = "<!doctype html><title>%s</title><body style='margin:0'><button style='position:absolute;left:0;top:0;width:400px;height:60px' onclick='go()'>go</button><script>%s</script>"
MAIL = "function go(){for(let i=0;i<100;i++){const a=document.createElement('a');a.href='mailto:a'+i+'@example.org';document.body.append(a);a.click()}document.title='asked'}"
PAGES = {"/" + n: LINK % (n, n) for n in ("one", "two", "three", "look")} | {
    "/": LINK % ("start", "start"), "/mail": DO % ("mail", MAIL), "/hidden": "<title>hidden</title><script>setInterval(()=>{window.n=(window.n||0)+1;print()},150)</script>"}
ALT = 0xFFE9
VIEW = lambda s: s["tabs"][s["active"]]["key"] * 16
FRONT = lambda s: s["tabs"][s["active"]] if s["active"] < len(s["tabs"]) else {"title": "", "kind": 0, "loading": True}


def huge():
    """A server whose files claim to be as large as a number can be."""
    def one(c):
        try:
            asked = c.recv(65536).split()[1]
            if asked == b"/":
                body = (DO % ("files", "let i=0;function go(){location.href='/f'+i++}")).encode()
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
            else:
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nContent-Disposition: attachment; filename=big.bin\r\nContent-Length: 9223372036854775807\r\n\r\n")
                for _ in range(300):
                    c.sendall(b"x" * 2000)
                    time.sleep(.05)
        except (OSError, IndexError):
            pass
        c.close()

    def serve():
        while True:
            try: c, _ = s.accept()
            except OSError: return
            threading.Thread(target=one, args=(c,), daemon=True).start()
    s = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=serve, daemon=True).start()
    return s, f"http://127.0.0.1:{s.getsockname()[1]}/"


def tabs(b, url, seat):
    index = lambda title: next(i for i, t in enumerate(b.state["tabs"]) if t["title"] == title)

    def open_(name, pin=False):
        b.ask(f"open {url}/{name}")
        b.until(name, lambda s: FRONT(s)["title"] == name and not FRONT(s)["loading"])
        if pin:
            seat.press("ctrl+shift+d")
            b.until("pinned", lambda s: FRONT(s)["kind"] == 1)

    def look():
        time.sleep(.25)
        box = b.bounds(VIEW(b.state))
        seat.key(ALT, True)
        seat.click(box[0] + 100, box[1] + 30)
        seat.key(ALT, False)
        b.until("a preview", lambda s: FRONT(s)["kind"] == 3 and not FRONT(s)["loading"])
        time.sleep(.25)

    # A tab with a preview stands before two pins in a folder, and the first pin has a preview too.
    look()
    open_("one", True)
    open_("two", True)
    b.ask(f"show {index('one')}")
    time.sleep(.3)
    seat.click(*b.where(b.state["tabs"][index("one")], "row"), RIGHT)
    time.sleep(.4)
    for key in ("down", "down", "down", "right"): seat.press(key); time.sleep(.1)
    time.sleep(.3)
    seat.press("enter")
    b.until("a folder", lambda s: len(s["folders"]) == 1)
    time.sleep(.3)
    seat.type("F")
    seat.press("enter")
    time.sleep(.4)
    seat.drag(b.where(b.state["tabs"][index("two")], "row"), b.where(b.state["folders"][0], "face"))
    b.until("both in it", lambda s: sum(t["folder"] > 0 for t in s["tabs"]) == 2)
    b.ask(f"show {index('one')}")
    look()
    b.ask(f"show {index('start')}")
    time.sleep(.4)
    seat.click(*b.where(b.state["folders"][0], "face"), RIGHT)
    time.sleep(.4)
    # Below "Rename…" is "Put to sleep".
    seat.press("down")
    seat.press("enter")
    s = b.until("both asleep", lambda s: [t["live"] for t in s["tabs"] if t["folder"]] == [False, False])
    assert [t["title"] for t in s["tabs"] if t["live"]].count("start") == 1, s["tabs"]
    # Clear takes the tabs and their previews, and leaves the pins.
    b.ask(f"show {index('one')}")
    b.until("awake", lambda s: FRONT(s)["title"] == "one" and not FRONT(s)["loading"])
    look()
    open_("three")
    look()
    seat.press("ctrl+shift+k")
    s = b.until("cleared", lambda s: not any(t["kind"] == 0 for t in s["tabs"]))
    assert sorted(t["title"] for t in s["tabs"] if t["kind"] == 1) == ["one", "two"], s["tabs"]


def files(b, big, seat):
    # Three at once: their sizes together are more than a number holds.
    b.ask(f"open {big}")
    b.until("the page with files", lambda s: FRONT(s)["title"] == "files" and not FRONT(s)["loading"])
    for n in range(1, 4):
        press(b, seat)
        b.until(f"file {n}", lambda s: len(s["files"]) == n and all(f["size"] == 0 for f in s["files"]))


def mail(b, url, seat):
    # One click, one question.
    b.ask(f"open {url}/mail")
    b.until("the mail page", lambda s: FRONT(s)["title"] == "mail" and not FRONT(s)["loading"])
    press(b, seat)
    b.until("asked", lambda s: FRONT(s)["title"] == "asked")
    time.sleep(.6)
    seat.press("esc")
    time.sleep(.5)
    n = len(b.state["tabs"])
    seat.press("ctrl+w")
    b.until("closed after one no", lambda s: len(s["tabs"]) == n - 1, 3)


def printing(b, url, seat):
    # A page behind another one asks over and over. Nobody notices.
    b.ask(f"open {url}/hidden")
    b.ask(f"open {url}/three")
    b.until("in front of it", lambda s: FRONT(s)["title"] == "three" and not FRONT(s)["loading"])
    time.sleep(1)
    assert FRONT(b.state)["title"] == "three"
    # The window for a printer holds up nothing else.
    seat.press("ctrl+p")
    time.sleep(1)
    b.ask(f"open {url}/two")
    b.until("a page loads meanwhile", lambda s: FRONT(s)["title"] == "two" and not FRONT(s)["loading"])
    # "Print to File" is the only printer here. It gets the page it was opened for, not the one in front by now.
    paper = Path("output.pdf")
    for key in ("down", "space"): seat.press(key); time.sleep(.25)
    seat.click(930, 128)
    end = time.monotonic() + 8
    while not (paper.exists() and paper.read_bytes()[-6:].strip() == b"%%EOF") and time.monotonic() < end:
        time.sleep(.1)
    assert paper.read_bytes()[:5] == b"%PDF-"
    if shutil.which("pdftotext"):
        words = subprocess.run(["pdftotext", str(paper), "-"], capture_output=True, text=True).stdout
        assert words.split() == ["look", "at", "three"], words
    seat.press("ctrl+w")
    b.until("the window for a printer is gone", lambda s: FRONT(s)["title"] != "two")


def press(b, seat):
    time.sleep(.3)
    box = b.bounds(VIEW(b.state))
    seat.click(box[0] + 100, box[1] + 30)


PARTS = {"tabs": tabs, "files": files, "mail": mail, "printing": printing}

if __name__ == "__main__":
    data, config = Path(os.environ["XDG_DATA_HOME"]), Path(os.environ["XDG_CONFIG_HOME"])
    (data / "applications").mkdir(parents=True, exist_ok=True)
    config.mkdir(parents=True, exist_ok=True)
    (data / "applications/pen.desktop").write_text("[Desktop Entry]\nType=Application\nName=Pen\nExec=true %u\nMimeType=x-scheme-handler/mailto;\n")
    (config / "mimeapps.list").write_text("[Default Applications]\nx-scheme-handler/mailto=pen.desktop\n")
    # What is printed to a file lands where Ichor was started.
    os.chdir(os.environ["ICHOR_ROOT"])
    seat = Seat()
    sock, big = huge()
    with sock, site(PAGES) as (url, log), Ichor(url + "/") as b:
        b.loaded()
        for part in sys.argv[1:] or PARTS:
            PARTS[part](b, big if part == "files" else url, seat)
    print("Previews over closed tabs and sleeping pins, files of impossible size, a hundred asks for another app, and printing: Ichor goes on")
