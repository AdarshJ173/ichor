"""Bookmarks from other browsers and from a file, back out again as a file, and passwords from a CSV into a keyring of this
test. The browsers are made up: their folders lie in the private home."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time

from fixture import site
from ichor import Ichor, Seat
from logins import keyring, known

BOOKS, LOGINS = 0x73000000, 0x74000000
IMPORT, EXPORT, BACK, WIPE = BOOKS + 18, BOOKS + 19, BOOKS + 20, LOGINS + 4
HOME, CONFIG = Path(os.environ["HOME"]), Path(os.environ["XDG_CONFIG_HOME"])
LIBRARY = Path(os.environ["XDG_DATA_HOME"]) / "ichor/library.json"


def brave(profile, *marks):
    folder = CONFIG / "BraveSoftware/Brave-Browser" / profile
    folder.mkdir(parents=True)
    children = [{"type": "url", "name": name, "url": url} for name, url in marks]
    (folder / "Bookmarks").write_text(json.dumps({"roots": {"bookmark_bar": {"children": [{"type": "folder", "name": "Work", "children": children}], "name": "Bar"}, "other": {"children": []}}, "version": 1}))


def zen():
    """Like a running one: locked, and with its newest bookmark only in the second file."""
    folder = HOME / ".zen/ab12cd34.Default (release)"
    folder.mkdir(parents=True)
    db = sqlite3.connect(folder / "places.sqlite", isolation_level=None)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA wal_autocheckpoint=0")
    db.execute("CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT)")
    db.execute("CREATE TABLE moz_bookmarks (id INTEGER PRIMARY KEY, type INTEGER, fk INTEGER, parent INTEGER, title TEXT, dateAdded INTEGER, guid TEXT)")
    for row in [(1, 2, None, 0, "", 0, "root________"), (2, 2, None, 1, "menu", 0, "menu________"), (3, 2, None, 1, "toolbar", 0, "toolbar_____"), (4, 2, None, 1, "tags", 0, "tags________"),
                (5, 2, None, 3, "Reisen/2026", 0, "f1"), (6, 2, None, 5, "Japan", 0, "f2"), (7, 2, None, 4, "a tag", 0, "t1")]:
        db.execute("INSERT INTO moz_bookmarks VALUES (?,?,?,?,?,?,?)", row)
    for i, (url, title, parent) in enumerate([("https://kyoto.example/", "京都", 6), ("https://menu.example/a?b=1#c", "Menu", 2), ("place:sort=8", "Recent", 3), ("https://tagged.example/", "only a tag", 7), ("javascript:alert(1)", "bad", 3)]):
        db.execute("INSERT INTO moz_places VALUES (?,?)", (i + 1, url))
        db.execute("INSERT INTO moz_bookmarks VALUES (?,1,?,?,?,?,?)", (20 + i, i + 1, parent, title, i, f"b{i}"))
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.execute("INSERT INTO moz_places VALUES (50, 'https://newest.example/')")
    db.execute("INSERT INTO moz_bookmarks VALUES (50,1,50,3,'Newest',99,'b50')")
    db.execute("BEGIN EXCLUSIVE")
    return db, folder / "places.sqlite"


def items():
    return {m["url"]: m for m in json.loads(LIBRARY.read_text())["items"]} if LIBRARY.exists() else {}


def until(what, test):
    end = time.monotonic() + 8
    while not test():
        assert time.monotonic() < end, f"never: {what}"
        time.sleep(.05)


if __name__ == "__main__":
    daemon = keyring()
    seat = Seat()
    brave("Default", ("Brave one", "https://one.example/"), ("Twice", "https://kyoto.example/"))
    time.sleep(.05)
    brave("Profile 1", ("Brave two", "https://two.example/"))
    time.sleep(.05)
    db, places = zen()
    before = {p.name: p.read_bytes() for p in places.parent.iterdir()}
    with site({"/": "<title>Start</title>"}) as (url, _), Ichor(url + "/") as b:
        b.loaded()
        b.ask("open ichor:bookmarks")
        b.until("the page", lambda s: s["tabs"][s["active"]]["url"] == "ichor:bookmarks")
        time.sleep(.4)
        words = []

        def bring(which):
            """Picks an entry of the menu with the keys."""
            time.sleep(.3)
            seat.click(*b.where(IMPORT))
            time.sleep(.4)
            words[:] = [w for w in b.words().split("\n") if w.startswith("From ")]
            for _ in range(words.index(which)):
                seat.press("down")
            seat.press("enter")

        if "PICTURES" in os.environ:
            b.shot(os.environ["PICTURES"] + "/bring.png")
        bring("From Zen")
        until("Zen's", lambda: len(items()) == 3)
        assert words == ["From Zen", "From Brave  ·  Profile 1", "From Brave  ·  Default", "From a file…"], words
        all = items()
        assert all["https://kyoto.example/"]["title"] == "京都" and all["https://kyoto.example/"]["folder"] == "Reisen-2026 / Japan", all
        assert all["https://menu.example/a?b=1#c"]["folder"] == "" and "https://newest.example/" in all, all
        # Nothing over there was touched, and no copy of it stays here.
        assert before == {p.name: p.read_bytes() for p in places.parent.iterdir()}
        assert not list((Path(os.environ["XDG_CACHE_HOME"]) / "ichor").glob("bring-*"))
        bring("From Brave  ·  Default")
        until("Brave's", lambda: len(items()) == 4)
        # What was here keeps its name and its folder.
        assert items()["https://kyoto.example/"]["title"] == "京都" and items()["https://one.example/"]["folder"] == "Work", items()
        bring("From Brave  ·  Profile 1")
        until("the other profile's", lambda: len(items()) == 5)
        time.sleep(.5)
        b.ask(f"click {BACK}")
        until("taken back", lambda: len(items()) == 4)
        assert "https://two.example/" not in items()

        # Out into a file and in again. The dialogs belong to the desktop, so the test answers in their place.
        page = HOME / "Bookmarks.html"
        b.ask(f"chosen {EXPORT} {page}")
        until("the file", page.exists)
        assert page.stat().st_mode & 0o777 == 0o600 and "<H3>Reisen-2026</H3>" in page.read_text() and "京都" in page.read_text()
        page.write_text(page.read_text().replace("https://one.example/", "https://from-file.example/"))
        b.ask(f"chosen {IMPORT} {page}")
        until("the file's", lambda: "https://from-file.example/" in items())
        assert len(items()) == 5 and items()["https://from-file.example/"]["folder"] == "Work"

        # Passwords, from the tables of Chrome, Firefox and a manager, with everything that makes tables hard.
        subprocess.run(["secret-tool", "store", "--label=x", "xdg:schema", "io.github.AdarshJ173.Ichor.Login", "site", "bank.example", "origin", "https://bank.example", "name", "ann"], input=b"mine stays", check=True)
        table = HOME / "passwords.csv"
        for text, new in [
            ('name,url,username,password,note\r\nBank,https://bank.example/login,ann,theirs,\r\nShop,https://shop.example:443/a?b=c,"o\'neil, sam","p""w,1\nline",\r\nApp,android://x@com.app/,zoe,secret,\r\nNone,https://none.example/,kim,,\r\n',
             {"o'neil, sam": 'p"w,1\nline'}),
            ('\ufeff"url","username","password","httpRealm","formActionOrigin","guid"\n"https://münchen.example","jörg","pässwort","","",""\n"http://192.168.1.1:8080","admin","router"', {"jörg": "pässwort", "admin": "router"}),
            ("folder;login_uri;login_username;login_password\nx;plain.example;lea;semi,colon\n", {"lea": "semi,colon"}),
        ]:
            table.write_text(text, newline="")
            b.ask(f"chosen {LOGINS + 3} {table}")
            for name, word in new.items():
                until(f"{name} in the keyring", lambda: known(name) == word)
            time.sleep(.6)
            b.shot(os.environ["PICTURES"] + "/wipe.png") if "PICTURES" in os.environ else None
            b.ask(f"click {WIPE}")
            until("the file deleted", lambda: not table.exists())
            seat.press("esc")
            time.sleep(.3)
        assert known("ann") == "mine stays" and not known("zoe") and not known("kim")
        found = subprocess.run(["secret-tool", "search", "--all", "xdg:schema", "io.github.AdarshJ173.Ichor.Login"], capture_output=True, text=True)
        origins = sorted(line.split(" = ")[1] for line in (found.stdout + found.stderr).splitlines() if line.startswith("attribute.origin"))
        assert origins == ["http://192.168.1.1:8080", "https://bank.example", "https://plain.example", "https://shop.example", "https://xn--mnchen-3ya.example"], origins
        # Something else entirely stays where it is.
        table.write_text("a,b\n1,2\n")
        b.ask(f"chosen {LOGINS + 3} {table}")
        time.sleep(.6)
        assert table.read_text() == "a,b\n1,2\n" and "Delete the file" not in b.words()
        log = Path(b.log.name).read_text(errors="replace")
        for word in ("pässwort", "semi,colon", "theirs", "router"):
            assert word not in log, word
        # This desktop has no bus for screen readers, and the page process says so.
        assert "CRITICAL" not in log and not [x for x in log.splitlines() if "WARNING **" in x and "a11y bus" not in x], log[-800:]
        for name in ("session.json", "library.json", "preferences.json", "history.tsv"):
            file = LIBRARY.parent / name
            assert not file.exists() or "pässwort" not in file.read_text(), name
    db.close()
    daemon.kill()
    print("Bookmarks from Zen while it runs, two Braves and a file, undone once, and passwords from three kinds of tables passed")
