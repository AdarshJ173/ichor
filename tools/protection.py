#!/usr/bin/python3 -I
"""Fetch only text over HTTPS. Compile with the installed engine and publish immutable data, never code."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


@dataclass(frozen=True)
class Source:
    name: str
    minimum: int
    title: str
    url: str
    hours: int = 24


AD_LISTS = (
    Source("easylist", 10000, "EasyList", "https://easylist.to/easylist/easylist.txt"),
    Source("easyprivacy", 10000, "EasyPrivacy", "https://easylist.to/easylist/easyprivacy.txt"),
    Source("adguard", 10000, "AdGuard", "https://filters.adtidy.org/extension/ublock/filters/2_without_easylist.txt"),
    Source("ublock", 5000, "uBlock", "https://ublockorigin.github.io/uAssets/filters/filters.min.txt"),
    Source("unbreak", 500, "uBlock", "https://ublockorigin.github.io/uAssets/filters/unbreak.min.txt"),
    Source("quick", 50, "uBlock", "https://ublockorigin.github.io/uAssets/filters/quick-fixes.min.txt", 12),
    Source("indian", 1000, "IndianList", "https://easylist-downloads.adblockplus.org/indianlist.txt"),
)
PHISHING = Source("phishing", 10000, "Phishing Army", "https://phishing.army/download/phishing_army_blocklist.txt", 4)
LIMIT = 24 * 1024 * 1024
DOMAIN = re.compile(rb"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z0-9][a-z0-9-]{0,62}")


def fresh(path, seconds):
    try:
        return 0 <= time.time() - path.stat().st_mtime < seconds
    except FileNotFoundError:
        return False


def read_list(path, source):
    if not 0 < path.stat().st_size <= LIMIT or path.is_symlink():
        raise ValueError("Bad file size or type")
    data = path.read_bytes()
    data.decode("utf-8")
    title = (b"#" if source == PHISHING else b"!") + b" Title: " + source.title.encode()
    if (not any(line.lower().startswith(title.lower()) for line in data[:4096].splitlines())
            or data.count(b"\n") < source.minimum or b"\0" in data or data.lstrip().startswith(b"<")):
        raise ValueError("Unrecognized or incomplete list")
    return data


def fetch(source, cache, work, force):
    target = cache / (source.name + ".txt")
    validator = target.with_suffix(".etag")
    current = None
    try:
        current = read_list(target, source)
    except (OSError, ValueError):
        pass
    if current and not force and fresh(target, source.hours * 3600):
        return target, False
    tmp = work / target.name
    tag = work / validator.name
    cmd = ["/usr/bin/curl", "-q", "--fail", "--silent", "--show-error", "--compressed",
           "--proto", "=https", "--proto-redir", "=https", "--location", "--max-redirs", "3",
           "--max-filesize", str(LIMIT), "--connect-timeout", "12", "--max-time", "50",
           "--etag-save", str(tag), "-o", str(tmp), "-w", "%{http_code}"]
    if current and validator.is_file() and validator.stat().st_size < 1024:
        cmd.extend(["--etag-compare", str(validator)])
    try:
        code = subprocess.check_output([*cmd, source.url], timeout=55)
        if code == b"304" and current:
            target.touch()
            return target, False
        if code != b"200":
            raise ValueError(f"HTTP {code!r}")
        data = read_list(tmp, source)
        if current and len(data) < len(current) // 2:
            raise ValueError("List unexpectedly shrank")
        if source == PHISHING:
            domain_hashes(data)
        # Drop the old validator first. After an interruption a full download is safe.
        validator.unlink(missing_ok=True)
        tmp.replace(target)
        if tag.exists():
            tag.replace(validator)
        return target, data != current
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"{source.name}: {exc}", file=sys.stderr)
        return (target if current else None), None


def domain_hashes(data):
    rows = [s.strip().lower() for s in data.splitlines() if s.strip() and not s.startswith(b"#")]
    names = {s for s in rows if len(s) <= 253 and DOMAIN.fullmatch(s)}
    if len(names) < PHISHING.minimum or len(names) < len(rows) * .95:
        raise ValueError("Malformed phishing list")
    # Sorted, fixed-width records let GTK do a binary search with no hash table on the heap.
    return b"".join(sorted(hashlib.sha256(name).digest()[:16] for name in names))


def publish(path, content, work):
    if not 0 < len(content) <= 64 * 1024 * 1024:
        raise ValueError("Invalid protection data size")
    temp = work / path.name
    with temp.open("wb") as f:
        f.write(hashlib.sha256(content).digest())
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def refresh(cache, compiler, own, force=False, build=False):
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    published = cache / "published"
    published.mkdir(mode=0o700, exist_ok=True)
    with (cache / "lock").open("a") as lock, TemporaryDirectory(dir=cache) as directory:
        fcntl.flock(lock, fcntl.LOCK_EX)
        work = Path(directory)
        sources = AD_LISTS if build else (*AD_LISTS, PHISHING)
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda src: fetch(src, cache, work, force), sources))
        lists = [path for path, _ in results[:len(AD_LISTS)]]
        if build:
            if None in lists or any(changed is None for _, changed in results):
                raise ValueError("Failed to download all requested lists")
            return 0
        if results[-1][0] and (force or results[-1][1] or not (published / "hosts.bin").exists()):
            publish(published / "hosts.bin", domain_hashes(read_list(results[-1][0], PHISHING)), work)
        if None not in lists:
            # Include the built-in rules in the identity, even when every server answered 304.
            state = cache / "inputs"
            # Older compiled lists hid consent and sign-in controls. Keep
            # the existing phishing cache, but never reuse that policy.
            target = published / "rules-v2.bin"
            fingerprint = hashlib.sha256()
            for path in [compiler, own, *lists]:
                fingerprint.update(hashlib.sha256(path.read_bytes()).digest())
            if force or not target.exists() or not state.exists() or state.read_bytes() != fingerprint.digest():
                out = work / "compiled"
                subprocess.run([compiler, out, *lists, own], check=True, timeout=45)
                if not 1024 * 1024 <= out.stat().st_size <= 64 * 1024 * 1024:
                    raise ValueError("Invalid compiled data")
                publish(target, out.read_bytes(), work)
                state.write_bytes(fingerprint.digest())
        partial = any(changed is None for _, changed in results)
        if not partial:
            (cache / "checked").touch()
        return 2 if partial else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, help="populate only the build's list directory")
    parser.add_argument("--refresh", action="store_true", help="check even fresh lists")
    args = parser.parse_args()
    os.umask(0o077)
    os.nice(15)
    here = Path(__file__).resolve().parent
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "ichor" / "protection-v1"
    if not args.build and not args.refresh and fresh(cache / "checked", 4 * 3600):
        return 0
    return refresh(args.build or cache, here / "ichor-filter", here / "own.txt", args.refresh, bool(args.build))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Protection update failed: {error}", file=sys.stderr)
        sys.exit(1)
