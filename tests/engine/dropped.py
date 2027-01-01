"""Files of another program arrive on a page: dropped with the mouse on the page or on a button for files, and pasted.
A page can't name a file itself and read it that way, not with a drag, not over the clipboard, not through another browser.
Needs the repaired engine, WebKitGTK alone keeps every dropped file from every page. tools/test-engine.sh runs it."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))
from fixture import site  # noqa: E402
from ichor import Ichor, Seat  # noqa: E402

# A small window that hands out files. With another kind than "files" it behaves like a browser whose page named them.
SOURCE = """
import sys, gi
gi.require_version("Gtk", "4.0"); gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk
kind, paths = sys.argv[1], sys.argv[2:]
app = Gtk.Application(application_id="org.example.Files")
def provider():
    files = [Gio.File.new_for_path(p) for p in paths]
    if kind == "files": return Gdk.ContentProvider.new_for_value(Gdk.FileList.new_from_list(files))
    names = GLib.Bytes.new("".join(f.get_uri() + "\\r\\n" for f in files).encode())
    return Gdk.ContentProvider.new_union([Gdk.ContentProvider.new_for_bytes("text/uri-list", names),
                                          Gdk.ContentProvider.new_for_bytes(kind, GLib.Bytes.new(b"x"))])
def start(app):
    win = Gtk.ApplicationWindow(application=app, title="Files", default_width=260, default_height=120, decorated=False)
    label = Gtk.Label(label="files", hexpand=True, vexpand=True)
    source = Gtk.DragSource(actions=Gdk.DragAction.COPY)
    source.connect("prepare", lambda s, x, y: provider())
    label.add_controller(source)
    keys = Gtk.EventControllerKey()
    def key(c, val, code, mods):
        if val == ord("c"): win.get_clipboard().set_content(provider()); print("copied", flush=True)
        return True
    keys.connect("key-pressed", key)
    win.add_controller(keys); win.set_child(label); win.present()
    print("ready", flush=True)
app.connect("activate", start)
app.run([])
"""
PAGE = """<!doctype html><title>Drop</title><style>body{margin:0;height:100vh}</style>
<body><div id=box style="height:45%;background:#def">drop</div><div id=bait draggable=true style="height:15%;background:#fdd">drag me</div>
<input id=pick type=file multiple style="display:block;height:15%;width:100%;background:#fed"><textarea id=mail style="width:100%;height:20%">words</textarea>
<script>
window.seen = []; window.secret = '';
const words = t => t.getData ? t.getData('text/uri-list') + t.getData('text/plain') + t.getData('URL') : '';
const read = async (how, t) => { const said = words(t), types = [...t.types], files = [...t.files];
  seen.push([how, types, said, await Promise.all(files.map(async f => [f.name, f.type, f.size, await f.text().catch(e => String(e))]))]); };
for (const kind of ['dragenter', 'dragover', 'drop'])
  box.addEventListener(kind, e => { e.preventDefault(); if (kind == 'drop') read(kind, e.dataTransfer); });
pick.onchange = () => read('picked', {types: [], files: pick.files});
mail.addEventListener('paste', e => read('paste', e.clipboardData));
bait.addEventListener('dragstart', e => { e.dataTransfer.setData('text/uri-list', secret); e.dataTransfer.setData('text/plain', 'bait'); });
mail.addEventListener('copy', e => { if (!secret) return; e.preventDefault(); e.clipboardData.setData('text/uri-list', secret); e.clipboardData.setData('text/plain', 'bait'); });
</script>"""
WINDOW = (640, 400)  # it lies in the middle of the screen


class Files:
    def __init__(self, kind, *paths):
        self.app = subprocess.Popen([sys.executable, "-c", SOURCE, kind, *map(str, paths)], stdout=subprocess.PIPE, text=True)

    def __enter__(self):
        assert self.app.stdout.readline() == "ready\n"
        time.sleep(.5)
        return self

    def __exit__(self, *_):
        self.app.kill()
        self.app.wait()
        time.sleep(.3)

    def copy(self, seat):
        seat.click(*WINDOW)
        seat.press("c")
        assert self.app.stdout.readline() == "copied\n"


if __name__ == "__main__":
    seat = Seat()
    home = Path(os.environ["HOME"])
    one, two, secret = home / "one letter.txt", home / "pictures" / "zwei.bin", home / "secret.txt"
    two.parent.mkdir()
    one.write_text("first ä")
    two.write_bytes(b"second")
    secret.write_text("nobody may read this")
    want = [["one letter.txt", "text/plain", 8, "first ä"], ["zwei.bin", "", 6, "second"]]
    with site({"/": PAGE}) as (url, log), Ichor(url) as b:
        b.loaded()
        left, top, width, height = b.bounds(b.state["tabs"][0]["key"] * 16)

        def at(part):
            return left + width - 60, top + round(height * part)

        def heard(how):
            b.until(how, lambda s: b.eval("seen.length") > 0)
            kind, types, words, files = b.eval("seen.shift()")
            assert kind == how, (kind, how)
            return types, words, files

        with Files("files", one, two) as files:
            seat.drag(WINDOW, at(.1))
            types, words, got = heard("drop")
            assert got == want and "Files" in types, got
            assert str(home) not in words, f"a page has no business with the place of a file: {words}"
            # The button for files takes them as well.
            seat.drag(WINDOW, at(.67))
            assert heard("picked")[2] == want
            files.copy(seat)
            seat.click(*at(.85))
            seat.press("ctrl+v")
            types, words, got = heard("paste")
            assert got == want and "Files" in types, got
            assert str(home) not in words, words
        with Files("files", one) as files:
            seat.drag(WINDOW, at(.1))
            assert heard("drop")[2] == want[:1]

        # Names in an ordinary list do count, as long as no browser has marked them. So the tries below fail for the right reason.
        with Files("application/x-harmless", one) as files:
            seat.drag(WINDOW, at(.1))
            assert heard("drop")[2] == want[:1]

        # A page that names a file itself gets nothing for it.
        b.eval("secret = " + json.dumps(secret.as_uri()))
        seat.drag((left + 60, at(.5)[1]), at(.1))
        assert heard("drop")[2] == [], "a page read a file by dragging its name"
        seat.click(*at(.85))
        seat.press("ctrl+a")
        seat.press("ctrl+c")
        seat.press("ctrl+v")
        assert heard("paste")[2] == [], "a page read a file by copying its name"
        # Nor does one in another browser. These are the marks of Chrome, of Firefox and of WebKit itself.
        for mark in ("chromium/x-renderer-taint", "text/x-moz-url", "text/html"):
            with Files(mark, secret) as files:
                seat.drag(WINDOW, at(.1))
                assert heard("drop")[2] == [], mark
                files.copy(seat)
                seat.click(*at(.85))
                seat.press("ctrl+v")
                assert heard("paste")[2] == [], mark
        assert len(b.state["tabs"]) == 1 and not b.state["tabs"][0]["crashed"]
        print("Files dropped on a page and on a button and pasted, all read; eight tries to read a named file got nothing")
