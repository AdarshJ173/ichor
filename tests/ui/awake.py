"""The screen stays on while somebody watches a video, and no longer than that."""
import os
import subprocess
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from fixture import site  # noqa: E402
from ichor import Ichor, Seat  # noqa: E402

SAVER = """<node><interface name="org.freedesktop.ScreenSaver">
 <method name="Inhibit"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="u" direction="out"/></method>
 <method name="UnInhibit"><arg type="u" direction="in"/></method></interface></node>"""
PAGE = "<!doctype html><title>{0}</title><style>body{{margin:0}}video,iframe{{display:block;width:{1}px;height:{2}px;border:0}}</style>{3}"
VIDEO = "<video id=v src=/clip.webm {0} onclick='v.paused?v.play():v.pause()'></video>"


def screen(wishes):
    """The part of a desktop that turns the screen off, on the test's own bus."""
    count = [0]

    def call(bus, sender, path, iface, method, args, back):
        if method == "Inhibit":
            count[0] += 1
            wishes[count[0]] = args[0]
            back.return_value(GLib.Variant("(u)", (count[0],)))
        else:
            wishes.pop(args[0])
            back.return_value(None)

    def run():
        context = GLib.MainContext()
        context.push_thread_default()
        bus = Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        bus.register_object("/org/freedesktop/ScreenSaver", Gio.DBusNodeInfo.new_for_xml(SAVER).interfaces[0], call, None, None)
        bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName", GLib.Variant("(su)", ("org.freedesktop.ScreenSaver", 4)), None, 0, -1, None)
        GLib.MainLoop(context).run()
    threading.Thread(target=run, daemon=True).start()


def soon(what, test, seconds=6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return
        time.sleep(.03)
    raise AssertionError(what)


if __name__ == "__main__":
    seat, wishes = Seat(), {}
    screen(wishes)
    clip = Path(os.environ["ICHOR_ROOT"]) / "clip.webm"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15", "-f", "lavfi", "-i", "sine=frequency=440",
                    "-t", "40", "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "150k", "-c:a", "libopus", str(clip)], check=True, stdin=subprocess.DEVNULL)
    pages = {
        "/film": PAGE.format("film", 640, 360, VIDEO.format("")),
        "/decor": PAGE.format("decor", 900, 500, VIDEO.format("muted loop autoplay")),
        "/small": PAGE.format("small", 200, 112, VIDEO.format("muted autoplay")),
        "/plain": "<title>plain</title>",
        "/clip.webm": lambda _: (200, {"Content-Type": "video/webm", "Accept-Ranges": "none"}, clip.read_bytes()),
    }
    with site(pages) as (url, log):
        with Ichor(url + "/film") as b:
            b.loaded()
            x, y, _, _ = b.bounds(b.tab, "view")
            assert not wishes
            seat.click(x + 200, y + 150)
            b.until("it plays", lambda s: b.eval("v.currentTime") > .3)
            soon("the screen stays on", lambda: list(wishes.values()) == ["Ichor"])
            seat.click(x + 200, y + 150)
            b.until("it stands still", lambda s: b.eval("v.paused"))
            time.sleep(1)
            assert wishes, "a short pause changes nothing"
            soon("it may go dark", lambda: not wishes)
            seat.click(x + 200, y + 150)
            soon("on again", lambda: wishes)
            # In the corner it is still watched.
            b.ask(f"open {url}/plain")
            b.until("in the corner", lambda s: s["corner"])
            time.sleep(4)
            assert wishes, "watched in the corner"
            b.ask("show 0")
            # Muted it stays behind its tab, where nobody watches it.
            seat.press("ctrl+m")
            b.until("muted", lambda s: s["tabs"][0]["muted"])
            b.ask("show 1")
            soon("out of sight", lambda: not wishes)
            b.ask("show 0")
            soon("in sight again", lambda: wishes)
            # A page that is left takes its wish along.
            b.ask(f"show {next(i for i, t in enumerate(b.state['tabs']) if t['title'] == 'film')}")
            b.eval(f"location.href = '{url}/plain'; 0")
            soon("gone", lambda: not wishes)
            for name in ("decor", "small"):
                b.ask(f"open {url}/{name}")
                b.until(name, lambda s: s["tabs"][s["active"]]["title"] == name and b.eval("v.currentTime") > .3)
                time.sleep(.6)
                assert not wishes, f"{name} is nothing to watch"
    soon("nothing left", lambda: not wishes)
    print("On while a video plays in sight, also in the corner, off after a pause, behind another tab and after leaving; decoration never counts")
