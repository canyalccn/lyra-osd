# SPDX-License-Identifier: GPL-3.0-only
"""Simulated player and notification service for private test buses."""

import os
import sys

from lyra import DB, NOTE, NP, PATH, PLAYER, PREFIX, Gio, V

meta = {"xesam:title": "Midnight City", "xesam:artist": ["M83"], "xesam:album": "Hurry Up"}
if "DBUS_SESSION_BUS_ADDRESS" not in os.environ:
    sys.exit("Run in a new dbus-run-session")
bus = Gio.DBusConnection.new_for_address_sync(
    os.environ["DBUS_SESSION_BUS_ADDRESS"],
    Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
    None,
    None,
)


def request(n):
    assert bus.call_sync(
        DB, "/org/freedesktop/DBus", DB, "RequestName", V("(su)", (n, 4)), None, 0, 2000, None
    ).unpack() == (1,)


def obj(path, name, methods, fn, props):
    xml = '<node><interface name="' + name + '">'
    for method, params in methods.items():
        xml += (
            '<method name="'
            + method
            + '">'
            + "".join('<arg type="' + t + '" direction="in"/>' for t in params.split())
        )
        if method == "Notify":
            xml += '<arg type="u" direction="out"/>'
        xml += "</method>"
    for k, val in props.items():
        xml += (
            '<property name="'
            + k
            + '" type="'
            + val.get_type_string()
            + '" access="'
            + ("readwrite" if k == "Volume" else "read")
            + '"/>'
        )
    info = Gio.DBusNodeInfo.new_for_xml(xml + "</interface></node>").interfaces[0]

    def setprop(b, s, o, i, k, val):
        props[k] = val
        return True

    bus.register_object(path, info, fn, lambda b, s, o, i, k: props[k], setprop)


calls = []
notes = []


def handle(b, s, o, i, m, v, inv):
    calls.append(m)
    if m == "Notify":
        notes.append(v.unpack())
        inv.return_value(V("(u)", (33,)))
    else:
        inv.return_value(None)


props = {
    "PlaybackStatus": V("s", "Playing"),
    "Metadata": V(
        "a{sv}", {k: V("as" if isinstance(v, list) else "s", v) for k, v in meta.items()}
    ),
    "Volume": V("d", 0.7),
}
obj(PATH, PLAYER, {"PlayPause": "", "Next": "", "Previous": ""}, handle, props)
obj(
    NP,
    NOTE,
    {"Notify": "s u s s s as a{sv} i", "CloseNotification": "u"},
    handle,
    {"Inhibited": V("b", False)},
)


def register():
    request(NOTE)
    request(PREFIX + "spotify")
