#!/usr/bin/env python3
"""Update tasks.md, commit it together with the files named, and push the branch. Moving main is tools/land.sh.

usage: tools/ship.py "what is better for the person" FILE...
    --log "text"     the line for the Log, when it should say more than the commit's title
    --tick "text"    a part of an open point in the list: it is ticked, and its "How" lines go away. Can be repeated
    --add "## 2" "text"    a new open point at the end of the section whose heading starts that way. Can be repeated
    --now "text"     what comes next, for the row "Resume here"
    --set "row" "text"    another row of the table under "Right now"
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path


def git(*args, **more):
    return subprocess.run(["git", *args], check=True, text=True, capture_output=True, **more).stdout.strip()


def row(text, name, value):
    found = re.subn(rf"(?m)^\| \*{{0,2}}{re.escape(name)}\*{{0,2}} \|.*$", lambda m: f"| {name} | {value} |", text, count=1)
    if not found[1]:
        sys.exit(f"no row named {name!r} under 'Right now'")
    return found[0]


def tick(text, part):
    lines = text.split("\n")
    at = [i for i, line in enumerate(lines) if line.startswith("- [ ]") and part in line]
    if len(at) != 1:
        sys.exit(f"{len(at)} open points contain {part!r}")
    i = at[0]
    lines[i] = "- [x]" + lines[i][5:]
    while i + 1 < len(lines) and lines[i + 1].startswith("  "):
        del lines[i + 1]
    return "\n".join(lines)


def add(text, section, point):
    lines = text.split("\n")
    heads = [i for i, line in enumerate(lines) if line.startswith(section)]
    if len(heads) != 1:
        sys.exit(f"{len(heads)} headings start with {section!r}")
    end = next((i for i in range(heads[0] + 1, len(lines)) if re.match(r"#|---", lines[i])), len(lines))
    while not lines[end - 1].strip():
        end -= 1
    lines.insert(end, "- [ ] " + point)
    return "\n".join(lines)


p = argparse.ArgumentParser()
p.add_argument("message")
p.add_argument("files", nargs="*")
p.add_argument("--log")
p.add_argument("--tick", action="append", default=[])
p.add_argument("--add", action="append", nargs=2, default=[])
p.add_argument("--now")
p.add_argument("--set", action="append", nargs=2, default=[])
a = p.parse_args()

top = Path(git("rev-parse", "--show-toplevel"))
file = top / "tasks.md"
text = file.read_text()
# The line before this one could not know its own number yet.
text = text.replace("| *this one* |", f"| `{git('log', '-1', '--format=%h')}` |")
text = re.sub(r"\*\*Last update: [^*]*\*\*", time.strftime("**Last update: %-d %B %Y, %H:%M IST.**"), text, count=1)
for part in a.tick:
    text = tick(text, part)
for section, point in a.add:
    text = add(text, section, point)
if a.now:
    text = row(text, "Resume here", a.now)
for name, value in a.set:
    text = row(text, name, value)
head = "| Time | Commit | What |\n|---|---|---|\n"
if text.count(head) != 1:
    sys.exit("the Log's table was not found")
text = text.replace(head, head + f"| {time.strftime('%H:%M')} | *this one* | {(a.log or a.message).replace('|', '/')} |\n")
file.write_text(text)
git("add", "--", "tasks.md", *a.files, cwd=top if not a.files else None)
git("commit", "-q", "-m", a.message + "\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>")
git("push", "-q", "origin", "HEAD")
print(git("log", "-1", "--format=%h %s"))
left = git("status", "--short")
if left:
    print("not committed:\n" + left)
