#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Lyra • transient music controls for Plasma."""

import html
import json
import os
import signal
import sys
import time
import tomllib
from collections import OrderedDict

from gi.repository import Gio, GLib

from artwork import Artwork
from config import settings
from focus import KWIN, Focus, matches
from media import (
    DB,
    NOTE,
    NP,
    PATH,
    PLAYER,
    PREFIX,
    PROP,
    details,
    is_music,
    listed,
    permitted,
    volume,
)
from players import Players, cancel
from shortcuts import VolumeKeys
from sound import SystemVolume, VolumeControls

V = GLib.Variant


class Lyra(Players, Artwork, VolumeControls):
    def __init__(self, opts):
        self.opts = opts
        self.output = None
        self.reset_volume()
        self.focus = Focus(self)
        self.reset_timer = 0
        self.first_focus = 0
        self.empty_timer = 0
        self.owners = {}
        self.cache = OrderedDict()
        self.misses = OrderedDict()
        self.resume_target = None
        self.resume_order = {}
        self.resume_levels = {}
        if opts.resumed:
            try:
                levels = json.loads(os.environ.pop("LYRA_UNMUTE", "{}"))
                if isinstance(levels, dict):
                    self.resume_levels = {
                        name: n for name, n in levels.items() if type(n) is int and 0 < n <= 100
                    }
                self.resume_target, order = json.loads(os.environ.pop("LYRA_PRIORITY", "[null,[]]"))
                self.resume_order = {name: -rank for rank, name in enumerate(order, 1)}
            except (ValueError, TypeError):
                self.resume_target = None
        self.child = None
        self.deadline = 0
        self.waiting = 0
        self.idle = 0
        self.evict = None
        self.job = None
        self.cover = None
        self.cover_key = None
        self.serial = 0
        self.notify_wait = 0
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.players = {}
        self.active = None
        self.panel = None
        self.note = 0
        self.timer = 0
        self.pending = False
        self.queued = False
        self.epoch = 0
        self.inhibited = False
        self.note_player = None

        def subscribe(sender, interface, member, path, arg, fn):
            self.bus.signal_subscribe(
                sender, interface, member, path, arg, Gio.DBusSignalFlags.NONE, fn
            )

        subscribe(DB, DB, "NameOwnerChanged", "/org/freedesktop/DBus", None, self.owner)
        subscribe(None, PLAYER, "Seeked", PATH, None, self.seeked)
        subscribe(None, PROP, "PropertiesChanged", PATH, PLAYER, self.changed)
        subscribe(NOTE, NOTE, None, NP, None, self.action)
        subscribe(NOTE, PROP, "PropertiesChanged", NP, NOTE, self.dnd)
        self.query_dnd()
        interface = Gio.DBusNodeInfo.new_for_xml("""<node><interface name="io.github.lyra.MusicOSD">
        <method name="Window"><arg type="s" direction="in"/></method>
        <method name="Key"><arg type="s" direction="in"/><arg type="b" direction="out"/></method>
        </interface></node>""").interfaces[0]
        self.bus.register_object("/Lyra", interface, self.shortcut, None, None)
        names = self.bus.call_sync(
            DB, "/org/freedesktop/DBus", DB, "ListNames", None, None, 0, 2000, None
        ).unpack()[0]
        self.kwin_present = KWIN in names
        for n in names:
            if n.startswith(PREFIX):
                self.call(
                    DB,
                    "/org/freedesktop/DBus",
                    DB,
                    "GetNameOwner",
                    V("(s)", (n,)),
                    lambda v, n=n: (
                        self.add(n, v[0], startup=True) if v and n not in self.owners else None
                    ),
                )

    def shortcut(self, b, s, o, i, m, args, inv):
        if m == "Window":
            self.focus.receive(s, args.unpack()[0])
            inv.return_value(None)
            return
        key = args.unpack()[0]
        if key not in ("PlayPause", "Next", "Previous"):
            inv.return_value(V("(b)", (False,)))
            return
        if self.active not in self.players:
            self.select_remaining()
        p = self.players.get(self.active)
        if not p or not permitted(p, key):
            inv.return_value(V("(b)", (False,)))
            return
        if not self.blocked() and (key != "Previous" or self.opts.reset_popup):
            cancel(self.timer)
            self.timer = 0
            self.load_cover(p.get("Metadata", {}))
            self.show()
            if key == "Previous":
                p["_direct_previous"] = time.monotonic()
        self.control(key)
        inv.return_value(V("(b)", (True,)))

    def call(self, dest, path, interface, method, args=None, fn=None):
        def done(bus, res):
            try:
                reply = bus.call_finish(res)
                answer = reply.unpack() if reply.get_size() <= 7 * 1024 * 1024 else None
            except GLib.Error as e:
                if (
                    method == "Set"
                    and interface == PROP
                    and dest in self.players
                    and Gio.DBusError.get_remote_error(e)
                    in (
                        "org.freedesktop.DBus.Error.PropertyReadOnly",
                        "org.freedesktop.DBus.Error.NotSupported",
                        "org.freedesktop.DBus.Error.UnknownProperty",
                        "org.mpris.MediaPlayer2.Player.Error.NotSupported",
                    )
                ):
                    self.players[dest]["_readonly"] = True
                if self.opts.debug:
                    print(method, e, file=sys.stderr)
                answer = None
            if fn:
                fn(answer)

        self.bus.call(
            dest,
            path,
            interface,
            method,
            args,
            None,
            Gio.DBusCallFlags.NO_AUTO_START,
            2000,
            None,
            done,
        )

    def query_dnd(self):
        self.call(
            NOTE,
            NP,
            PROP,
            "Get",
            V("(ss)", (NOTE, "Inhibited")),
            lambda v: self.inhibit(v[0]) if v else None,
        )

    def dnd(self, b, s, o, i, m, v):
        _, props, invalid = v.unpack()
        if "Inhibited" in props:
            self.inhibit(props["Inhibited"])
        elif "Inhibited" in invalid:
            self.query_dnd()

    def inhibit(self, flag):
        self.inhibited = flag and not self.opts.fullscreen
        if self.inhibited:
            self.clear()

    def excepted(self, p):
        if not p or not (self.opts.show_focused or listed(p["name"], self.opts.exceptions)):
            return False
        if "_music" in p:
            return p["_music"]
        return is_music(p["name"], p.get("Metadata") or {}, self.opts.policy[2])

    def blocked(self):
        p = self.players.get(self.active)
        return self.inhibited or (matches(self.focus.active, p) and not self.excepted(p))

    def focus_ready(self):
        cancel(self.first_focus)
        self.first_focus = 0
        if self.active and not self.blocked():
            self.load_cover(self.players[self.active].get("Metadata", {}))
            self.show()
        return False

    def idle_after_hide(self):
        self.reset_volume()
        self.finish_pause()
        self.stop_art()
        cancel(self.idle)
        self.idle = 0
        if self.opts.idle_minutes and self.evict:
            self.idle = GLib.timeout_add(round(self.opts.idle_minutes * 60000), self.unload)

    def unload(self):
        self.idle = 0
        if not self.panel or self.panel.shown:
            return False
        self.cache.clear()
        self.evict()
        return False

    def notify_now(self):
        self.notify_wait = 0
        if self.active and not self.blocked():
            self.notify()
        return False

    def close_note(self):
        cancel(self.notify_wait)
        self.notify_wait = 0
        self.epoch += 1
        self.queued = False
        if self.note:
            self.call(NOTE, NP, NOTE, "CloseNotification", V("(u)", (self.note,)))
        self.note = 0
        self.note_player = None

    def clear(self):
        cancel(self.first_focus)
        self.first_focus = 0
        cancel(self.reset_timer)
        self.reset_timer = 0
        self.stop_art()
        cancel(self.timer)
        self.timer = 0
        self.close_note()
        if self.panel and self.panel.shown:
            self.panel.hide()
        self.finish_pause()

    def show(self):
        self.timer = 0
        if self.active not in self.players or self.blocked():
            return False
        if self.opts.overlay or (self.panel and self.panel.shown):
            self.open_panel()
        elif self.job:
            cancel(self.notify_wait)
            self.notify_wait = GLib.timeout_add(150, self.notify_now)
        else:
            self.notify()
        return False

    def open_panel(self, target=None, compact=False):
        target = target or self.opts.slider_target
        if target != "system" and self.output:
            self.output.hide()
        self.target = target
        self.compact = compact
        cancel(self.idle)
        self.idle = 0
        if not self.panel:
            from panel import Panel

            self.panel = Panel(self)
        self.close_note()
        self.panel.show()
        if self.target == "system":
            if self.output is None:
                self.output = SystemVolume(self)
            self.output.request()

    def notify(self):
        if self.pending:
            self.queued = True
            return
        p = self.players[self.active]
        title, artist, playing = details(p)
        buttons = []
        for key, label in [
            ("Previous", "⏮"),
            ("PlayPause", "Pause" if playing else "Play"),
            ("Next", "⏭"),
            ("dial", "Volume"),
        ]:
            if key == "dial" and self.opts.slider_target == "system":
                buttons.extend([key, label])
            elif permitted(p, key) and (
                key != "dial" or (volume(p) is not None and not p.get("_readonly"))
            ):
                buttons.extend([key, label])
        hints = {"transient": V("b", True), "category": V("s", "music"), "urgency": V("y", 1)}
        if self.cover:
            hints["image-data"] = V("(iiibiiay)", (144, 144, 432, False, 8, 3, self.cover[0]))
        args = V(
            "(susssasa{sv}i)",
            (
                "Lyra",
                self.note,
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "lyra.png"),
                title,
                html.escape(artist),
                buttons,
                hints,
                round(self.opts.seconds * 1000),
            ),
        )
        epoch = self.epoch
        target = self.active
        self.pending = True

        def received(r):
            self.pending = False
            if r:
                if epoch == self.epoch:
                    self.note = r[0]
                    self.note_player = target
                else:
                    self.call(NOTE, NP, NOTE, "CloseNotification", V("(u)", (r[0],)))
            elif epoch == self.epoch:
                self.open_panel()
            if self.queued:
                self.queued = False
                if self.active and not self.blocked():
                    self.notify()

        self.call(NOTE, NP, NOTE, "Notify", args, received)

    def action(self, b, s, o, i, m, v):
        args = v.unpack()
        if not args or not self.note or args[0] != self.note:
            return
        if m == "NotificationClosed":
            self.note = 0
            self.note_player = None
            if not (self.pending or self.timer or self.notify_wait):
                self.finish_pause()
        elif m == "ActionInvoked" and len(args) > 1 and self.active == self.note_player:
            if args[1] == "dial":
                self.open_panel()
            else:
                self.control(args[1])


