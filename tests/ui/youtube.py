"""YouTube's player is told which ads to show together with the video. Ichor takes them out: on YouTube only, and only while
it blocks ads there. Its requests ask for an answer without ads, because YouTube keeps a video back whose ads don't run.
A local proxy stands in for YouTube, so this never needs the public internet."""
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
# How YouTube's page starts its player and asks for the next video.
ASKS = """<title>Asks</title><script>
var ytInitialData = %s, ytInitialPlayerResponse = {videoDetails: {videoId: 'first'}, playabilityStatus: {status: 'OK'}, streamingData: {}, playerConfig: {playbackStartConfig: {startSeconds: 42}}%s};
window.yt = window.yt || {}; yt.player = yt.player || {}; yt.player.Application = {};
let args; yt.player.Application.create = (place, config) => { args = config.args };
yt.player.Application.create('player', {args: {raw_player_response: ytInitialPlayerResponse, more: 1}});
const client = name => ({client: {clientName: name}}), playbackContext = {}, asks = o => (JSON.parse(JSON.stringify(o)).playerRequest ?? JSON.parse(JSON.stringify(o))).params ?? 'plain';
const seen = [args.video_id ?? 'its own', args.start ?? 0, !!args.raw_player_response, args.more,
  asks({context: client('WEB'), videoId: 'a', playbackContext}), asks({context: client('WEB'), playerRequest: {videoId: 'b', playbackContext}}),
  asks({context: client('WEB'), videoId: 'c', playbackContext, params: 'CgNhYmM%%3D'}), asks({context: client('TV'), videoId: 'd', playbackContext}), asks({context: client('WEB'), videoId: 'e'})];
// One the server doesn't give out when asked like that: once more as the page would have asked.
document.write('<div id=movie_player></div>');
document.querySelector('#movie_player').loadVideoById = id => { window.seen = [...seen, id, asks({context: client('WEB'), videoId: id, playbackContext}), asks({context: client('WEB'), videoId: 'other', playbackContext})].map(String) };
JSON.parse('{"videoDetails": {"videoId": "a"}, "playabilityStatus": {"status": "OK"}, "streamingData": {}}');
JSON.parse('{"playerResponse": {"videoDetails": {"videoId": "b"}, "playabilityStatus": {"status": "UNPLAYABLE"}}}');
setTimeout(() => window.seen ??= seen.map(String), 900);
</script>"""
PAYS = '{topbar: {desktopTopbarRenderer: {logo: {topbarLogoRenderer: {iconImage: {iconType: "YOUTUBE_PREMIUM_LOGO"}}}}}}'
PAGES |= {"/asks": ASKS % ("{}", ", adSlots: [1]"), "/quiet": ASKS % ("{}", ""), "/pays": ASKS % (PAYS, ", adSlots: [1]")}
ASKED = {"asks": "first|42|false|1|eAFgAQ|eAFgAQ|CgNhYmN4AWAB|plain|plain|b|plain|eAFgAQ", "quiet": "its own|0|true|1|eAFgAQ|eAFgAQ|CgNhYmN4AWAB|plain|plain|b|plain|eAFgAQ",
         "pays": "its own|0|true|1|plain|plain|CgNhYmM%3D|plain|plain"}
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
            for name, wanted in ASKED.items():
                b.ask(f"open http://www.youtube.com/{name}")
                sees(b, f"http://www.youtube.com/{name}", wanted.split("|"))
            b.ask("open http://www.example.org/watch")
            sees(b, "http://www.example.org/watch", WHOLE)
        # Switched off, it is off from the very first page.
        saved = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "preferences.json"
        saved.write_text(json.dumps({"shield": False}))
        with Ichor("http://www.youtube.com/watch") as b:
            sees(b, "http://www.youtube.com/watch", WHOLE)
    print("YouTube's ads left out of the first page and of later answers and not waited for, with the pause, other sites and the switch respected")
