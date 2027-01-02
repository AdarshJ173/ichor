"""Files a page hands out: every way to ask for one, safe names, progress, stopping, trying again, and half files."""
import json
import os
from pathlib import Path
import threading
import time

from fixture import CLEAN, site
from ichor import RIGHT, Ichor, Seat

HOME = Path(os.environ["HOME"])
FOLDER = HOME / "Downloads"
NOTE = Path(os.environ["ICHOR_ROOT"]) / "opened"
DONE, FAILED, STOPPED = 2, 3, 4
ZIP = b"PK\5\6" + b"\0" * 18
WAYS = ["<a href=/file.zip>", "<a href=/report>", "<a href=/photo.png download>", "<a download=made.txt id=blob>", "<a href=/new target=_blank>",
        "<a href=/slow.bin>", "<a href=/half.bin>", "<a href=/evil>", "<a href=/tool.sh download>"]
START = """<!doctype html><title>Start</title><style>body{margin:0}a{position:absolute;left:0;width:300px;height:40px;display:block;background:#ddd}</style>
""" + "".join(way.replace("<a ", f"<a style=top:{i * 50}px ") + "x</a>" for i, way in enumerate(WAYS)) + """
<script>document.getElementById('blob').href = URL.createObjectURL(new Blob(['made here']))</script>"""
patience = threading.Event()


def file(kind, body, name=None):
    return 200, {"Content-Type": kind, **({"Content-Disposition": f"attachment; {name}"} if name else {})}, body


def slow(self):
    """Sends half, then waits until the test says so. The second time it is quick."""
    if patience.is_set():
        return file("application/octet-stream", b"x" * 200_000)
    self.send_response(200)
    self.send_header("Content-Type", "application/octet-stream")
    self.send_header("Content-Length", "200000")
    self.end_headers()
    self.wfile.write(b"x" * 100_000)
    self.wfile.flush()
    patience.wait(30)
    raise ConnectionResetError


def half(self):
    self.send_response(200)
    self.send_header("Content-Type", "application/octet-stream")
    self.send_header("Content-Length", "200000")
    self.end_headers()
    self.wfile.write(b"x" * 1000)
    raise ConnectionResetError


def handler():
    """The program that opens everything on this hidden desktop. It only writes down what it was given."""
    apps = Path(os.environ["XDG_DATA_HOME"]) / "applications"
    apps.mkdir(parents=True)
    script = Path(os.environ["ICHOR_ROOT"]) / "open.sh"
    script.write_text(f'#!/bin/sh\n{CLEAN}echo "$1" >> {NOTE}\n')
    script.chmod(0o755)
    kinds = ["application/zip", "application/x-shellscript", "inode/directory"]
    (apps / "tray.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=Tray\nExec={script} %f\nMimeType={';'.join(kinds)};\n")
    config = Path(os.environ["XDG_CONFIG_HOME"])
    config.mkdir(parents=True, exist_ok=True)
    (config / "mimeapps.list").write_text("[Default Applications]\n" + "".join(f"{kind}=tray.desktop\n" for kind in kinds))


def names():
    return sorted(p.name for p in FOLDER.iterdir()) if FOLDER.exists() else []


def newest(s):
    return s["files"][-1] if s["files"] else {"name": "", "state": -1, "note": ""}


def opened():
    return NOTE.read_text().split("\n")[:-1] if NOTE.exists() else []


def reach(thing, part):
    """Turns the wheel over the open list until that file is in sight."""
    x, y = b.where("files_folder")
    seat.move(x, y + 60)
    seat.wheel(-20)
    for _ in range(20):
        try:
            return b.where(thing, part, .3)
        except AssertionError:
            seat.wheel(2)
    raise AssertionError(f"{thing} is not in the list")


def wait(test, what):
    end = time.monotonic() + 5
    while not test():
        assert time.monotonic() < end, what
        time.sleep(.03)


handler()
seat = Seat()
pages = {"/": START, "/file.zip": file("application/zip", ZIP), "/report": file("text/html", "<b>hi</b>", 'filename="report.html"'),
         "/photo.png": file("image/png", b"not a picture"), "/new": file("application/pdf", "%PDF-1.4", "filename*=UTF-8''na%C3%AFve%20file.pdf"),
         "/slow.bin": slow, "/half.bin": half, "/evil": file("text/plain", "boo", "filename*=UTF-8''..%2F..%2F.bash%E2%80%AErc.txt"),
         "/tool.sh": file("text/x-shellscript", "echo no")}
