"""Drives Ichor the way a person does: real key presses and clicks, sent through the compositor.

Runs inside tools/headless.sh, so nothing appears on your desktop. The browser under test is the
`drive` build: the real shell plus a remote control that reports its state and takes pictures.
"""
import json
import os
import socket
import subprocess
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEYS = {
    "ctrl": 0xFFE3, "shift": 0xFFE1, "alt": 0xFFE9, "enter": 0xFF0D, "esc": 0xFF1B, "tab": 0xFF09,
    "left": 0xFF51, "up": 0xFF52, "right": 0xFF53, "down": 0xFF54, "backspace": 0xFF08, "delete": 0xFFFF,
    "f2": 0xFFBF, "f3": 0xFFC0, "f4": 0xFFC1, "f5": 0xFFC2, "f6": 0xFFC3, "f12": 0xFFC9, "f10": 0xFFC7, "f11": 0xFFC8, "space": 0x20, "home": 0xFF50, "end": 0xFF57, "pageup": 0xFF55, "pagedown": 0xFF56,
}


LEFT, RIGHT, MIDDLE = 0x110, 0x111, 0x112
# The numbers the shell gives its parts, see pkg/shell/ids.blood.
SPACE, FILE, TODO, SETTINGS = 0x10000000, 0x20000000, 0x30000000, 0x50000000
PART = {"view": 0, "row": 1, "close": 3, "home": 7, "sound": 9}
SPACE_PART = {"head": 1, "more": 5, "clear": 8, "new": 9, "dot": 11}
FOLDER = 0x72000000
FOLDER_PART = {"head": 1, "face": 2, "rows": 5}
FILE_PART = {"row": 0, "face": 1, "yes": 6, "again": 7, "show": 8, "no": 9, "hold": 10}
TASK_PART = {"row": 0, "tick": 1, "face": 3, "edit": 5, "more": 11, "gone": 12, "bell": 13}
OPTION_PART = {"row": 0, "main": 1, "note": 3, "back": 4, "less": 5, "more": 6, "choice": 9}
FRAME = {"window": 1, "settings_find": SETTINGS + 1, "settings_section": SETTINGS + 0x100, "side": 3, "back": 16, "forward": 17, "address": 19, "field": 8, "fold": 14, "unfold": 15, "reload": 18, "make": 38, "stars": 36, "edit_name": 41, "edit_apart": 42, "edit_tint": 48, "edit_icon": 64, "rename": 45,
         "time_picker": 240, "want": 221, "want_yes": 225, "want_no": 226, "want_later": 227, "rights_reset": 230, "right": 0x76000000, "rights_more": 0x76000064, "login": 0x74000010, "key_copy": 0x74000100, "key_forget": 0x74000101, "shield": 231, "reader": 248, "peek_out": 250, "peek_shut": 251, "peek_keep": 252, "peek_side": 253,
         "files": 200, "files_list": 201, "files_folder": 205, "files_clear": 206, "menu": 212, "hit": 0x40000008,
         "todo_add": TODO + 1, "todo_bell": TODO + 21, "todo_switch": TODO + 8, "todo_clear": TODO + 16, "place": TODO + 0x40, "place_plus": TODO + 0x70}


