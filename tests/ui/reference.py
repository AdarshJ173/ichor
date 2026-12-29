"""Run the same sequence against the original Search GTK port or Ichor's release executable."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from ichor import ROOT, Seat


def exercise(reference):
    seat = Seat()
    folder = "search (test)" if reference else "ichor"
    binary = "reference/SearchLinux" if reference else "ichor"
    path = Path(os.environ["XDG_DATA_HOME"]) / folder / "session.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    assert not path.exists(), "Run in an empty test home"
    tabs = [{"title": t, "url": "about:blank"} for t in ("First", "Last")]
    path.write_text(json.dumps({"tabs": tabs, "active": 0}))

    with subprocess.Popen([Path(ROOT) / "build" / binary], env=dict(os.environ, SEARCH_PROBE="1")) as proc:
        def checkpoint(n, active):
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                state = json.loads(path.read_text())
                if len(state["tabs"]) == n and state["active"] == active:
                    print(f"{binary}: {n} tabs, selected {active + 1}")
                    return state["tabs"]
                assert proc.poll() is None, proc.returncode
                time.sleep(.02)
            raise AssertionError(f"expected {n} tabs, selected {active + 1}, got {state}")

        try:
            time.sleep(1)
            seat.press("ctrl+9")
            checkpoint(2, 1)
            seat.press("ctrl+t")
            time.sleep(.08)
            seat.type("about:blank")
            seat.press("enter")
            assert checkpoint(3, 2)[2]["url"] == "about:blank"
            seat.press("ctrl+1")
            checkpoint(3, 0)
            seat.press("ctrl+w")
            assert checkpoint(2, 0)[0]["title"] == "Last"
            seat.press("ctrl+q")
            assert proc.wait(5) == 0
            checkpoint(2, 0)
        finally:
            if proc.poll() is None:
                proc.kill()


if __name__ == "__main__":
    exercise("--search" in sys.argv)