with site(pages) as (url, log):
    with Ichor(url + "/") as b:
        b.loaded()
        time.sleep(.2)
        ask = lambda way: seat.click(330, 62 + 50 * way)
        arrived = lambda name: b.until(f"{name} there", lambda s: newest(s)["name"] == name and newest(s)["state"] == DONE)

        ask(0)
        s = arrived("file.zip")
        assert (FOLDER / "file.zip").read_bytes() == ZIP and (FOLDER / "file.zip").stat().st_mode & 0o777 == 0o600
        assert s["files"][0]["note"].startswith("22 B") and [t["title"] for t in s["tabs"]] == ["Start"]
        ask(0)
        arrived("file (1).zip")
        ask(1)
        arrived("report.html")
        ask(2)
        arrived("photo.png")
        ask(3)
        arrived("made.txt")
        assert (FOLDER / "made.txt").read_text() == "made here"
        ask(4)
        s = arrived("naïve file.pdf")
        assert [t["title"] for t in s["tabs"]] == ["Start"] and s["active"] == 0 and s["closed"] == 0, "the empty tab stayed"
        assert s["files"][-1]["site"] == url[7:]

        # It can't leave its folder, hide, or pretend.
        ask(7)
        arrived("bashrc.txt")
        assert not (HOME / ".bashrc.txt").exists() and names() == sorted(
            ["file.zip", "file (1).zip", "report.html", "photo.png", "made.txt", "naïve file.pdf", "bashrc.txt"])
        kept = names()

        # Half a file is no file.
        ask(6)
        s = b.until("half a file refused", lambda s: newest(s)["state"] == FAILED)
        assert "1 kB of 200 kB" in newest(s)["note"], newest(s)
        assert names() == kept, names()

        # Slow: it shows how far it is, stops without leaving anything, and works on the second try.
        ask(5)
        b.until("half way", lambda s: newest(s)["name"] == "slow.bin" and newest(s)["got"] == 100_000)
        seat.press("ctrl+j")
        s = b.until("list open", lambda s: s["files_open"])
        assert newest(s)["note"].startswith("100 kB of 200 kB")
        # The list is asked for now, and on the screen only when the desktop has placed it. A click before that goes past it.
        time.sleep(.3)
        seat.click(*b.where(newest(s), "no"))
        b.until("stopped", lambda s: newest(s)["state"] == STOPPED)
        wait(lambda: names() == kept, f"left behind: {names()}")
        patience.set()
        seat.click(*b.where(newest(b.state), "again"))
        arrived("slow.bin")
        assert (FOLDER / "slow.bin").stat().st_size == 200_000

        # The list opens what it holds; a program needs a second yes.
        seat.click(*reach(b.state["files"][0], "face"))
        wait(lambda: opened() == [str(FOLDER / "file.zip")], f"opened {opened()}")
        seat.press("ctrl+j")
        b.until("list closed", lambda s: not s["files_open"])
        ask(8)
        arrived("tool.sh")
        seat.press("ctrl+j")
        b.until("list open", lambda s: s["files_open"])
        seat.click(*b.where(newest(b.state), "face"))
        time.sleep(.6)
        seat.press("esc")
        time.sleep(.4)
        assert len(opened()) == 1, "a program opened without a question"
        assert not b.state["files_open"]
        seat.press("ctrl+j")
        b.until("list open", lambda s: s["files_open"])
        seat.click(*b.where(newest(b.state), "face"))
        time.sleep(.6)
        seat.press("tab")
        seat.press("enter")
        wait(lambda: opened()[1:] == [str(FOLDER / "tool.sh")], f"opened {opened()}")

        # Gone from the folder: the list says so and offers it again.
        (FOLDER / "report.html").unlink()
        seat.press("ctrl+j")
        s = b.until("list open", lambda s: s["files_open"])
        report = next(f for f in s["files"] if f["name"] == "report.html")
        assert report["note"] == "Moved or deleted" and not report["there"]
        seat.click(*reach(report, "again"))
        arrived("report.html")
        photo = next(f for f in b.state["files"] if f["name"] == "photo.png")
        seat.click(*reach(photo, "row"), RIGHT)
        time.sleep(.4)
        for _ in range(4):
            seat.press("down")
        seat.press("enter")
        b.until("taken off the list", lambda s: not any(f["name"] == "photo.png" for f in s["files"]))
        assert "photo.png" in names(), "taking it off the list may not delete the file"
        saved = json.loads((Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "downloads.json").read_text())["files"]
        assert [f["name"] for f in saved] == [f["name"] for f in b.state["files"]]
        left = len(b.state["files"])

    with Ichor(url + "/") as b:
        b.loaded()
        assert len(b.state["files"]) == left, "the list was lost"
        seat.press("ctrl+j")
        b.until("list open", lambda s: s["files_open"])
        seat.click(*b.where("files_clear"))
        b.until("cleared", lambda s: not s["files"])
        assert "file.zip" in names(), "clearing the list may not delete files"
print("9 ways to get a file, safe names, progress, stop, retry, half files, opening and the saved list passed")
