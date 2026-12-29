"""Prove Search's built-in filter runs on the first HTTP document, with and without a cache."""

from ichor import Ichor
from fixture import site

SLOTS = """<title>Filter fixture</title>
<div class="ad-slot">Advertisement</div>
<div class="read-slot">Story</div>
<script>window.first = [...document.querySelectorAll('div')].map(e => getComputedStyle(e).display)</script>"""


if __name__ == "__main__":
    with site({"/": SLOTS}) as (url, log):
        for launch in ("cold", "warm"):
            with Ichor(url) as b:
                b.loaded()
                print(launch, b.tab, b.eval("window.first"), b.eval("typeof RTCPeerConnection"))
                assert b.eval("window.first") == ["none", "block"]
                assert b.eval("typeof RTCPeerConnection") == "undefined"
                assert b.eval("typeof Notification === 'undefined' || Notification.permission !== 'granted'")
