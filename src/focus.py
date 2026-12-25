# SPDX-License-Identifier: GPL-3.0-only
"""Temporary Plasma 6 focus bridge with no periodic window queries."""

import json
import os
import re
import sys

from gi.repository import Gio, GLib

KWIN = "org.kde.KWin"
SCRIPTING = "org.kde.kwin.Scripting"
TAG = "io.github.lyra.focus"
DB = "org.freedesktop.DBus"
V = GLib.Variant


def ids(text):
    text = text.lower().removesuffix(".desktop")
    text = re.sub(r"(?:[._-]instance[._-]?[a-z0-9_-]*|[._-][0-9]+)$", "", text)
    return {
        v
        for v in (text, text.split(".")[-1])
        if len(v) > 1 and v not in ("player", "app", "bin", "main", "instance")
    }


def matches(info, p):
    if not info or not p:
        return False
    pid, apps = info
    if pid > 0 and pid == p.get("_pid"):
        return True
    names = ids(p.get("name", "")) | ids(p.get("_desktop", ""))
    return bool(names & apps)


class Focus:
    def __init__(self, app):
        self.app = app
        self.owner = None
        self.active = None
        self.epoch = 0
        self.retry = 0
        self.running = False
        self.path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "focus.js")

    def required(self):
        # All-media mode still needs focus information to suppress non-music.
        return not self.app.opts.show_focused or not self.app.opts.policy[0]

    def start(self):
        self.running = True
        if not self.required():
            return
        self.app.call(
            DB,
            "/org/freedesktop/DBus",
            DB,
            "GetNameOwner",
            V("(s)", (KWIN,)),
            lambda r: self.changed(r[0]) if r and not self.owner else None,
        )

    def changed(self, owner):
        if not self.running or not self.required():
            return
        if self.retry:
            GLib.source_remove(self.retry)
            self.retry = 0
        self.owner = owner
        self.active = None
        self.epoch += 1
        token = self.epoch
        if not owner:
            return

        def load(attempt=0):
            if token != self.epoch:
                return False
            self.retry = 0

            def loaded(reply):
                if token != self.epoch:
                    return
                if not reply or type(reply[0]) is not int or reply[0] < 0:
                    if attempt < 2:
                        self.retry = GLib.timeout_add(350, load, attempt + 1)
                    else:
                        print(
                            "Lyra: KWin focus bridge unavailable. Showing popups normally.",
                            file=sys.stderr,
                        )
                    return
                self.app.call(
                    owner, "/Scripting/Script" + str(reply[0]), "org.kde.kwin.Script", "run"
                )

            self.app.call(
                owner, "/Scripting", SCRIPTING, "loadScript", V("(ss)", (self.path, TAG)), loaded
            )
            return False

        self.app.call(
            owner, "/Scripting", SCRIPTING, "unloadScript", V("(s)", (TAG,)), lambda _: load()
        )

    def stop(self):
        self.running = False
        self.epoch += 1
        if self.retry:
            GLib.source_remove(self.retry)
            self.retry = 0
        if self.owner:
            try:
                self.app.bus.call_sync(
                    self.owner,
                    "/Scripting",
                    SCRIPTING,
                    "unloadScript",
                    V("(s)", (TAG,)),
                    None,
                    Gio.DBusCallFlags.NO_AUTO_START,
                    500,
                    None,
                )
            except GLib.Error:
                pass

    def receive(self, sender, data):
        if not self.owner or sender != self.owner or len(data) > 4096:
            return
        try:
            parts = json.loads(data)
            if (
                not isinstance(parts, list)
                or len(parts) != 5
                or not all(isinstance(v, str) for v in parts)
            ):
                return
            event, pid, *fields = parts
            info = (int(pid), set().union(*(ids(v) for v in fields)))
        except (TypeError, ValueError):
            return
        if event == "active":
            self.active = info
            self.check()
            if self.app.first_focus:
                self.app.focus_ready()
        elif event == "removed" and matches(info, self.app.players.get(self.app.active)):
            # A tray player can stay alive even when the main window closes.
            self.app.clear()

    def check(self):
        if self.app.blocked():
            self.app.clear()