def ready():
    # The service can release its bus name briefly during an idle exec.
    # Signal readiness once, independently of later D-Bus reconnects.
    address = os.environ.pop("NOTIFY_SOCKET", None)
    if address:
        import socket

        if address.startswith("@"):
            address = "\0" + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(b"READY=1", address)


def main():
    if sys.argv[1:] == ["--version"]:
        from pathlib import Path

        print("Lyra", Path(__file__).with_name("VERSION").read_text().strip())
        return
    path = os.path.join(
        os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
        "lyra-osd",
        "config.toml",
    )
    try:
        cfg = {}
        if os.path.isfile(path):
            with open(path, "rb") as f:
                cfg = tomllib.load(f)
        opts = settings(cfg)
    except (ValueError, TypeError, OverflowError, OSError) as exc:
        print(f"Invalid Lyra configuration at {path} — {exc}", file=sys.stderr)
        raise SystemExit(78) from exc
    if opts.check_config:
        print("Valid configuration", path if os.path.isfile(path) else "(built-in defaults)")
        return
    opts.resumed = os.environ.pop("LYRA_IDLE_RESTART", "") == "1"
    app = Lyra(opts)
    reply = app.bus.call_sync(
        DB,
        "/org/freedesktop/DBus",
        DB,
        "RequestName",
        V("(su)", ("io.github.lyra.MusicOSD", 4)),
        None,
        0,
        2000,
        None,
    )
    if reply.unpack()[0] != 1:
        sys.exit("Lyra is already running. Stop it before switching modes.")
    app.focus.start()
    keys = VolumeKeys(app)
    keys.start()

    def recycle():
        # A fresh process image releases GTK, fonts, Cairo and allocator arenas.
        # The PID and service stay intact. Reconnect quietly to existing players.
        snapshot = app.priority_snapshot()
        os.environ["LYRA_PRIORITY"] = json.dumps(snapshot)
        os.environ["LYRA_UNMUTE"] = json.dumps(
            {
                name: app.players[name]["_unmute"]
                for name in snapshot[1]
                if "_unmute" in app.players[name] and app.players[name].get("Volume") == 0
            }
        )
        keys.stop()
        app.focus.stop()
        app.bus.close_sync(None)
        os.environ["LYRA_IDLE_RESTART"] = "1"
        os.execv(sys.executable, [sys.executable, "-B", os.path.abspath(__file__), *sys.argv[1:]])

    app.evict = recycle
    loop = GLib.MainLoop()

    def quit_loop():
        keys.stop()
        app.focus.stop()
        app.clear()
        loop.quit()
        return False

    for sig in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(0, sig, quit_loop)
    ready()
    loop.run()


if __name__ == "__main__":
    main()
