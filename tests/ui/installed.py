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
page = """<!doctype html><title>Installed</title>
<script src="/ads.bundle.js"></script><script src="/ok.js"></script>
<body>Desktop integration
<script>
requestAnimationFrame(() => requestAnimationFrame(() => fetch('/painted')));
addEventListener('click', e => {
    if (!e.isTrusted) return;
    const width = innerWidth;
    addEventListener('resize', () => { if (innerWidth < width) fetch('/zoomed'); });
    fetch('/clicked');
}, {once:true});
</script>"""

with site({"/": page,
           "/ok.js": "", "/ads.bundle.js": ""}, host="127.0.0.2") as (url, log):
    with subprocess.Popen([*command, url]) as app:
        def wait_for(path):
            until = time.monotonic() + 10
            while path not in log and time.monotonic() < until:
                assert app.poll() is None
                time.sleep(.03)
            assert path in log, (path, log)

        try:
            wait_for("/painted")
            assert "/ok.js" in log and "/ads.bundle.js" not in log, log
            # A compositor may leave a new window unfocused. Click it
            # as a user would, not by sending keys to the process.
            keyboard.click(520, 430)
            wait_for("/clicked")
            keyboard.press("ctrl+=")
            wait_for("/zoomed")
            keyboard.press("ctrl+q")
            assert app.wait(4) == 0
            assert "Installed" in (Path(os.environ["XDG_DATA_HOME"]) / "ichor/session.json").read_text()
            print(os.getenv("GDK_BACKEND"), "installed: rendered, blocked ads, clicked, zoomed, saved and quit", log)
        finally:
            if app.poll() is None:
                app.kill()
