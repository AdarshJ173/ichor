"""A tab that plays sound has a small speaker: it mutes and unmutes, stays through a nap and goes when it is quiet."""
import io
import math
import os
import struct
import time
import wave
from pathlib import Path

from fixture import site
from ichor import Ichor, Seat

if __name__ == "__main__":
    seat = Seat()
    tone = io.BytesIO()
    with wave.open(tone, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(i / 3))) for i in range(8000 * 20)))
    pages = {"/": "<title>Radio</title><button style='position:fixed;inset:0' onclick='a.paused?a.play():a.pause()'>play</button><audio id=a src=/tone.wav loop></audio>",
             "/tone.wav": (200, {"Content-Type": "audio/wav"}, tone.getvalue()), "/quiet": "<title>Quiet</title>"}
    with site(pages) as (url, _):
        with Ichor(url + "/", url + "/quiet") as b:
            b.loaded()
            radio = lambda s=None: next(t for t in (s or b.state)["tabs"] if t["title"] == "Radio")
            time.sleep(.3)
            seat.click(700, 400)
            b.until("sound", lambda s: radio(s)["sounds"])
            if os.environ.get("PICTURES"):
                time.sleep(.3)
                b.shot(os.environ["PICTURES"] + "/sound.png")
            seat.click(*b.where(radio(), "sound"))
            s = b.until("muted", lambda s: radio(s)["muted"])
            assert radio(s)["sounds"] and s["tabs"][s["active"]]["title"] == "Radio", "it goes on playing, unheard"
            seat.press("ctrl+m")
            b.until("heard again", lambda s: not radio(s)["muted"])

            # Behind another tab it goes on, and doesn't nap.
            b.ask("show 1")
            b.ask("later 600")
            time.sleep(.5)
            assert radio()["live"] and radio()["sounds"]
            b.where(radio(), "sound")
            b.ask("show 0")
            time.sleep(.2)
            seat.click(700, 400)
            b.until("quiet", lambda s: not radio(s)["sounds"], 15)
            time.sleep(.2)
            try:
                b.where(radio(), "sound", .4)
            except AssertionError:
                pass
            else:
                raise AssertionError("the speaker is still there")
            b.log.flush()
            said = Path(b.log.name).read_text()
            assert "CRITICAL" not in said and "Gtk-WARNING" not in said, said
    print("Speaker, mute by click and key, playing on behind another tab, and quiet again passed")
