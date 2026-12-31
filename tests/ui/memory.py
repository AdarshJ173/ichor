"""A page that takes ever more memory is stopped before it takes the computer with it, and nothing else is."""
import time

from fixture import site
from ichor import Ichor

GROWS = """<!doctype html><title>Grows</title><script>
const all = []; window.go = () => setInterval(() => { const a = new Uint8Array(8 << 20); for (let i = 0; i < a.length; i += 4096) a[i] = i; all.push(a); }, 20);
</script>"""


if __name__ == "__main__":
    with site({"/grows": GROWS, "/calm": "<!doctype html><title>Calm</title><input id=words value=kept>"}) as (url, log):
        with Ichor() as b:
            b.until("ready", lambda s: s["marks"]["frame"])
            b.ask("limit 600")
            b.ask(f"open {url.replace('127.0.0.1', 'localhost')}/calm")
            b.until("calm", lambda s: s["tabs"] and s["tabs"][s["active"]]["title"] == "Calm" and not s["tabs"][s["active"]]["loading"])
            b.eval("words.value = 'typed'; 0")
            b.ask(f"open {url}/grows")
            b.until("grows", lambda s: s["tabs"][s["active"]]["title"] == "Grows" and not s["tabs"][s["active"]]["loading"])
            calm, grows = next(t for t in b.state["tabs"] if t["title"] == "Calm"), b.tab
            assert calm["renderer"] != grows["renderer"], "each has a process of its own"
            time.sleep(1.2)
            assert not b.tab["crashed"], "a page that holds little may stay"
            start = time.monotonic()
            b.eval("go(); 0")
            b.until("stopped", lambda s: s["tabs"][s["active"]]["title"] == "This page used too much memory", 20)
            took = time.monotonic() - start
            page = b.eval("document.body.innerText")
            assert "Try again" in page and "Reload" in page, page
            b.eval("document.querySelector('a, button').click(); 0")
            b.until("back", lambda s: s["tabs"][s["active"]]["title"] == "Grows" and not s["tabs"][s["active"]]["loading"])
            assert b.eval("all.length") == 0
            at = next(i for i, t in enumerate(b.state["tabs"]) if t["title"] == "Calm")
            b.ask(f"show {at}")
            b.until("calm in front", lambda s: s["tabs"][s["active"]]["title"] == "Calm")
            assert b.eval("words.value") == "typed" and b.tab["renderer"] == calm["renderer"]
    print(f"A page that grows was stopped after {took:.1f} s and came back, the one beside it never noticed")