class Seat:
    """A keyboard and mouse plugged into the hidden display."""

    BUS = "org.gnome.Mutter.RemoteDesktop"
    plugged = None

    def __init__(self):
        root = os.environ.get("ICHOR_ROOT")
        if not root or os.environ.get("XDG_RUNTIME_DIR") != root + "/run" or not os.environ.get(
                "DBUS_SESSION_BUS_ADDRESS", "").startswith("unix:path=" + root + "/run/bus"):
            raise RuntimeError("Run inside tools/headless.sh, never on a personal desktop")
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.path = self._call("/org/gnome/Mutter/RemoteDesktop", self.BUS, "CreateSession")[0]
        self._session("Start")
        # Mutter creates its virtual keyboard and mouse on first use. Prime both before an app has to notice them.
        self.press("shift")
        self.move(640, 790)
        Seat.plugged = self

    def _call(self, path, iface, method, args=None):
        return self.bus.call_sync(self.BUS, path, iface, method, args, None, Gio.DBusCallFlags.NONE, 5000).unpack()

    def _session(self, method, signature=None, *args):
        self._call(self.path, self.BUS + ".Session", method, GLib.Variant(signature, args) if signature else None)

    def key(self, sym, down):
        self._session("NotifyKeyboardKeysym", "(ub)", sym, down)

    def press(self, chord):
        """press("ctrl+shift+t")"""
        syms = [KEYS.get(k) or ord(k) for k in chord.split("+")]
        for s in syms:
            self.key(s, True)
        for s in reversed(syms):
            self.key(s, False)
        time.sleep(0.03)

    def type(self, text):
        for c in text:
            self.key(ord(c), True)
            self.key(ord(c), False)
        time.sleep(0.03)

    def move(self, x, y):
        self._session("NotifyPointerMotionRelative", "(dd)", -10000.0, -10000.0)
        self._session("NotifyPointerMotionRelative", "(dd)", float(x), float(y))
        time.sleep(0.05)

    def click(self, x, y, button=0x110):
        """`button`: LEFT, RIGHT or MIDDLE."""
        self.move(x, y)
        self._session("NotifyPointerButton", "(ib)", button, True)
        self._session("NotifyPointerButton", "(ib)", button, False)
        time.sleep(0.05)

    def drag(self, start, end, pause=None):
        """Picks something up at `start` and puts it down at `end`, in small steps like a hand. `pause` runs before letting go.
        When `end` is a function, it says where to go once the thing is in the hand."""
        self.move(*start)
        self._session("NotifyPointerButton", "(ib)", LEFT, True)
        if callable(end):
            for i in range(6):
                self._session("NotifyPointerMotionRelative", "(dd)", 0.0, 3.0)
                time.sleep(0.02)
            time.sleep(0.3)
            start, end = (start[0], start[1] + 18), end()
        for i in range(1, 13):
            # The pointer has to leave the spot slowly first: that is what makes it a drag.
            self._session("NotifyPointerMotionRelative", "(dd)", (end[0] - start[0]) / 12, (end[1] - start[1]) / 12)
            time.sleep(0.02)
        time.sleep(0.1)
        if pause:
            pause()
        self._session("NotifyPointerButton", "(ib)", LEFT, False)
        time.sleep(0.05)

    def wheel(self, steps):
        """Turns the mouse wheel; more than 0 goes down."""
        for _ in range(abs(steps)):
            self._session("NotifyPointerAxisDiscrete", "(ui)", 0, 1 if steps > 0 else -1)
        time.sleep(0.05)

    def double(self, x, y):
        """A double click, about as fast as a person does it."""
        self.move(x, y)
        for down in (True, False, True, False):
            self._session("NotifyPointerButton", "(ib)", LEFT, down)
            time.sleep(0.03)


