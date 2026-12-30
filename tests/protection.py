"""Exercise list validation, interrupted downloads, conditional requests and atomic replacement."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import protection as p

with tempfile.TemporaryDirectory() as folder:
    cache = Path(folder)
    source = p.Source("test", 2, "EasyList", "https://example.org/test")
    original = b"! Title: EasyList\n##.old\n"
    target = cache / "test.txt"
    target.write_bytes(original)

    def download(args, **opts):
        assert args[1] == "-q" and args[args.index("--proto")+1] == "=https"
        assert args[args.index("--proto-redir")+1] == "=https"
        if status == b"error":
            raise subprocess.CalledProcessError(18, "curl")
        Path(args[args.index("-o")+1]).write_bytes(body)
        Path(args[args.index("--etag-save")+1]).write_bytes(b'"valid"')
        return status

    with tempfile.TemporaryDirectory(dir=cache) as staging, patch.object(p.subprocess, "check_output", download):
        work = Path(staging)
        for status, body in [(b"error", b""), (b"200", b"! Title: EasyList\n"),
                             (b"200", b"<!DOCTYPE html>\n! Title: EasyList\n"), (b"200", b"! Title: Bad\n##.old\n")]:
            assert p.fetch(source, cache, work, True) == (target, None)
            assert target.read_bytes() == original
        status, body = b"200", b"! Title: EasyList\n##.new\n"
        assert p.fetch(source, cache, work, True) == (target, True)
        status = b"304"
        assert p.fetch(source, cache, work, True) == (target, False)
        assert target.read_bytes() == body
        p.publish(cache / "live", original, work)
        with (cache / "live").open("rb") as old:
            p.publish(cache / "live", body, work)
            assert old.read() == sha256(original).digest() + original
            assert (cache / "live").read_bytes() == sha256(body).digest() + body
        with patch.object(p, "PHISHING", source):
            assert p.domain_hashes(b"AA.Test\nBB.test\n") == b"".join(sorted(sha256(s).digest()[:16] for s in (b"aa.test", b"bb.test")))
            try:
                p.domain_hashes(b"aa.test\nhttps://bb.test/\n")
                raise AssertionError("A URL is not a hostname")
            except ValueError:
                pass
print("Bad updates retained previous rules, valid downloads and revalidation passed")
