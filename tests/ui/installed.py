"""Launch an actual desktop entry against an isolated profile and local server."""
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

from fixture import site
from ichor import Seat

keyboard = Seat()
desktop = Path(sys.argv[1])
command = shlex.split(next(line[5:] for line in desktop.read_text().splitlines() if line.startswith("Exec=")))
assert command.pop() == "%U"
with site({"/": "<title>Installed</title><script src='/ads.bundle.js'></script><script src='/ok.js'></script>",
           "/ok.js": "", "/ads.bundle.js": ""}, host="127.0.0.2") as (url, log):
    with subprocess.Popen([*command, url]) as app:
        try:
            until = time.monotonic() + 10
            while "/ok.js" not in log and time.monotonic() < until:
                assert app.poll() is None
                time.sleep(.03)
            assert "/ok.js" in log and "/ads.bundle.js" not in log, log
            keyboard.press("ctrl+q")
            assert app.wait(4) == 0
            assert "Installed" in (Path(os.environ["XDG_DATA_HOME"]) / "ichor/session.json").read_text()
            print("Installed browser loaded local page, filtered a script, saved the title, and quit", log)
        finally:
            if app.poll() is None:
                app.kill()
