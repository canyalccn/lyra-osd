# SPDX-License-Identifier: GPL-3.0-only
"""Exercise real Gio calls and subscriptions against a private simulated accelerator."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from gi.repository import Gio, GLib

from config import settings
from shortcuts import API, COMPONENT, INTERFACE, SERVICE, SESSION, VolumeKeys

V = GLib.Variant
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def serve():
    xml = f"""<node><interface name="{API}">
    <method name="globalShortcutAvailable"><arg type="(ai)"/><arg type="s"/><arg direction="out" type="b"/></method>
    <method name="doRegister"><arg type="as"/></method>
    <method name="setShortcutKeys"><arg type="as"/><arg type="a(ai)"/><arg type="u"/><arg direction="out" type="a(ai)"/></method>
    <method name="unregister"><arg type="s"/><arg type="s"/><arg direction="out" type="b"/></method>
    </interface></node>"""
    registered = set()

    def emit(component, name, member="globalShortcutPressed"):
        bus.emit_signal(
            None, "/component/" + component, INTERFACE, member, V("(ssx)", (component, name, 0))
        )

    def send():
        emit("kmix", "increase_volume")
        emit("kmix", "increase_volume", "globalShortcutRepeated")
        emit("kmix", "mic_mute")
        emit("kmix", "increase_volume_small")
        emit("kmix", "mute")
        emit(COMPONENT, SESSION + "increase_volume")
        emit(COMPONENT, SESSION + "decrease_volume")
        emit(COMPONENT, SESSION + "mute")
        emit(COMPONENT, SESSION + "mute", "globalShortcutRepeated")

    def handle(b, s, o, i, m, v, inv):
        a = v.unpack()
        if m == "globalShortcutAvailable":
            seq = a[0][0]
            assert seq[0] in (0x05000072, 0x05000070, 0x05000071)
            inv.return_value(V("(b)", (seq[0] != 0x05000070,)))
        elif m == "doRegister":
            assert a[0][0] == COMPONENT and a[0][1] != SESSION + "decrease_volume"
            registered.add(a[0][1])
            inv.return_value(None)
        elif m == "setShortcutKeys":
            assert a[2] == 6 and a[0][1] in registered
            inv.return_value(V("(a(ai))", (a[1],)))
            if len(registered) == 2:
                GLib.timeout_add(60, send)
        elif m == "unregister":
            registered.remove(a[1])
            inv.return_value(V("(b)", (True,)))
            if not registered:
                GLib.timeout_add(50, loop.quit)

    info = Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]
    bus.register_object("/kglobalaccel", info, handle, None, None)
    bus.call_sync(
        "org.freedesktop.DBus",
        "/org/freedesktop/DBus",
        "org.freedesktop.DBus",
        "RequestName",
        V("(su)", (SERVICE, 4)),
        None,
        0,
        2000,
        None,
    )
    loop = GLib.MainLoop()
    loop.run()


if "--service" in sys.argv:
    serve()
    sys.exit()
events = []
app = SimpleNamespace(opts=settings({}, []), bus=bus, volume_key=lambda *args: events.append(args))
assert app.opts.app_volume_shortcuts and app.opts.show_on_volume_keys
app.opts.app_volume_shortcuts = app.opts.show_on_volume_keys = False
keys = VolumeKeys(app)
keys.start()
assert not keys.watcher and not keys.subscriptions
app.opts.app_volume_shortcuts = app.opts.show_on_volume_keys = True
keys.start()
proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--service"])
try:
    loop = GLib.MainLoop()

    def check():
        if len(events) >= 5:
            loop.quit()
            return False
        return True

    GLib.timeout_add(50, check)
    GLib.timeout_add(4000, loop.quit)
    loop.run()
    assert events == [
        ("system", "increase_volume"),
        ("system", "increase_volume"),
        ("system", "mute"),
        ("app", "increase_volume"),
        ("app", "mute"),
    ], events
    keys.stop()
    assert proc.wait(timeout=2) == 0
    print("KGlobalAccel registration, conflict, actions, repeats and cleanup passed")
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait()
