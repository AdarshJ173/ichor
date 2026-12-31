"""Compare complete Linux browser processes on the same Wayland display.

tools/headless.sh 1280x900 python3 tools/compare.py --rounds 5 --tabs 12
No personal profiles. Every timed page acknowledges two visible animation frames.
"""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import signal
import statistics
import subprocess
import sys
import tempfile
import time

import psutil

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "tests/ui"))
from fixture import site
from ichor import Seat

NAMES = ("Ichor", "Chrome", "Brave", "Zen")
# No automation interfaces or engine-specific timing APIs. The page itself reports to the fixture.
HTML = """<!doctype html><title>Reading room</title><meta charset=utf-8>
<style>body{margin:auto;max-width:780px;font:17px/1.5 system-ui}article{display:grid;grid-template-columns:1fr 2fr;gap:16px}
h3{font-size:1em}p{margin:12px 0}section{padding:12px;border-bottom:1px solid #ddd}</style>
<h1>Reading room</h1><article>""" + "".join(
    f"<section><h3>Chapter {i}</h3><p>The quick brown fox jumps over the lazy dog. <em>Some text</em> to lay out.</p></section>"
    for i in range(160)) + """</article><script>
let sent = false;
function shown() {
    if (sent || document.visibilityState !== 'visible') return;
    requestAnimationFrame(() => requestAnimationFrame(() => {
        if (sent || document.visibilityState !== 'visible') return;
        sent = true;
        fetch('/paint' + location.pathname).catch(()=>{});
    }));
}
document.addEventListener('visibilitychange', shown);
shown();
</script>"""


def total_memory(proc):
    parent = psutil.Process(proc.pid)
    parts = {}
    total = 0
    seen, denied = 0, 0
    for p in [parent, *parent.children(recursive=True)]:
        try:
            smaps = Path(f"/proc/{p.pid}/smaps_rollup").read_text()
            kib = sum(int(line.split()[1]) for line in smaps.splitlines() if line.startswith("Pss:"))
            name = p.name()
            parts[name] = parts.get(name, 0) + kib
            total += kib
            seen += 1
        except PermissionError:
            denied += 1
        except (FileNotFoundError, ProcessLookupError, psutil.NoSuchProcess):
            pass
    return dict(pss_mib=round(total / 1024, 1) if not denied else None, processes=seen, inaccessible=denied,
                pss_by_process={k: round(v / 1024, 2) for k, v in parts.items()})


def command(browser, home, pages, binary):
    profile = home / "profile"
    profile.mkdir(exist_ok=True)
    if browser == "Ichor":
        return [str(binary), *pages]
    if browser == "Zen":
        prefs = {"browser.shell.checkDefaultBrowser": False, "browser.aboutwelcome.enabled": False,
                 "browser.startup.page": 0, "browser.startup.homepage": "about:blank",
                 "browser.startup.firstrunSkipsHomepage": False, "browser.tabs.warnOnClose": False,
                 "zen.welcome-screen.seen": True, "zen.welcome-screen.enabled": False,
                 "browser.sessionstore.resume_from_crash": False, "datareporting.policy.dataSubmissionEnabled": False,
                 "browser.ctrlTab.sortByRecentlyUsed": False, "browser.startup.homepage_override.mstone": "ignore"}
        (profile / "user.js").write_text("".join(f'user_pref("{k}", {json.dumps(v)});\n' for k, v in prefs.items()))
        return ["zen-browser", "-no-remote", "-new-instance", "-profile", str(profile), *pages]
    return ["brave" if browser == "Brave" else "google-chrome-stable", "--no-first-run",
            "--no-default-browser-check", "--ozone-platform=wayland", "--user-data-dir=" + str(profile),
            "--password-store=basic", "--disable-sync", "--disable-background-networking",
            "--disable-session-crashed-bubble", "--disable-features=PrivacySandboxSettings4", *pages]


def terminate(proc):
    # Only processes from the private process group started below.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if proc.poll() is not None:
            return
        try:
            os.killpg(proc.pid, sig)
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            continue
        except ProcessLookupError:
            return


