"""What Ichor costs: time to its first frame, and memory. Compares builds by running them in turns.

usage: tools/headless.sh python3 tools/cost.py RUNS LABEL=BINARY...   (binaries built from drive.main)
"""
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests" / "ui"))
from ichor import Ichor, Seat  # noqa: E402


def memory(pid, *kinds):
    """Megabytes of a process, from what the kernel counts under these names."""
    lines = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
    return sum(int(line.split()[1]) for line in lines if line.startswith(kinds)) / 1024


Seat()
runs = int(sys.argv[1])
builds = [a.split("=", 1) for a in sys.argv[2:]]
out = {name: [] for name, _ in builds}
for i in range(runs + 1):
    for name, binary in builds:
        with Ichor("about:blank", binary=binary) as b:
            b.loaded()
            time.sleep(.5)
            pid = b.process.pid
            row = b.state["marks"]["frame"] / 1e3 - b.started * 1e3, memory(pid, "Pss:"), memory(pid, "Private_")
            # The first round only warms the caches.
            if i:
                out[name].append(row)
for name, rows in out.items():
    f, p, q = zip(*rows)
    print(f"{name:8} first frame {statistics.median(f):6.1f} ms (from {min(f):.1f} to {max(f):.1f})   window process {statistics.median(p):6.1f} MB shared fairly, {statistics.median(q):5.1f} MB its own")
