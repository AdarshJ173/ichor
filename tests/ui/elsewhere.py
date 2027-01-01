"""The page on screen goes to another browser of this computer: the right ones are offered, by name, the one that opens links
first, and it gets the address as one word and none of Ichor's own settings."""
import os
from pathlib import Path
import time

from fixture import CLEAN, site
from ichor import Ichor, Seat

ELSEWHERE = 255


def programs(root):
    apps, config = Path(os.environ["XDG_DATA_HOME"]) / "applications", Path(os.environ["XDG_CONFIG_HOME"])
    apps.mkdir(parents=True, exist_ok=True)
    config.mkdir(parents=True, exist_ok=True)
    web = "MimeType=x-scheme-handler/https;x-scheme-handler/http;"
    for id, name, kinds in (("fox", "Fox & Co", "Network;WebBrowser;"), ("lion", "Lion", "WebBrowser;"), ("lion2", "Lion", "WebBrowser;"),
                            ("chat", "Chat", "Network;"), ("io.github.AdarshJ173.Ichor", "Ichor", "WebBrowser;")):
        script = root / f"{id}.sh"
        script.write_text(f'#!/bin/sh\n{CLEAN}printf "%s|" "$#" "$@" > {root}/{id}.got\n')
        script.chmod(0o755)
        (apps / f"{id}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec={script} %u\nCategories={kinds}\n{web}\n")
    (config / "mimeapps.list").write_text("[Default Applications]\nx-scheme-handler/https=lion.desktop\n"
                                         "[Added Associations]\nx-scheme-handler/https=fox.desktop;lion.desktop;lion2.desktop;chat.desktop;io.github.AdarshJ173.Ichor.desktop;\n")


def got(root, id):
    end = time.monotonic() + 5
    while not (root / f"{id}.got").exists() and time.monotonic() < end:
        time.sleep(.05)
    time.sleep(.1)
    return (root / f"{id}.got").read_text()


if __name__ == "__main__":
    root, seat = Path(os.environ["ICHOR_ROOT"]), Seat()
    programs(root)
    with site({"/": "<title>start</title>x"}) as (url, _), Ichor(url + "/?q=a%20b;$(touch%20bad)&x='1'") as b:
        b.loaded()

        def ask():
            seat.click(*b.where("menu"))
            time.sleep(.4)
            seat.click(*b.where(ELSEWHERE))
            time.sleep(.5)

        ask()
        words = b.words()
        assert "Open in Lion" in words and "Open in Fox & Co" in words and words.count("Open in Lion") == 1 and "Chat" not in words and "Open in Ichor" not in words, words
        if "PICTURES" in os.environ:
            b.shot(os.environ["PICTURES"] + "/elsewhere.png")
        # The real browsers of this computer are in the list as well, and none of them may start here.
        offered = [line for line in words.split("\n") if line.startswith("Open in ")]

        def pick(name):
            for _ in range(offered.index("Open in " + name)):  # The first one is taken already.
                seat.press("down")
                time.sleep(.1)
            seat.press("enter")

        assert offered[0] == "Open in Lion", offered
        pick("Lion")
        assert got(root, "lion") == f"1|{b.tab['url']}|", got(root, "lion")
        ask()
        pick("Fox & Co")
        assert got(root, "fox") == f"1|{b.tab['url']}|", got(root, "fox")
        assert not (root / "chat.got").exists() and not list(Path(".").glob("bad"))
    print("Another browser: offered by name, the usual one first, and it gets the address as it is")