def run_one(browser, seat, count, binary, home, warmup=False, origins=1):
    requests, seen = {}, {}
    def reading(req):
        requests.setdefault(req.path, time.perf_counter())
        return HTML
    def painted(req):
        seen.setdefault(req.path.removeprefix("/paint"), time.perf_counter())
        return 204, {}, ""
    items = {f"/{i}": reading for i in range(count)}
    items.update({f"/paint/{i}": painted for i in range(count)})
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home/".config"),
               XDG_DATA_HOME=str(home/".local/share"), XDG_CACHE_HOME=str(home/".cache"),
               XDG_STATE_HOME=str(home/".local/state"), MOZ_ENABLE_WAYLAND="1", MOZ_CRASHREPORTER_DISABLE="1")
    origins = min(count, origins)
    with ExitStack() as stack, (home / "run.log").open("w") as log:
        sites = [stack.enter_context(site(items, host=f"127.0.0.{i+1}")) for i in range(origins)]
        urls = [f"{sites[i % origins][0]}/{i}" for i in range(count)]
        args = command(browser, home, urls, binary)
        start = time.perf_counter()
        proc = subprocess.Popen(args, env=env, start_new_session=True, stdout=log, stderr=log)
        try:
            while not seen and time.perf_counter() < start + 16 and proc.poll() is None:
                time.sleep(.01)
            if not seen:
                raise RuntimeError(f"No visible frame. Exit {proc.poll()}, requests {[log[:10] for _, log in sites]}. " +
                                   (home / "run.log").read_text(errors="replace")[-650:])
            # Attribute both portions to the same tab, even when a browser
            # fetches the background tabs before it displays the selected one.
            path, frame = min(seen.copy().items(), key=lambda item: item[1])
            request = requests[path]
            time.sleep(.6)
            flips = 0
            while len(seen) < count and flips < count + 3:
                old = len(seen)
                seat.press("ctrl+pagedown")
                flips += 1
                end = time.perf_counter() + 2.5
                while len(seen) == old and time.perf_counter() < end:
                    time.sleep(.015)
            if len(seen) < count:
                raise RuntimeError(f"Only {len(seen)} out of {count} tabs acknowledged visible frames")
            time.sleep(1 if warmup else 2)
            return dict(browser=browser, tabs=count, origins=origins, first_page_ms=round((frame - start) * 1000, 1),
                        request_ms=round((request - start) * 1000, 1), request_to_frame_ms=round((frame - request) * 1000, 1),
                        visible=len(seen), **total_memory(proc))
        finally:
            terminate(proc)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--tabs", type=int, default=12)
    ap.add_argument("--origins", type=int, default=1, help="Distinct loopback sites to cycle through")
    ap.add_argument("--browser", nargs="+", choices=NAMES, default=NAMES)
    ap.add_argument("--binary", type=Path, default=BASE / "build/ichor")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.rounds < 1 or not 1 <= args.tabs <= 100:
        ap.error("Choose at least one round and 1 to 100 tabs")
    if not os.environ.get("ICHOR_ROOT"):
        ap.error("Run inside tools/headless.sh to isolate the display and profiles")
    args.binary = args.binary.resolve()
    if not 1 <= args.origins <= args.tabs:
        ap.error("Choose between 1 and --tabs distinct sites")
    seat = Seat()
    result = []
    with tempfile.TemporaryDirectory(dir=os.environ["ICHOR_ROOT"]) as directory:
        homes = {name: Path(directory) / name for name in args.browser}
        for name, home in homes.items():
            home.mkdir()
            print("warmup", run_one(name, seat, 1, args.binary, home, True), flush=True)
        for n in range(args.rounds):
            order = list(args.browser)
            random.Random(n).shuffle(order)
            for name in order:
                for tabs in sorted({1, args.tabs}):
                    # Retain caches and browser preferences, with no tabs from the previous launch.
                    marker = homes[name] / ".local/share/ichor/session.json"
                    if marker.exists():
                        marker.unlink()
                    row = run_one(name, seat, tabs, args.binary, homes[name], origins=args.origins)
                    row["round"] = n + 1
                    result.append(row)
                    print(json.dumps(row), flush=True)
                    if args.out:
                        args.out.write_text(json.dumps(result, indent=2) + "\n")
    for name in args.browser:
        for tabs in sorted({1, args.tabs}):
            data = [r for r in result if r["browser"] == name and r["tabs"] == tabs]
            print(name, tabs, {k: statistics.median(r[k] for r in data) if all(r[k] is not None for r in data)
                               else None for k in ("first_page_ms", "request_ms", "request_to_frame_ms", "pss_mib")})


if __name__ == "__main__":
    main()
