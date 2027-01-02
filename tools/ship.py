#!/usr/bin/env python3
"""Bring your lane up to date, commit it together with the files named, and push the branch. Moving main is tools/land.sh.

Whose lane it is stands in build/who, for example claude-2 for lanes/claude-2.md.

usage: tools/ship.py "what is better for the person" FILE...
    --log "text"     the line for the Log, when it should say more than the commit's title
    --tick "text"    a part of an open point in your lane or in tasks.md: it is ticked, and its "How" lines go away. Can be repeated
    --add "## 2" "text"    a new open point in your lane, or in tasks.md when only that has such a heading. Can be repeated
    --now "text"     what comes next
    --set "row" "text"    a row of the table under "Right now" in tasks.md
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
who = top / "build" / "who"
if not who.exists():
    sys.exit("whose lane is this? Write its name to build/who, for example: echo claude-2 >build/who")
lane, shared = top / "lanes" / f"{who.read_text().strip()}.md", top / "tasks.md"
mine, ours = lane.read_text(), shared.read_text()
before = ours
# The line before this one could not know its own number yet, and a rebase may have changed it since.
mine = mine.replace("| *this one* |", f"| `{git('log', '-1', '--format=%h', '--', str(lane)) or '-'}` |")
for part in a.tick:
    if any(line.startswith("- [ ]") and part in line for line in mine.split("\n")):
        mine = tick(mine, part)
    else:
        ours = tick(ours, part)
for section, point in a.add:
    if any(line.startswith(section) for line in mine.split("\n")):
        mine = add(mine, section, point)
    else:
        ours = add(ours, section, point)
if a.now:
    mine, n = re.subn(r"(?m)^\*\*Next:\*\*.*$", lambda m: f"**Next:** {a.now}", mine, count=1)
    if not n:
        sys.exit("no line **Next:** in the lane")
for name, value in a.set:
    ours = row(ours, name, value)
head = "| Time | Commit | What |\n|---|---|---|\n"
if mine.count(head) != 1:
    sys.exit("the log's table was not found")
mine = mine.replace(head, head + f"| {time.strftime('%-d %b %H:%M')} | *this one* | {(a.log or a.message).replace('|', '/')} |\n")
lane.write_text(mine)
if ours != before:
    shared.write_text(re.sub(r"\*\*Last update: [^*]*\*\*", time.strftime("**Last update: %-d %B %Y, %H:%M IST.**"), ours, count=1))
git("add", "--", str(lane), str(shared), *a.files)
git("commit", "-q", "-m", a.message + "\n\nCo-Authored-By: Claude Code <noreply@anthropic.com>")
# A rebase before landing rewrites the branch, which only this worktree writes to.
git("push", "-q", "--force-with-lease", "-u", "origin", "HEAD")
print(git("log", "-1", "--format=%h %s"))
left = git("status", "--short")
if left:
    print("not committed:\n" + left)
