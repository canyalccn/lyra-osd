# SPDX-License-Identifier: GPL-3.0-only
"""Session-only KGlobalAccel actions and passive observation of Plasma audio actions."""

import sys

from gi.repository import Gio, GLib

SERVICE = "org.kde.kglobalaccel"
API = "org.kde.KGlobalAccel"
INTERFACE = "org.kde.kglobalaccel.Component"
COMPONENT = "lyra_osd"
# Qt::Key and Qt::KeyboardModifier values encoded as a single QKeySequence.
KEYS = {"increase_volume": 0x01000072, "decrease_volume": 0x01000070, "mute": 0x01000071}
MODIFIERS = {"Ctrl": 0x04000000, "Alt": 0x08000000, "Shift": 0x02000000, "Meta": 0x10000000}
SESSION = "_k_session:"
SET_PRESENT = 2
NO_AUTOLOAD = 4
V = GLib.Variant


class VolumeKeys:
    def __init__(self, app):
        self.app = app
        self.bus = app.bus
        self.owner = None
        self.actions = set()
        self.subscriptions = []
        self.watcher = 0

    def start(self):
        opts = self.app.opts
        components = []
        if opts.show_on_volume_keys:
            components.append("kmix")
        if opts.app_volume_shortcuts:
            components.append(COMPONENT)
        for component in components:
            for member in ("globalShortcutPressed", "globalShortcutRepeated"):
                self.subscriptions.append(
                    self.bus.signal_subscribe(
                        SERVICE,
                        INTERFACE,
                        member,
                        "/component/" + component,
                        component,
                        Gio.DBusSignalFlags.NONE,
                        self.signal,
                    )
                )
        if opts.app_volume_shortcuts:
            self.watcher = Gio.bus_watch_name_on_connection(
                self.bus, SERVICE, Gio.BusNameWatcherFlags.NONE, self.appeared, self.vanished
            )

    def signal(self, bus, sender, path, interface, member, args):
        if args.get_type_string() != "(ssx)":
            return
        component, name, _ = args.unpack()
        if component == COMPONENT and name in self.actions:
            target = "app"
            name = name.removeprefix(SESSION)
        elif component == "kmix" and name in KEYS:
            target = "system"
        else:
            return
        if name == "mute" and member == "globalShortcutRepeated":
            return
        self.app.volume_key(target, name)

    def request(self, method, params):
        return self.bus.call_sync(
            self.owner,
            "/kglobalaccel",
            API,
            method,
            params,
            None,
            Gio.DBusCallFlags.NO_AUTO_START,
            500,
            None,
        ).unpack()

    def remove(self, action):
        self.actions.discard(action)
        try:
            self.request("unregister", V("(ss)", (COMPONENT, action)))
        except GLib.Error as exc:
            print("Lyra could not release shortcut", action, exc, file=sys.stderr)

    def appeared(self, bus, name, owner):
        if not self.watcher or self.owner == owner:
            return
        self.owner = owner
        modifier = self.app.opts.app_volume_modifier
        for key, code in KEYS.items():
            action = SESSION + key
            ident = [COMPONENT, action, "Lyra", "Player " + key.replace("_", " ")]
            seq = [MODIFIERS[modifier] | code, 0, 0, 0]
            try:
                available = self.request(
                    "globalShortcutAvailable", V("((ai)s)", ((seq,), COMPONENT))
                )
                if not available[0]:
                    print(f"Lyra skipped unavailable shortcut {modifier} + {key}", file=sys.stderr)
                    continue
                self.request("doRegister", V("(as)", (ident,)))
                self.actions.add(action)
                assigned = self.request(
                    "setShortcutKeys", V("(asa(ai)u)", (ident, [(seq,)], SET_PRESENT | NO_AUTOLOAD))
                )
                if not any(keys and keys[0] == seq[0] for (keys,) in assigned[0]):
                    self.remove(action)
                    print(f"Lyra shortcut rejected: {modifier} + {key}", file=sys.stderr)
            except GLib.Error as exc:
                if action in self.actions:
                    self.remove(action)
                print("Lyra shortcut registration unavailable", exc, file=sys.stderr)
                break

    def vanished(self, bus, name):
        self.owner = None
        self.actions.clear()

    def stop(self):
        if self.watcher:
            Gio.bus_unwatch_name(self.watcher)
            self.watcher = 0
        for token in self.subscriptions:
            self.bus.signal_unsubscribe(token)
        self.subscriptions.clear()
        for action in tuple(self.actions):
            self.remove(action)
        self.owner = None
