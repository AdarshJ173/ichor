"""Test native preferences, real private session separation and submitted custom searches."""
import json
import os
from pathlib import Path
import time

from fixture import site
from ichor import Ichor, Seat


if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor/preferences.json"
    with site({"/find": "<title>Searched</title>"}) as (url, log):
        with Ichor() as b:
            b.until("first frame", lambda s: s["marks"]["frame"])
            time.sleep(.25)
            seat.press("ctrl+,")
            b.until("settings", lambda s: s["options"])
            seat.click(*b.option("Theme", "choice", 3))
            b.until("OLED selected", lambda _: path.exists() and json.loads(path.read_text())["theme"] == 3)
            seat.press("ctrl+w")
            seat.press("ctrl+shift+l")
            b.until("light", lambda _: json.loads(path.read_text())["theme"] == 1)
            seat.press("ctrl+shift+l")
            b.until("black again", lambda _: json.loads(path.read_text())["theme"] == 3)
        prefs = json.loads(path.read_text())
        assert prefs["night"] == 3 and prefs["engine"] == 0
        path.write_text(json.dumps(dict(prefs, engine=5, custom=url + "/find?q=%s")))
        with Ichor() as b:
            b.until("field", lambda s: s["field_open"] and s["marks"]["frame"])
            time.sleep(.22)
            seat.type("red fox")
            assert not log
            seat.press("enter")
            b.until("local results", lambda s: s["tabs"] and s["tabs"][0]["title"] == "Searched")
            assert "/find?q=red%20fox" in log, log
            # An error message is a search although it looks like an address at first. A file with a blank in its name is none.
            for words, sent in (("TypeError: a\\b is not in /usr/lib", "TypeError%3A%20a%5Cb%20is%20not%20in%20%2Fusr%2Flib"), ("/etc/fstab noauto", "%2Fetc%2Ffstab%20noauto")):
                seat.press("ctrl+l")
                b.until("field again", lambda s: s["field_open"])
                seat.type(words)
                seat.press("enter")
                b.until("searched: " + words, lambda s: "/find?q=" + sent in log)
            count = len(log)
            seat.press("ctrl+l")
            b.until("field again", lambda s: s["field_open"])
            seat.type("/home/me/My letters/one.txt")
            seat.press("enter")
            time.sleep(.5)
            assert len(log) == count, log[count:]
        before = path.read_bytes()
        with Ichor("--private") as b:
            b.until("private field", lambda s: s["field_open"] and s["marks"]["frame"])
            seat.press("ctrl+shift+l")
        assert path.read_bytes() == before
        print("OLED, theme memory, local-only typing, submitted custom search and private settings passed")
