"""Exercise saved flags on real pages. A fresh Ichor should apply them before the first script."""
import json
import os
from pathlib import Path

from fixture import site
from ichor import Ichor, Seat

PROFILE = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "flags.json"
PAGE = """<!doctype html><title>No scripts</title>
<script>document.title = typeof requestIdleCallback + ":" + CSS.supports("corner-shape", "bevel")</script>"""


def save(*changes):
    PROFILE.write_text(json.dumps({"changes": [{"id": key, "enabled": on} for key, on in changes]}))


def title(url, *args):
    with Ichor(*args, url) as b:
        b.loaded()
        state = b.until("page title", lambda s: s["tabs"][s["active"]]["title"] in
                        ("No scripts", "function:true", "function:false", "undefined:true", "undefined:false"))
        return state["tabs"][state["active"]]["title"]


if __name__ == "__main__":
    seat = Seat()
    with site({"/": PAGE}) as (url, _):
        first = title(url)
        assert first != "No scripts"
        idle, corner = first.split(":")
        save(("RequestIdleCallback", idle != "function"), ("CSSCornerShape", corner != "true"))
        assert title(url) == ("undefined" if idle == "function" else "function") + ":" + ("false" if corner == "true" else "true")
        save(("JavaScript", False))
        assert title(url) == "No scripts"
        saved = PROFILE.read_bytes()
        assert title(url, "--no-flags") == first and PROFILE.read_bytes() == saved
        PROFILE.write_text("not json")
        assert title(url) == first
    print("Page API, CSS and script switches work before first load; recovery leaves the profile intact")
