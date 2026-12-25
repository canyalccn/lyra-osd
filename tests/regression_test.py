# SPDX-License-Identifier: GPL-3.0-only
"""Player and cover regressions. Run in a private D-Bus session."""

import base64
import json
import os
from io import BytesIO
from pathlib import Path

from PIL import Image

from focus import ids
from lyra import GLib, Lyra, settings

opts = settings({}, [])
opts.resumed = True
os.environ["LYRA_PRIORITY"] = json.dumps(["browser", ["browser", "music"]])
app = Lyra(opts)


class Panel:
    shown = False
    painted = None

    def refresh(self):
        self.painted = app.cover

    def show(self):
        self.shown = True
        self.refresh()

    def hide(self):
        self.shown = False
        app.idle_after_hide()


app.panel = Panel()


def add(sender, name):
    def get(dest, path, iface, method, args=None, fn=None):
        if method == "GetAll":
            fn(({"PlaybackStatus": "Playing", "Volume": 0.7, "Metadata": {"xesam:url": "a.mp3"}},))

    app.call = get
    app.add("org.mpris.MediaPlayer2." + name, sender, startup=True)


def event(sender, status="Playing", **meta):
    app.players[sender].update(
        PlaybackStatus=status, Metadata={"xesam:" + k: v for k, v in meta.items()}
    )
    app.update(sender)


add("music", "spotify")
add("browser", "firefox")
assert app.active == "browser" and not app.panel.shown
assert app.priority_snapshot() == ["browser", ["browser", "music"]]
opts.resumed = False
event("music", "Paused")
event("music")
assert app.active == "music"
event("browser", title="New track")
event("browser", title="New track", mimeType="audio/mpeg")
assert app.active == "music"
event("browser", "Paused", url="a.mp3")
event("browser", url="a.mp3")
assert app.active == "browser"
print("Idle priority, partial metadata and real resume passed")
app.opts.policy = (False, (), ())
app.focus.active = (0, ids("firefox"))
event("browser", title="Late")
assert not app.panel.shown
event("browser", title="Late", mimeType="audio/mpeg")
assert app.panel.shown
event("browser", title="Late", mimeType="video/mp4")
assert not app.panel.shown
print("Late music classification and late video suppression passed")
calls = []
app.call = lambda *args: calls.append(args[-1])
for level in (30, 40, 50):
    app.set_volume(level)
assert len(calls) == 1
calls.pop(0)(None)
assert len(calls) == 1
calls.pop(0)(())
assert app.players["browser"]["Volume"] == 0.5
app.set_volume(75)
calls.pop(0)(None)
assert app.players["browser"]["Volume"] == 0.5
print("Coalesced volume writes and failure recovery passed")
app.focus.active = None
event("browser", title="Track")


def finish():
    while app.job:
        GLib.MainContext.default().iteration(True)
    assert app.cover


p = app.players["browser"]
p["Metadata"]["mpris:artUrl"] = Path("lyra.png").resolve().as_uri()
app.update("browser")
finish()
assert app.panel.painted
del p["Metadata"]["mpris:artUrl"]
app.update("browser")
assert app.panel.painted is None and not app.cover
data = BytesIO()
Image.new("RGB", (200, 200)).save(data, format="PNG", compress_level=0)
meta = {"mpris:artUrl": "data:image/png;base64," + base64.b64encode(data.getvalue()).decode()}
app.load_cover(meta)
finish()
assert "mpris:artUrl" not in meta
thumb = app.cover
app.stop_art()
app.load_cover(meta)
assert app.cover == thumb and not app.job
print("Stale cover removal and embedded image release passed")

# A player can omit metadata while still reporting playback and seek events.
app.stop_art()
p.pop("Metadata", None)
app.focus_ready()
assert app.panel.shown and app.cover is None
app.panel.hide()
app.note_position("browser", 5_000_000)
app.note_position("browser", 0)
assert app.reset_timer
while app.reset_timer:
    GLib.MainContext.default().iteration(True)
assert app.panel.shown
print("Focus and restart without track metadata passed")

# Discard pending slider writes when the player withdraws Volume. A late
# reply must also leave a newer write untouched after support returns.
calls.clear()
app.set_volume(29)
app.set_volume(30)
old_reply = calls.pop()
app.changed(
    None,
    "browser",
    None,
    None,
    None,
    GLib.Variant("(sa{sv}as)", ("org.mpris.MediaPlayer2.Player", {}, ["Volume"])),
)
assert app.slider() == (None, False) and "_queued_volume" not in p
p["Volume"] = 0.42
app.set_volume(46)
old_reply(())
assert app.slider() == (46, False) and len(calls) == 1
calls.pop()(None)
assert app.slider() == (42, False)
print("Invalidated volume and late replies passed")
