"""Folders for pins: from the menu with a name, by dragging in, out and within, shut and open, whole to another place or space,
taken apart, removed and brought back, and still there after a restart."""
import os
import time

from fixture import site
from ichor import RIGHT, Ichor, Seat

PINS, DOT = 6, 11


def middle(box):
    x, y, w, h = box
    return x + w / 2, y + h / 2


if __name__ == "__main__":
    seat = Seat()
    names = ["mail", "notes", "news", "music"]
    with site({"/" + x: f"<title>{x}</title><h1>{x}</h1>" for x in names}) as (url, _):
        def shape(s, space=1):
            """The pins of a space, with what is in a folder in brackets."""
            out, above = [], 0
            for t in (t for t in s["tabs"] if t["kind"] == 1 and t["space"] == space):
                name = t["url"].rsplit("/", 1)[1]
                if t["folder"] and t["folder"] == above:
                    out[-1].append(name)
                else:
                    out.append([name] if t["folder"] else name)
                above = t["folder"]
            return out

        def menu(at, *keys):
            time.sleep(.3)
            seat.click(*at, RIGHT)
            time.sleep(.3)
            for k in keys:
                seat.press(k)
                time.sleep(.06 if k != "right" else .3)
            time.sleep(.15)

        with Ichor(*[url + "/" + n for n in names]) as b:
            b.loaded()
            row = lambda name: b.bounds(next(t for t in b.state["tabs"] if t["url"].endswith("/" + name)), "row")
            folder = lambda i=0: b.state["folders"][i]
            picture = lambda name: os.environ.get("PICTURES") and (time.sleep(.3), b.shot(f"{os.environ['PICTURES']}/{name}.png"))
            for n in range(1, 5):
                b.ask("show 0")  # a pin goes below the open tabs
                time.sleep(.1)
                seat.press("ctrl+shift+d")
                b.until("pinned", lambda s: len(shape(s)) == n)
            order = shape(b.state)

            # A new folder asks for its name.
            menu(middle(row("notes")), "down", "down", "down", "right", "enter")
            b.until("a folder", lambda s: len(s["folders"]) == 1)
            time.sleep(.3)
            seat.type("Reading")
            seat.press("enter")
            b.until("its name", lambda s: s["folders"][0]["name"] == "Reading" and [n if n != "notes" else [n] for n in order] == shape(s))

            # Onto its line, and between what is in it.
            seat.drag(middle(row("news")), b.where(folder(), "face"))
            b.until("in it", lambda s: ["notes", "news"] in shape(s))
            x, y, w, h = row("notes")
            seat.drag(middle(row("mail")), (x + w / 2, y + 4))
            b.until("first in it", lambda s: ["mail", "notes", "news"] in shape(s))
            x, y, w, h = row("mail")
            seat.drag(middle(row("news")), (x + w / 2, y + h - 4))
            b.until("second in it", lambda s: ["mail", "news", "notes"] in shape(s))
            picture("folders")

            # Out of it by hand, above it.
            x, y, w, h = b.bounds(folder(), "head")
            seat.drag(middle(row("notes")), (x + 2, y + 1))
            s = b.until("out", lambda s: ["mail", "news"] in shape(s))
            assert shape(s).index("notes") + 1 == shape(s).index(["mail", "news"]), shape(s)

            # Shut, only the page on screen stays in sight.
            seat.click(*middle(row("mail")))
            b.until("mail", lambda s: s["tabs"][s["active"]]["title"] == "mail")
            seat.click(*b.where(folder(), "face"))
            b.until("shut", lambda s: s["folders"][0]["shut"])
            row("mail")
            time.sleep(.2)
            assert b.ask("where %d" % (next(t for t in b.state["tabs"] if t["title"] == "news")["key"] * 16 + 1))["at"][2] == 0, "news is put away"
            picture("folders-shut")

            # The whole folder to the top, and then to another space and back by undoing its removal.
            x, y, w, h = b.bounds(0x10000000 + 16 + PINS)
            seat.drag(b.where(folder(), "head"), (x + w / 2, y + 3))
            b.until("on top", lambda s: shape(s)[0] == ["mail", "news"] and s["folders"][0]["name"] == "Reading" and s["folders"][0]["shut"])
            seat.press("ctrl+l")
            seat.type("/space Work")
            seat.press("enter")
            work = b.until("Work", lambda s: s["spaces"][s["space"]]["name"] == "Work")["spaces"][1]["id"]
            time.sleep(.5)
            seat.press("alt+1")
            b.until("home", lambda s: s["space"] == 0)
            time.sleep(.5)
            seat.drag(b.where(folder(), "head"), b.where(0x10000000 + work * 16 + DOT))
            b.until("moved over", lambda s: shape(s, work) == [["mail", "news"]] and s["space"] == 0)
            seat.press("alt+2")
            b.until("Work again", lambda s: s["space"] == 1)
            time.sleep(.5)
            seat.click(*b.where(folder(), "face"))
            b.until("open", lambda s: not s["folders"][0]["shut"])
            row("news")
            menu(b.where(folder(), "face"), "up", "enter")
            b.until("removed", lambda s: not s["folders"] and not shape(s, work))
            time.sleep(.3)
            seat.press("ctrl+shift+t")
            b.until("back", lambda s: shape(s, work) == [["mail", "news"]] and s["folders"][0]["name"] == "Reading")

            # A folder without a name is still a folder, and one without pins is gone.
            menu(middle(row("news")), "down", "down", "down", "down", "enter")
            b.until("news is out", lambda s: shape(s, work) == [["mail"], "news"])
            time.sleep(.5)
            b.log.flush()
            said = open(b.log.name).read()
            assert "CRITICAL" not in said and "Gtk-WARNING" not in said, said
        with Ichor() as b:
            s = b.until("still there", lambda s: shape(s, work) == [["mail"], "news"] and s["folders"][0]["name"] == "Reading")
            b.bounds(s["folders"][0], "head")
            seat.press("alt+2")
            time.sleep(.5)
            menu(b.where(b.state["folders"][0], "face"), "down", "enter")
            b.until("taken apart", lambda s: shape(s, work) == ["mail", "news"] and not s["folders"])
            b.log.flush()
            said = open(b.log.name).read()
            assert "CRITICAL" not in said and "Gtk-WARNING" not in said, said
    print("New, named, dragged in, within and out, shut, moved whole, another space, removed and back, restart and taken apart passed")
