"""With two graphics cards, no process of the browser loads the driver of the one that doesn't draw the screen."""
from pathlib import Path

import psutil

from fixture import site
from ichor import Ichor, Seat


def drivers(process):
    try:
        maps = Path(f"/proc/{process.pid}/maps").read_text()
    except (PermissionError, FileNotFoundError):
        return set()
    return {name for name in ("nvidia", "libgallium", "vulkan_radeon", "vulkan_intel") if name in maps}


if __name__ == "__main__":
    Seat()
    with site({"/": "<title>Hello</title><canvas id=c></canvas><script>c.getContext('webgl')</script>"}) as (url, _), Ichor(url) as b:
        b.loaded()
        b.eval("document.title")
        us = psutil.Process(b.process.pid)
        found = {p.name(): drivers(p) for p in [us, *us.children(recursive=True)]}
        assert found["WebKitWebProcess"], f"pages are drawn without a graphics card: {found}"
        for name, those in found.items():
            assert len({"nvidia" if d == "nvidia" else "mesa" for d in those}) < 2, f"{name} has the drivers of two cards: {those}"
    print("Every process has the driver of one card only:", ", ".join(sorted({d for those in found.values() for d in those})))
