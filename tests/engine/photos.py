"""A post photo should get the next connection ahead of Instagram's speculative thumbnails."""
import os
from pathlib import Path
import ssl
import sys
import time

sys.path.insert(0, "tests/ui")
from fixture import sealed, site
from ichor import Ichor

IG, OTHER, CDN = "www.instagram.com", "www.instagram.com.invalid", "images.cdninstagram.com"
PAGE = """<!doctype html><title>Photos</title><body>
<script>
let done = 0, failed = 0, arrival = 0, start = performance.now();
const explicit = location.search === "?high";
for (let i = 0; i < 24; ++i) {
    const hint = document.createElement("link");
    hint.as = "image";
    hint.rel = "preload";
    hint.crossOrigin = "anonymous";
    if (explicit) hint.fetchPriority = "high";
    const size = i % 2 ? 150 : 640;
    hint.href = "CDN/thumb?stp=dst-jpg_s" + size + "x" + size + "_q&n=" + i;
    hint.onload = () => ++done;
    hint.onerror = () => ++failed;
    document.head.append(hint);
}
const post = new Image();
setTimeout(() => {
    post.crossOrigin = "anonymous";
    post.width = 599;
    post.onload = () => arrival = Math.round(performance.now() - start);
    post.onerror = () => ++failed;
    document.body.append(post);
    post.src = "CDN/post";
}, 20);
</script>"""


def asset(request):
    if request.path.startswith("/thumb"):
        time.sleep(.12)
    return (200, {"Content-Type": "image/svg+xml", "Access-Control-Allow-Origin": "*", "Cache-Control": "max-age=90"},
            '<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="1440"><rect width="100%" height="100%" fill="teal"/></svg>')


def load(tls, host, suffix=""):
    pages = {"/thumb": asset, "/post": asset}
    with site(pages, tls=tls) as (origin, requests):
        pages["/"] = PAGE.replace("CDN", origin.replace("127.0.0.1", CDN))
        with Ichor(origin.replace("127.0.0.1", host) + "/" + suffix) as b:
            b.loaded()
            b.until("all thumbnails and the post", lambda _: b.eval("failed || (arrival && done === 24)"))
            ms, loaded, failed, width = b.eval("[arrival, done, failed, post.naturalWidth]")
            assert (loaded, failed, width) == (24, 0, 1440), (loaded, failed, width)
            assert requests.count("/post") == 1 and sum(r.startswith("/thumb") for r in requests) == 24
            before = sum(r.startswith("/thumb") for r in requests[:requests.index("/post")])
            print(host + suffix, "thumbnails ahead of the post:", before, "photo loaded in", ms, "ms")
            return before


if __name__ == "__main__":
    sealed(IG, OTHER, CDN, to="127.0.0.1")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    d = Path(os.environ["ICHOR_ROOT"]) / "tls"
    tls.load_cert_chain(d / "cert", d / "key")
    control = load(tls, OTHER)
    explicit = load(tls, IG, "?high")
    photo = load(tls, IG)
    # Test queue order, not wall-clock time or the exact number of open connections.
    assert control >= 18 and explicit >= 18, (control, explicit)
    assert photo < 12, "the full post still queued behind the gallery previews"
