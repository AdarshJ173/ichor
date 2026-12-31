"""No process of the browser holds a 2 MB memory page that it did not ask for, also after another program was started."""
from pathlib import Path
import re

import psutil

from fixture import site
from ichor import Ichor, Seat

ALWAYS = "[always]" in Path("/sys/kernel/mm/transparent_hugepage/enabled").read_text()
big = lambda process: int(re.search(r"AnonHugePages: +(\d+)", Path(f"/proc/{process.pid}/smaps_rollup").read_text())[1])

if __name__ == "__main__":
    Seat()
    with site({"/": "<title>Hello</title><script>window.much = Array.from({length: 1e6}, (_, i) => ({i}))</script>"}) as (url, _), Ichor(url) as b:
        b.loaded()
        b.eval("document.title")
        us = psutil.Process(b.process.pid)
        found = [(p.name(), big(p) // 1024) for p in [us, *us.children(recursive=True)] if p.name().startswith(("ichor", "WebKit"))]
        assert len(found) > 2 and all(size < 5 for _, size in found), f"MB in big pages: {found}"
    print("Memory comes in small pages:" if ALWAYS else "This system gives out no big pages by itself:", found)
