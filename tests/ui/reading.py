"""Pages that were read come back by any word on them: only when somebody wants that, never what is private, sealed on disk,
and gone when it is forgotten."""
import json
import os
import subprocess
import time
from pathlib import Path

from fixture import site
from ichor import Ichor, Seat
from logins import keyring

FOLDER = Path(os.environ["XDG_DATA_HOME"]) / "ichor"
KEPT = FOLDER / "reading"
FIND, KEEP = 0x71000001, 0x71000008
row = lambda i, part=0: 0x71000100 + i * 4 + part
FILL = "".join(f"<p>Paragraph {i} goes on about flour, water and time, because a good loaf needs a lot of all three of them.</p>" for i in range(40))
plain = lambda body, **head: (200, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "max-age=60", **head}, body)
secret = lambda body: (200, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "private, no-store"}, body)
PAGES = {
    "/bread": plain(f"<title>A slow loaf</title><nav><p>The navigation speaks of zeppelins at great length, and nobody will ever look for a page by what is in it.</p></nav>"
                    f"<article>{FILL}<p>Don’t hurry the Crème levain: it wants nineteen hours beside a <b>lukewarm</b> samovar &amp; &lt;no&gt; draught.</p>{FILL}</article>"),
    "/paper": secret(f"<title>The paper</title><link rel=canonical href=/paper><main>{FILL}<p>The minister denied the marmalade affair.</p></main>"),
    "/balance": secret(f"<title>My money</title><main>{FILL}<p>Your balance is a marmalade fortune.</p></main>"),
    "/till": plain(f"<title>Till</title><main>{FILL}<p>Marmalade to your door.</p><input autocomplete=cc-number></main>"),
    "/short": plain("<title>Short</title><p>Marmalade.</p>"),
    "/pan": plain("<title>パン</title><article>" + "<p>小麦粉と水と塩だけで作る、ゆっくり発酵させたパンの作り方を説明します。</p>" * 12 + "<p>最後に梅干しを添えます。</p></article>"),
}


def read(b, url, kept, most=14):
    """Opens a page and looks at it until it is kept, or long enough to know that it isn't."""
    before = b.state["kept"]
    b.ask(f"open {url}")
    b.until("the page", lambda s: s["active"] < len(s["tabs"]) and s["tabs"][s["active"]]["url"].startswith(url) and not s["tabs"][s["active"]]["loading"])
    if kept:
        return b.until("kept", lambda s: s["kept"] == max(before, 0) + 1, most)
    time.sleep(9.5)
    assert b.state["kept"] == before, url


def find(seat, b, words, count):
    seat.press("ctrl+a")
    seat.type(words)
    s = b.until(f"found {words}", lambda s: len(s["found"]) == count, 4)
    time.sleep(.3)
    return s["found"]


if __name__ == "__main__":
    daemon = keyring()
    seat = Seat()
    FOLDER.mkdir(exist_ok=True, parents=True)
    (FOLDER / "preferences.json").write_text(json.dumps({"theme": 1}))
    pictures = os.environ.get("PICTURES")
    try:
        with site(PAGES) as (url, log):
            with Ichor() as b:
                # Nothing is kept before somebody asks for it, and it is offered where it is missed.
                read(b, url + "/bread", False)
                assert not KEPT.exists()
                seat.press("ctrl+h")
                time.sleep(.5)
                seat.type("samovar")
                time.sleep(.3)
                seat.click(*b.where(KEEP))
                time.sleep(.6)
                if pictures:
                    b.shot(pictures + "/ask.png")
                seat.press("enter")
                b.until("on", lambda s: s["kept"] == 0)
                assert subprocess.run(["secret-tool", "lookup", "use", "reading"], capture_output=True, text=True).stdout

                read(b, url + "/bread", True)
                read(b, url + "/paper", True)
                for page in ("/balance", "/till", "/short"):
                    read(b, url + page, False)
                read(b, url + "/pan", True)
                raw = KEPT.read_bytes()
                assert b"samovar" not in raw and b"marmalade" not in raw and url.encode() not in raw and KEPT.stat().st_mode & 0o77 == 0

                seat.press("ctrl+h")
                time.sleep(.5)
                one, = find(seat, b, "creme samov", 1)
                assert "/bread " in one and "the \2Crème\3 levain" in one and "\2samov\3ar & <no>" in one, one
                find(seat, b, "zeppelins", 0)
                find(seat, b, "amovar", 0)
                one, = find(seat, b, "marmalade", 1)
                assert "/paper " in one, one
                find(seat, b, "don't hurry", 1)
                two = find(seat, b, "flour time", 2)
                if pictures:
                    b.shot(pictures + "/found.png")

                # Where words aren't written apart, any part will do.
                b.ask("find 梅干し")
                one, = b.until("plums", lambda s: len(s["found"]) == 1)["found"]
                assert "/pan " in one and "最後に\2梅干し\3を" in one, one
                b.ask("find marmalade")  # The page has to hear of a change.

                # It opens where the words are.
                find(seat, b, "lukewarm samovar", 1)
                seat.click(*b.where(row(0)))
                b.until("opened", lambda s: s["tabs"][s["active"]]["title"] == "A slow loaf")
                time.sleep(1)
                assert int(b.eval("scrollY")) > 300
                assert log[-1] == "/bread" and b.state["tabs"][b.state["active"]]["url"] == url + "/bread"

                # In the address field too, below everything else.
                seat.press("ctrl+t")
                time.sleep(.4)
                seat.type("samovar")
                s = b.until("offered", lambda s: any(h["note"] == "You read this" for h in s["hits"]))
                assert s["hits"][0]["title"] == "samovar" and "samovar" in s["hits"][-1]["more"], s["hits"]
                time.sleep(.3)
                if pictures:
                    b.shot(pictures + "/field.png")
                seat.press("esc")

                # One page is forgotten, and not one word of it stays.
                seat.press("ctrl+h")
                time.sleep(.5)
                find(seat, b, "marmalade", 1)
                size = KEPT.stat().st_size
                seat.move(*b.where(row(0)))
                time.sleep(.2)
                seat.click(*b.where(row(0, 2)))
                s = b.until("forgotten", lambda s: s["kept"] == 2)
                assert s["found"] == [] and KEPT.stat().st_size < size
                log_text = Path(b.log.name).read_text()
                assert "CRITICAL" not in log_text and "Gtk-WARNING" not in log_text, log_text

            # After a restart, with an end that was cut off.
            with KEPT.open("ab") as f:
                f.write(b"\x40\x00\x00\x00half")
            with Ichor() as b:
                seat.press("ctrl+h")
                time.sleep(.5)
                find(seat, b, "samovar", 1)
                assert b.state["kept"] == 2 and not KEPT.read_bytes().endswith(b"half")
                seat.press("ctrl+,")
                b.until("settings", lambda s: s["tabs"][s["active"]]["url"] == "ichor:settings")
                time.sleep(.4)
                seat.type("written on them")
                time.sleep(.4)
                if pictures:
                    b.shot(pictures + "/setting.png")
                seat.click(*b.option("Keeps"))
                time.sleep(.6)
                assert b.state["kept"] == 2
                seat.press("tab")
                seat.press("enter")
                b.until("off", lambda s: s["kept"] == -1)
                time.sleep(.4)
                assert not KEPT.exists() and not subprocess.run(["secret-tool", "lookup", "use", "reading"], capture_output=True, text=True).stdout
                assert not json.loads((FOLDER / "preferences.json").read_text())["keeps"]
    finally:
        daemon.terminate()
    print("Kept what was read and nothing private, found it by its words, opened it there, and forgot it")
