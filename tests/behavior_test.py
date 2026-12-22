# SPDX-License-Identifier: GPL-3.0-only
"""Integration tests for Lyra using an isolated session and simulated KWin."""

import json
import os
from pathlib import Path

from fixtures import bus, register

from lyra import DB, PATH, PLAYER, PREFIX, PROP, Gio, GLib, Lyra, V, settings

register()


def wait(ms=120):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


def connect():
    return Gio.DBusConnection.new_for_address_sync(
        os.environ["DBUS_SESSION_BUS_ADDRESS"],
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
        | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
        None,
        None,
    )


def own(b, name):
    assert b.call_sync(
        DB, "/org/freedesktop/DBus", DB, "RequestName", V("(su)", (name, 4)), None, 0, 2000, None
    ).unpack() == (1,)


kw = connect()
own(kw, "org.kde.KWin")


def window(appid="spotify", pid=987654, event="active"):
    data = json.dumps([event, str(pid), appid, "", appid + ".desktop"])
    kw.call(
        app.bus.get_unique_name(),
        "/Lyra",
        "io.github.lyra.MusicOSD",
        "Window",
        V("(s)", (data,)),
        None,
        0,
        1000,
        None,
        None,
    )


def reg(path, name, xml):
    info = Gio.DBusNodeInfo.new_for_xml(
        '<node><interface name="' + name + '">' + xml + "</interface></node>"
    ).interfaces[0]

    def kwmethod(b, s, o, i, m, v, inv):
        if m == "loadScript":
            assert Path(v.unpack()[0]).name == "focus.js"
            inv.return_value(V("(i)", (12,)))
        elif m == "unloadScript":
            inv.return_value(V("(b)", (True,)))
        else:
            inv.return_value(None)
            window()

    kw.register_object(path, info, kwmethod, None, None)


reg(
    "/Scripting",
    "org.kde.kwin.Scripting",
    '<method name="unloadScript"><arg type="s" direction="in"/><arg type="b" direction="out"/></method><method name="loadScript"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="i" direction="out"/></method>',
)
reg("/Scripting/Script12", "org.kde.kwin.Script", '<method name="run"/>')
events = []


class Stub:
    shown = False

    def show(self):
        self.shown = True
        events.append("show")

    def hide(self):
        self.shown = False

    def refresh(self):
        pass


app = Lyra(settings({}, []))
app.panel = Stub()
app.focus.start()


def change(src, **values):
    src.emit_signal(None, PATH, PROP, "PropertiesChanged", V("(sa{sv}as)", (PLAYER, values, [])))


def seek(value):
    bus.emit_signal(None, PATH, PLAYER, "Seeked", V("(x)", (value,)))


wait(550)
assert app.blocked() and not events
change(bus, PlaybackStatus=V("s", "Paused"))
wait()
assert not events
window("konsole")
wait()
change(bus, PlaybackStatus=V("s", "Playing"))
wait()
assert len(events) == 1 and app.panel.shown
app.players[app.active]["_pid"] = os.getpid()  # TCP test buses do not provide Unix credentials
window("org.other.Test", os.getpid())
wait()
assert not app.panel.shown
app.opts.show_focused = True
change(bus, PlaybackStatus=V("s", "Paused"))
wait()
assert app.panel.shown
app.opts.show_focused = False
window("spotify")
wait()
assert not app.panel.shown
window("konsole")
wait()
change(bus, PlaybackStatus=V("s", "Playing"))
wait()
app.panel.hide()
events.clear()
print("KWin activation, startup snapshot, PID, app ID and override passed")
app.opts.track_popup = False
seek(82_000_000)
seek(0)
wait(200)
assert len(events) == 1
seek(0)
wait()
assert len(events) == 1
change(bus, Position=V("x", 70_000_000))
change(bus, Position=V("x", 130_000))
wait(200)
assert len(events) == 2
app.opts.reset_popup = False
seek(60_000_000)
seek(0)
wait(200)
assert len(events) == 2
app.opts.reset_popup = True
seek(70_000_000)
seek(0)
change(bus, Metadata=V("a{sv}", {"xesam:title": V("s", "Next")}))
wait(200)
assert len(events) == 2
print("Seeked and Position restarts, duplicate suppression, independence, track changes passed")
window("spotify", event="removed")
wait()
assert not app.panel.shown and app.active
other = connect()
own(other, PREFIX + "elisa")
wait()
change(
    other, PlaybackStatus=V("s", "Paused"), Metadata=V("a{sv}", {"xesam:title": V("s", "Other")})
)
wait()
assert app.active == bus.get_unique_name()
app.show()
app.load_cover({"mpris:artUrl": Path("lyra.png").resolve().as_uri()})
bus.close_sync(None)
wait(250)
assert (
    app.active == other.get_unique_name() and not app.panel.shown and not app.job and not app.cover
)
change(other, PlaybackStatus=V("s", "Playing"))
wait()
assert app.panel.shown
evicted = []
app.evict = lambda: evicted.append(True)
other.close_sync(None)
wait()
assert app.active is None and not app.players and not app.cache and not app.panel.shown
wait(5100)
assert evicted == [True]
print("Tray, active player closure, cancellation, fallback, final exit release passed")
