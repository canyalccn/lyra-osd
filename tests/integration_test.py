# SPDX-License-Identifier: GPL-3.0-only
"""Run with dbus-run-session -- python test.py. No external music player needed."""

import gc
import shutil
import tempfile
import time
import tracemalloc
from pathlib import Path

from fixtures import bus, calls, notes, props, register

from covers import local, read_cover
from lyra import NOTE, NP, PATH, PLAYER, PROP, GLib, Lyra, V, permitted, settings, volume
from media import clean_props, eligible
from panel import hit

meta = {"xesam:title": "Midnight City", "xesam:artist": ["M83"], "xesam:album": "Hurry Up"}
policy = settings({}, []).policy
assert eligible("firefox.instance_1", {"xesam:url": "x.mp3"}, policy)
assert not eligible("spotify", {"xesam:mimeType": "video/mp4"}, policy)
assert eligible("unknown", meta, policy)
assert not eligible("vlc", {"xesam:title": "Example"}, policy)
assert hit(142, 65) == "PlayPause" and hit(250, 65) == "slider"
assert volume({"Volume": 1.7}) == 100 and volume({}) is None
assert not permitted({"CanPause": False, "PlaybackStatus": "Playing"}, "PlayPause")
print("Filter and input checks passed", flush=True)
register()
app = Lyra(settings({"native_notifications": True}, []))


def wait(ms=250):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


def change(data, iface=PLAYER):
    bus.emit_signal(
        None,
        PATH if iface == PLAYER else NP,
        PROP,
        "PropertiesChanged",
        V("(sa{sv}as)", (iface, data, [])),
    )


wait(550)
assert len(notes) == 1 and notes[0][3] == "Midnight City" and "Pause" in notes[0][5], notes
bus.emit_signal(None, NP, NOTE, "ActionInvoked", V("(us)", (33, "PlayPause")))
wait()
assert "PlayPause" in calls, calls
change({"PlaybackStatus": V("s", "Paused")})
wait()
assert notes[-1][1] == 33 and "Play" in notes[-1][5], notes
app.set_volume(55)
wait()
assert props["Volume"].unpack() == 0.55
change({"Inhibited": V("b", True)}, NOTE)
wait()
change({"PlaybackStatus": V("s", "Playing")})
wait()
assert len(notes) == 2 and app.inhibited
change({"Inhibited": V("b", False)}, NOTE)
wait()
for i in range(100):
    change({"PlaybackStatus": V("s", "Paused" if i % 2 == 0 else "Playing")})
wait(450)
assert len(notes) == 3, len(notes)
app.opts.fullscreen = True
app.inhibit(True)
assert not app.inhibited
app.opts.fullscreen = False


assert not local("https://example.org/x.png") and not local("file://host/path")
assert not read_cover("https://example.org/cover.jpg", "spotify:track:123")
with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "cover.jpg"
    shutil.copyfile("lyra.png", f)
    assert len(read_cover("", (Path(d) / "song.flac").as_uri())[0]) == 62208
    more = dict(props["Metadata"].unpack())
    more["mpris:artUrl"] = f.as_uri()
    more["xesam:title"] = "Updated"
    change(
        {
            "Metadata": V(
                "a{sv}", {k: V("as" if isinstance(v, list) else "s", v) for k, v in more.items()}
            )
        }
    )
    wait(900)
    assert "image-data" in notes[-1][6] and app.cover
print("Local art and fullscreen DND override passed")
cfg = settings({}, [])
assert cfg.overlay and cfg.remote and cfg.fullscreen and not cfg.fade_in
assert not settings({"allow_fullscreen": False}, []).fullscreen
app.opts = cfg
events = []


class Dummy:
    shown = False

    def show(self):
        events.append(time.monotonic())
        self.shown = True

    def refresh(self):
        pass

    def hide(self):
        self.shown = False


app.panel = Dummy()
before = time.monotonic()
change({"PlaybackStatus": V("s", "Paused")})
wait(100)
assert events and events[0] - before < 0.095
print("Mock notification to show call, ms:", round((events[0] - before) * 1000, 2))
bus.call(
    app.bus.get_unique_name(),
    "/Lyra",
    "io.github.lyra.MusicOSD",
    "Key",
    V("(s)", ("Next",)),
    None,
    0,
    1000,
    None,
    None,
)
wait(200)
assert len(events) == 2 and "Next" in calls
print("Direct key path passed")
app.opts.track_popup = False
change({"PlaybackStatus": V("s", "Playing")})
wait()
count = len(events)
app.panel.shown = False


def next_song(index):
    change({"Metadata": V("a{sv}", {"xesam:title": V("s", "Song " + str(index))})})


next_song(1)
wait()
assert len(events) == count and not app.panel.shown
app.opts.track_popup = True
next_song(2)
wait()
assert len(events) == count + 1
assert clean_props({"name": "ignored", "Metadata": 123, "Volume": float("inf")}) == {"Metadata": {}}
print("Track option and metadata validation passed")
with tempfile.TemporaryDirectory() as d:
    app.stop_art()
    app.cache.clear()
    paths = []
    for i in range(10):
        f = Path(d) / str(i)
        shutil.copyfile("lyra.png", f)
        paths.append(f.as_uri())
    for n in range(100):
        app.load_cover({"mpris:artUrl": paths[n % 10]})
    assert app.waiting and not app.child

    def done():
        for j in range(90):
            if not app.job:
                break
            wait(20)
        assert app.cover and len(app.cover[0]) == 62208

    done()
    assert len(app.cache) == 1
    for u in paths:
        app.load_cover({"mpris:artUrl": u})
        done()
    assert len(app.cache) == 8
    app.stop_art()
    app.load_cover({"mpris:artUrl": paths[-1]})
    assert app.cover and not app.job
    print("Fast skips, fresh cover processes and bounded cache passed")
bus.close_sync(None)
wait()
assert not app.players and not app.active
print("D-Bus checks passed", calls)
p = {"name": "spotify", "Metadata": meta, "PlaybackStatus": "Playing", "Volume": 0.5}
app.players[":test"] = p
app.inhibited = True
tracemalloc.start()
for i in range(51000):
    p["Metadata"] = dict(meta, **{"xesam:title": str(i)})
    app.update(":test")
    if i in (999, 50999):
        gc.collect()
        print(i + 1, "updates, live traced Python bytes:", tracemalloc.get_traced_memory()[0])
