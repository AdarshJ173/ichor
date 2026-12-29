"""Where files go, http-only sites, and being the browser of this computer."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat
from options import Settings

HOME = Path(os.environ["HOME"])
APP = "io.github.AdarshJ173.Ichor.desktop"
FILE = 200, {"Content-Type": "application/zip", "Content-Disposition": "attachment; filename=box.zip"}, b"PK\5\6" + b"\0" * 18
START = "<!doctype html><title>Start</title><a href=/box style='position:absolute;inset:0'>box</a>"


def fetch(b, seat):
    seat.click(700, 400)


def files(b, seat):
    new = HOME / "Papers"
    new.mkdir()
    with Settings(b, seat) as s:
        s.section("Downloads")
        s.click("Folder")
        time.sleep(1)
        seat.type(str(new))
        time.sleep(.3)
        seat.press("enter")
        time.sleep(.3)
        if b.state["prefs"]["folder"] != str(new):
            seat.press("enter")
        b.until("another folder", lambda st: st["prefs"]["folder"] == str(new))
    fetch(b, seat)
    b.until("there", lambda _: (new / "box.zip").exists())
    with Settings(b, seat) as s:
        s.section("Downloads")
        s.click("Ask")
        b.until("asks", lambda st: st["prefs"]["ask"])
    fetch(b, seat)
    b.until("waiting", lambda st: len(st["files"]) == 2 and st["files"][1]["note"] == "Waiting for a place")
    time.sleep(1)
    seat.press("ctrl+a")
    seat.type("mine.zip")
    seat.press("enter")
    b.until("saved", lambda st: (new / "mine.zip").exists() and st["files"][1]["name"] == "mine.zip" and st["files"][1]["state"] == 2)
    # Changing one's mind.
    fetch(b, seat)
    b.until("waiting", lambda st: len(st["files"]) == 3)
    time.sleep(1)
    seat.press("esc")
    b.until("stopped", lambda st: st["files"][2]["state"] == 4)
    assert sorted(f.name for f in new.iterdir()) == ["box.zip", "mine.zip"]


def plain(b, seat):
    """A name typed without a scheme, of a server that has no https."""
    with site({"/": "<title>Old</title>"}, host="127.0.0.2") as (url, log):
        seat.press("ctrl+t")
        b.until("field", lambda s: s["field_open"])
        seat.type(url.removeprefix("http://"))
        seat.press("enter")
        b.until("the old site", lambda s: s["tabs"][s["active"]]["title"] == "Old" and s["tabs"][s["active"]]["url"].startswith("http://"))
        # With https written out it stays https, and fails.
        seat.press("ctrl+t")
        b.until("field", lambda s: s["field_open"])
        seat.type(url.replace("http://", "https://") + "/x")
        seat.press("enter")
        b.until("failed", lambda s: len(s["tabs"]) == 3 and not s["tabs"][s["active"]]["loading"])
        time.sleep(.3)
        assert "/x" not in log and b.tab["url"].startswith("https://")


def main_browser(b, seat):
    choice = Path(os.environ["XDG_CONFIG_HOME"]) / "mimeapps.list"
    assert not choice.exists() or APP not in choice.read_text()
    with Settings(b, seat) as s:
        s.section("System")
        s.click("Main")
        b.until("ours", lambda _: choice.exists() and choice.read_text().count(APP) >= 4)
        s.section("About")
        b.option("Version")


if __name__ == "__main__":
    seat = Seat()
    apps = Path(os.environ["XDG_DATA_HOME"]) / "applications"
    apps.mkdir(parents=True)
    (apps / APP).write_text("[Desktop Entry]\nType=Application\nName=Ichor\nExec=true %U\nMimeType=text/html;application/xhtml+xml;x-scheme-handler/http;x-scheme-handler/https;\n")
    with site({"/": START, "/box": FILE}) as (url, log), Ichor(url) as b:
        b.loaded()
        files(b, seat)
        main_browser(b, seat)
        plain(b, seat)
    print("Folder, asking for a place, http-only sites and the default browser passed")
