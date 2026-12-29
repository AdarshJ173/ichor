"""Network proof against actual EasyList and EasyPrivacy rules. No public sites."""

from fixture import site
from ichor import Ichor

html = """<!doctype html><title>Blocking proof</title>
<body>
<script>window.ran=[]</script>
<script src="/ads.bundle.js"></script>
<script src="/_vercel/insights/script.js"></script>
<script src="/friend.js"></script>
<script src="/next"></script>
<img src="/ads/banners/ad.jpg"><img src="/flowers.png">
<p class="ad-wrapper">Sponsored</p><p class="read-wrapper">Article</p>
"""
def js(name):
    return 200, {"Content-Type": "application/javascript"}, f"ran.push('{name}')"


def pages():
    return {"/": html,
            "/ads.bundle.js": js("ad"), "/_vercel/insights/script.js": js("tracker"),
            "/friend.js": js("friend"), "/ads-native.js": js("redirected"),
            "/next": (302, {"Location": "/ads-native.js"}, "")}


if __name__ == "__main__":
    with site(pages()) as (url, log), Ichor(url) as browser:
        browser.loaded()
        print("Server received", log, "scripts ran", browser.eval("ran"), "tab", browser.tab)
        browser.until("four blocked requests", lambda s: s["tabs"][0]["blocked"] >= 4, 3)
        assert browser.eval("ran") == ["friend"]
        assert "/flowers.png" in log and "/next" in log
        assert all(p not in log for p in ("/ads.bundle.js", "/_vercel/insights/script.js", "/ads/banners/ad.jpg", "/ads-native.js"))
        print("Blocked direct, redirected, tracking and image requests before the server")
