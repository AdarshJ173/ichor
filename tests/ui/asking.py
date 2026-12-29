"""Pages that want something, and the questions a test has about them."""
import json
import os
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402


BUTTON = "<title>%s</title><style>button{position:fixed;inset:0;width:100%%;font:20px sans-serif;border:0;background:#dfe8dc}</style><button>%s</button><script>window.said='';const say=p=>p.then(v=>said=v??'done',e=>said=e.name);%s</script>"
CLICK = "document.querySelector('button').onclick=()=>say(%s)"
# How many ways out of this computer a page is shown. Only the number: the addresses are nobody's business.
WAYS = """const ways=async W=>{const c=new W.RTCPeerConnection(),all=[];c.createDataChannel('x');c.onicecandidate=e=>{if(e.candidate&&e.candidate.candidate)all.push(1)};
 await c.setLocalDescription(await c.createOffer());await new Promise(r=>setTimeout(r,900));
 const n=all.length+(c.localDescription.sdp.match(/^a=candidate/gm)||[]).length+(/^c=IN IP4 (?!0\\.0\\.0\\.0|127\\.)/m.test(c.localDescription.sdp)?1:0);c.close();return n};
 const frame=()=>{const f=document.createElement('iframe');document.body.append(f);return f.contentWindow};
 const tricks=async()=>{const N=RTCPeerConnection.prototype.constructor,F=frame();
 class Mine extends RTCPeerConnection{}
 const later=class{constructor(){const c=new RTCPeerConnection();c.setConfiguration({iceTransportPolicy:'all'});return c}};
 return (await Promise.all([window,F,{RTCPeerConnection:N},{RTCPeerConnection:Mine},{RTCPeerConnection:later},
 {RTCPeerConnection:Object.getPrototypeOf(new RTCPeerConnection()).constructor},{RTCPeerConnection:window.webkitRTCPeerConnection||N}].map(ways))).join()};"""
CALL = """const call=async()=>{const s=await navigator.mediaDevices.getUserMedia({video:true,audio:true});const a=new RTCPeerConnection(),b=new RTCPeerConnection();
 a.onicecandidate=e=>e.candidate&&b.addIceCandidate(e.candidate);b.onicecandidate=e=>e.candidate&&a.addIceCandidate(e.candidate);
 const v=document.createElement('video');v.muted=true;v.style='position:fixed;left:8px;top:8px;width:320px;pointer-events:none';document.body.append(v);b.ontrack=e=>{v.srcObject=e.streams[0];v.play()};
 s.getTracks().forEach(t=>a.addTrack(t,s));await a.setLocalDescription(await a.createOffer());await b.setRemoteDescription(a.localDescription);
 await b.setLocalDescription(await b.createAnswer());await a.setRemoteDescription(b.localDescription);window.stream=s;
 for(let i=0;i<200&&!(v.videoWidth&&v.currentTime>=.5);i++)await new Promise(r=>setTimeout(r,50));return v.videoWidth+' '+(v.currentTime>=.5)};"""
PAGES = {
    "/camera": BUTTON % ("Camera", "camera", CLICK % "navigator.mediaDevices.getUserMedia({video:true}).then(s=>{window.stream=s;return 'got it'})"),
    "/call": BUTTON % ("Call", "call", CALL + CLICK % "call()"),
    "/early": BUTTON % ("Early", "early", "say(navigator.mediaDevices.getUserMedia({audio:true}).then(()=>'got it'));"),
    "/pushy": BUTTON % ("Pushy", "pushy", "let times=0;const again=()=>{times++;navigator.mediaDevices.getUserMedia({audio:true}).catch(()=>setTimeout(again,60))};again();" + CLICK % "navigator.mediaDevices.getUserMedia({audio:true})"),
    "/place": BUTTON % ("Place", "place", "const at=()=>new Promise((y,n)=>navigator.geolocation.getCurrentPosition(()=>y('here'),e=>n({name:'code '+e.code}),{timeout:900}));say(at());"),
    "/notes": BUTTON % ("Notes", "notes", CLICK % "Notification.requestPermission().then(v=>{if(v=='granted')new Notification('Lunch',{body:'In ten minutes'});return v})"),
    "/copy": BUTTON % ("Copy", "copy", CLICK % "navigator.clipboard.writeText('from there')"),
    "/paste": BUTTON % ("Paste", "paste", CLICK % "navigator.clipboard.readText()"),
    "/ways": BUTTON % ("Ways", "ways", WAYS + "say(tricks())"),
    "/screen": BUTTON % ("Screen", "screen", CLICK % "navigator.mediaDevices.getDisplayMedia({video:true}).then(s=>{window.stream=s;return 'got it'})"),
    "/plain": "<title>Plain</title>",
}
DESKTOP = """<node><interface name="org.freedesktop.Notifications">
 <method name="GetCapabilities"><arg type="as" direction="out"/></method>
 <method name="GetServerInformation"><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/></method>
 <method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/><arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
 <method name="CloseNotification"><arg type="u" direction="in"/></method>
 <signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal></interface></node>"""


def desktop(shown):
    """The part of a desktop that shows notifications, on the test's own bus."""
    def call(bus, sender, path, iface, method, args, back):
        if method == "GetCapabilities":
            back.return_value(GLib.Variant("(as)", (["actions", "body"],)))
        elif method == "GetServerInformation":
            back.return_value(GLib.Variant("(ssss)", ("test", "test", "1", "1.2")))
        elif method == "Notify":
            shown.append((args[3], args[4], args[5], bus))
            back.return_value(GLib.Variant("(u)", (len(shown),)))
        else:
            back.return_value(None)

    def run():
        context = GLib.MainContext()
        context.push_thread_default()
        bus = Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        bus.register_object("/org/freedesktop/Notifications", Gio.DBusNodeInfo.new_for_xml(DESKTOP).interfaces[0], call, None, None)
        bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName", GLib.Variant("(su)", ("org.freedesktop.Notifications", 4)), None, 0, -1, None)
        GLib.MainLoop(context).run()
    threading.Thread(target=run, daemon=True).start()


def go(b, address):
    b.ask("open " + address)
    b.until(address, lambda s: s["tabs"][s["active"]]["url"] == address and not s["tabs"][s["active"]]["loading"], 15)
    time.sleep(.25)


def said(b, what, seconds=8):
    """What the page heard. A function says whether that is right."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = b.eval("window.said")
        if got:
            assert what(got) if callable(what) else got == what, f"{got!r}, not {what!r}"
            b.eval("window.said=''")
            return
        time.sleep(.05)
    raise AssertionError(f"the page never heard {what!r}")


def asks(b, address, what):
    b.until("the card", lambda s: s["want"] == f"{address} {what}")
    time.sleep(.55)  # it takes no clicks right after it came


def picture(b, name):
    if os.environ.get("PICTURES"):
        time.sleep(.35)
        b.shot(f"{os.environ['PICTURES']}/{name}.png")


def kept():
    saved = Path(os.environ["XDG_DATA_HOME"]) / "ichor" / "preferences.json"
    return {s["site"]: (s["yes"], s["no"]) for s in json.loads(saved.read_text()).get("sites", [])} if saved.exists() else {}


def quiet(b):
    b.log.flush()
    log = Path(b.log.name).read_text()
    assert "CRITICAL" not in log and "Gtk-WARNING" not in log, log
