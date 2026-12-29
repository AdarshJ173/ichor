"""Use real keystrokes and an HTTP log to test the disk and process boundaries."""

import json
import os
from pathlib import Path

from fixture import site
from ichor import Ichor, Seat


if __name__ == "__main__":
    seat = Seat()
    path = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "session.json"
    with site({"/" + x: f"<title>{x}</title>" for x in ("start", "two", "later", "secret")}) as (url, log):
        with Ichor(url + "/start", url + "/two", url + "/later") as b:
            b.loaded()
            assert [t["live"] for t in b.state["tabs"]] == [True, False, False]
            assert "/later" not in log and "/two" not in log
            b.eval("document.cookie='normal=yes'; document.cookie")
            seat.press("ctrl+2")
            b.until("second title", lambda s: s["tabs"][1]["title"] == "two")
            assert b.eval("innerWidth > 0 && innerHeight > 0 && Number.isFinite(devicePixelRatio)")
            seat.press("ctrl+shift+n")
            b.until("private field", lambda s: s["field_open"])
            seat.type(url + "/secret")
            seat.press("enter")
            b.until("private tab", lambda s: len(s["tabs"]) == 4 and s["tabs"][0]["title"] == "secret" and s["active"] == 0)
            assert b.tab["ephemeral"]
            assert b.eval("innerWidth > 0 && document.documentElement.clientWidth > 0")
            assert b.eval("document.cookie") == ""
            b.eval("document.cookie='private=yes'; document.cookie")
            seat.press("ctrl+w")
            b.until("private closed", lambda s: len(s["tabs"]) == 3)
            seat.press("ctrl+shift+t")
            seat.press("ctrl+2")
            b.until("second tab", lambda s: s["active"] == 1)
            assert not b.tab["ephemeral"] and len(b.state["tabs"]) == 3
            assert b.eval("document.cookie") == "normal=yes"
        data = path.read_bytes()
        assert b"secret" not in data and (path.stat().st_mode & 0o077) == 0
        assert [t["url"] for t in json.loads(data)["tabs"]] == [url + x for x in ("/start", "/two", "/later")]
        log.clear()
        with Ichor() as b:
            state = b.loaded()
            assert state["active"] == 1 and b.tab["url"] == url + "/two"
            assert [t["live"] for t in state["tabs"]] == [False, True, False]
            assert "/two" in log and "/start" not in log and "/later" not in log, log
            print("Three tabs restored and only the selected URL requested", log)
        before = path.read_bytes()
        with Ichor("--private", url + "/secret") as private:
            private.loaded()
            assert len(private.state["tabs"]) == 1 and private.tab["ephemeral"]
            assert private.eval("document.cookie") == ""
        assert before == path.read_bytes()
        print("Private cookies, sessions and recently closed tabs stayed separate")
