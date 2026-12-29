"""YouTube's player is told which ads to show together with the video. Ichor takes them out: on YouTube only, and only while
it blocks ads there. A local proxy stands in for YouTube, so this never needs the public internet."""
import json
import os
from pathlib import Path

from fixture import site
from ichor import Ichor, Seat

VIDEO = {"videoDetails": {"title": "A walk"}, "adPlacements": [1], "adSlots": [2], "playerAds": [3], "adBreakHeartbeatParams": "4"}
PAGE = """<title>Watch</title><script>var ytInitialPlayerResponse = %s;
const left = o => Object.keys(o).sort().join();
(async () => {
  const get = path => fetch('/youtubei/v1/' + path), seen = [left(ytInitialPlayerResponse)];
  seen.push(left(await (await get('player')).json()));
  const both = JSON.parse(await (await get('get_watch')).text());
  seen.push(left(both[0].playerResponse), left(both[1]));
  seen.push(left((await (await get('reel/reel_item_watch')).json()).overlay));
  window.seen = seen;
})()</script>""" % json.dumps(VIDEO)
JSON = {"Content-Type": "application/json"}
PAGES = {
    "/watch": PAGE,
    "/youtubei/v1/player": (200, JSON, json.dumps(VIDEO)),
    "/youtubei/v1/get_watch": (200, JSON, json.dumps([{"playerResponse": VIDEO}, {"watchNextResponse": {}}])),
    "/youtubei/v1/reel/reel_item_watch": (200, JSON, json.dumps({"overlay": {"reelPlayerOverlayRenderer": {}, "shortsAdsRenderer": {"adSlots": [1]}}})),
}
CLEAN = ["videoDetails"] * 3 + ["watchNextResponse", "reelPlayerOverlayRenderer"]
WHOLE = [",".join(sorted(VIDEO))] * 3 + ["watchNextResponse", "reelPlayerOverlayRenderer,shortsAdsRenderer"]


def sees(b, address, wanted):
    at = lambda s: s["tabs"][s["active"]]
    b.until(f"{address} with {wanted[0]}", lambda s: at(s)["url"] == address and not at(s)["loading"] and b.eval("window.seen || []") == wanted)


if __name__ == "__main__":
    keys = Seat()
    with site(PAGES) as (proxy, log):
        os.environ.update(http_proxy=proxy, https_proxy=proxy, GIO_USE_PROXY_RESOLVER="libproxy")
        with Ichor("http://www.youtube.com/watch") as b:
            sees(b, "http://www.youtube.com/watch", CLEAN)
            keys.press("ctrl+shift+e")
            sees(b, "http://www.youtube.com/watch", WHOLE)
            keys.press("ctrl+shift+e")
            sees(b, "http://www.youtube.com/watch", CLEAN)
            b.ask("open http://www.example.org/watch")
            sees(b, "http://www.example.org/watch", WHOLE)
        # Switched off, it is off from the very first page.
        saved = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "preferences.json"
        saved.write_text(json.dumps({"shield": False}))
        with Ichor("http://www.youtube.com/watch") as b:
            sees(b, "http://www.youtube.com/watch", WHOLE)
    print("YouTube's ads left out of the first page and of later answers, with the pause, other sites and the switch respected")
