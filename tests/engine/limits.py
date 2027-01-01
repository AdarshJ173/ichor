"""Verify the packaged libraries and the renderer's descriptor allowance."""
import os
from pathlib import Path
import resource
import sys
import time

import psutil

sys.path.insert(0, "tests/ui")
from fixture import site
from ichor import Ichor, Seat

if __name__ == "__main__":
    Seat()
    _, ceiling = resource.getrlimit(resource.RLIMIT_NOFILE)
    if ceiling == resource.RLIM_INFINITY:
        ceiling = 8192
    with site({"/": "<title>Test</title>"}) as (url, _):
        for soft, hard in ((8192, 8192), (1024, 8192), (1024, 2048), (1024, 1024)):
            if hard > ceiling:
                continue
            resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
            # The Ichor child inherits this hard limit, leaving the test runner free
            # to try successively lower limits in separate runs.
            with Ichor(url) as b:
                b.loaded()
                app = psutil.Process(b.process.pid)
                # One shows the page, and the engine keeps another ready for the next site, which may still be starting.
                wanted = (min(max(4096, soft), hard), hard)
                end = time.monotonic() + 5
                while True:
                    renderers = [p for p in app.children(recursive=True) if p.name() == "WebKitWebProcess"]
                    limits = [p.rlimit(resource.RLIMIT_NOFILE) for p in renderers]
                    if limits and all(l == wanted for l in limits) or time.monotonic() > end:
                        break
                    time.sleep(.05)
                if engine := os.environ.get("ICHOR_EXPECT_ENGINE"):
                    # The launcher falls back to the system engine after a
                    # system update. That must not count as testing a patch.
                    for process in (app, *renderers):
                        mapped = {entry.path for entry in process.memory_maps()}
                        for name in ("libwebkitgtk-6.0.so.4", "libjavascriptcoregtk-6.0.so.1"):
                            assert str(Path(engine) / name) in mapped, (process.name(), name)
                assert app.rlimit(resource.RLIMIT_NOFILE) == (soft, hard)
                assert limits and all(l == wanted for l in limits), limits
    print("Descriptor headroom verified in the renderers only")