class Ichor:
    def __init__(self, *addresses, binary=None, log=None):
        # A display without a keyboard never brings a window to the front, and then every start waits 5 s for that.
        Seat.plugged or Seat()
        path = os.path.join(os.environ["XDG_RUNTIME_DIR"], f"drive-{os.getpid()}-{time.monotonic_ns()}")
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(path)
        listener.listen(1)
        listener.settimeout(10)
        self.log = open(log or os.path.join(os.environ["ICHOR_ROOT"], "ichor.log"), "w+")
        self.started = time.monotonic()
        executable = binary or os.getenv("ICHOR_TEST_BINARY") or os.path.join(ROOT, "build", "ichor-driven")
        self.process = subprocess.Popen([executable, path, *addresses],
                                        stdout=self.log, stderr=self.log)
        self.wire, _ = listener.accept()
        listener.close()
        os.unlink(path)
        self.wire.settimeout(15)
        self.reader = self.wire.makefile("r", encoding="utf-8")

    def __enter__(self):
        # On a busy computer the window can take a while to come to the front, and keys pressed before that go nowhere.
        # A second browser may never get there by itself, so this is no reason to fail.
        end = time.monotonic() + 5
        while not self.state["awake"] and time.monotonic() < end:
            time.sleep(.02)
        return self

    def __exit__(self, *_):
        if self.process.poll() is None:
            try:
                self.ask("quit")
                self.process.wait(5)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait()

    def ask(self, line):
        try:
            self.wire.sendall((line + "\n").encode())
            answer = self.reader.readline()
        except ConnectionError:
            answer = ""
        if not answer:
            self.log.flush()
            with open(self.log.name) as log:
                raise ValueError(f"Ichor went away while asked: {line}\n{log.read()[-3000:]}")
        return json.loads(answer)

    def where(self, thing, part=None, seconds=3):
        """The middle of a widget: where("make"), where("place", 4), where(tab, "row"), where(space, "dot"), where(file, "face")
        or where(task, "tick"), as state lists them."""
        x, y, width, height = self.bounds(thing, part, seconds)
        return x + width / 2, y + height / 2

    def bounds(self, thing, part=None, seconds=3):
        if isinstance(thing, int):
            number = thing
        elif isinstance(thing, str):
            number = FRAME[thing] + (part or 0)
        elif "shut" in thing:
            number = FOLDER + thing["id"] * 8 + FOLDER_PART[part]
        elif "stage" in thing:
            number = TODO + thing["id"] * 16 + TASK_PART[part]
        elif "key" in thing:
            number = thing["key"] * 16 + PART[part]
        elif "number" in thing:
            number = FILE + thing["number"] * 16 + FILE_PART[part]
        else:
            number = SPACE + thing["id"] * 16 + SPACE_PART[part]
        # A click that arrives within a frame or two of a layout change still hits the old layout, so wait until it stands still.
        end = time.monotonic() + seconds
        last, since = None, 0
        while time.monotonic() < end:
            answer = self.ask(f"where {number}")
            now = answer["at"] if answer["ok"] and answer["at"][2] > 0 else None
            if now != last:
                last, since = now, time.monotonic()
            elif now and time.monotonic() - since > .12:
                return now
            time.sleep(.02)
        raise AssertionError(f"can't see {thing} {part or ''}")

    def words(self, thing="window"):
        """What a person can read on a part of the window, its tooltip last."""
        return self.ask(f"words {FRAME[thing]}")["words"]

    def option(self, key, part="main", choice=0, seconds=3):
        """The middle of an option on the settings page, or of one of its parts."""
        number = self.state["options"].index(key)
        x, y, width, height = self.bounds(SETTINGS + 0x1000 + number * 16 + OPTION_PART[part] + choice, seconds=seconds)
        return x + width / 2, y + height / 2

    def section(self, name):
        """The middle of a section's button on the settings page."""
        return self.where("settings_section", self.state["sections"].index(name))

    @property
    def state(self):
        return self.ask("state")

    @property
    def tab(self):
        s = self.state
        return s["tabs"][s["active"]]

    def eval(self, script):
        answer = self.ask("eval " + script.replace("\n", " "))
        if not answer["ok"]:
            raise ValueError(answer["error"])
        return answer["value"]

    def turn(self, *moves):
        """What the AI does and sees: does these moves at once, if any, and gives back what went wrong and the page."""
        answer = self.ask("turn " + json.dumps("\n".join(moves)))
        if not answer["ok"]:
            raise ValueError(answer["error"])
        notes, _, page = answer["value"].rpartition("\n---\n")
        return notes.strip(), page

    def asked(self, seconds=5):
        """The next question for the model: its number and what it says. Only after `rehearse`."""
        return self.asked_all(1, seconds)[0]

    def asked_all(self, n, seconds=5):
        """The next `n` questions, of several AIs at work."""
        end = time.monotonic() + seconds
        all = []
        while time.monotonic() < end:
            all += self.ask("asked")
            if len(all) >= n:
                assert len(all) == n, all
                return [(a["ticket"], json.loads(a["json"])) for a in all]
            time.sleep(.02)
        raise AssertionError(f"{len(all)} questions of {n}: {self.state['ai']}")

    def answer(self, ticket, words):
        """What the model says to it. `|` separates pieces that arrive one after the other."""
        self.ask("answer " + json.dumps({"ticket": ticket, "json": words}))

    def shot(self, path):
        # While the window lays itself out anew there is nothing to take a picture of.
        for _ in range(60):
            if self.ask("shot " + path)["ok"]:
                return
            time.sleep(.05)
        raise AssertionError(f"no picture written to {path}")

    def until(self, what, test, seconds=10):
        """Waits for something to become true; a timeout says what was still wrong."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            state = self.state
            if test(state):
                return state
            time.sleep(0.02)
        s = self.state
        front = s["tabs"][s["active"]] if s["active"] < len(s["tabs"]) else None
        raise AssertionError(f"still not {what} after {seconds}s: in front {json.dumps(front)}, all {json.dumps(s)[:600]}")

    def loaded(self, seconds=15):
        return self.until("loaded", lambda s: s["tabs"] and not s["tabs"][s["active"]]["loading"]
                          and s["marks"]["finish"] > 0, seconds)
