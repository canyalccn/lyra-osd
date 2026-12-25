# SPDX-License-Identifier: GPL-3.0-only
"""Volume routing and optional on-demand WirePlumber access."""

import re
import sys

from gi.repository import Gio, GLib

from media import permitted, volume
from players import cancel

SINK = "@DEFAULT_AUDIO_SINK@"


class SystemVolume:
    """One asynchronous command at a time. Never subscribe to mixer events."""

    def __init__(self, app):
        self.app = app
        self.level = None
        self.muted = False
        self.timer = 0
        self.process = None
        self.pending = None
        self.read_due = False
        self.generation = 0
        self.warned = False

    def visible(self):
        a = self.app
        return (
            a.opts.slider_target == "system"
            and a.target == "system"
            and a.panel
            and a.panel.shown
            and not a.blocked()
        )

    def hide(self):
        self.generation += 1
        cancel(self.timer)
        self.timer = 0
        self.pending = None
        self.read_due = False
        self.level = None
        self.muted = False

    def request(self):
        # Allow Plasma to apply the shortcut first. Coalesce held keys.
        if self.visible() and not self.timer:
            self.timer = GLib.timeout_add(75, self.read)

    def read(self):
        self.timer = 0
        self.read_due = True
        self.dispatch()
        return False

    def write(self, value):
        if not self.visible() or self.level is None:
            return
        self.level = max(0, min(100, value))
        self.pending = self.level
        self.dispatch()

    def dispatch(self):
        if self.process or not self.visible():
            return
        value = self.pending
        if value is None and not self.read_due:
            return
        self.pending = None
        self.read_due = False
        generation = self.generation
        args = ["get-volume", SINK] if value is None else ["set-volume", SINK, f"{value}%"]
        flags = Gio.SubprocessFlags
        try:
            launcher = Gio.SubprocessLauncher.new(flags.STDOUT_PIPE | flags.STDERR_SILENCE)
            launcher.setenv("LC_ALL", "C", True)
            self.process = launcher.spawnv(["wpctl", *args])
        except GLib.Error:
            self.failed()
            return
        proc = self.process

        def expire():
            nonlocal deadline
            deadline = 0
            proc.force_exit()
            return False

        deadline = GLib.timeout_add(1500, expire)

        def done(child, result):
            cancel(deadline)
            self.process = None
            try:
                _, out, _ = child.communicate_utf8_finish(result)
                ok = child.get_successful()
            except GLib.Error:
                ok = False
            if generation == self.generation and self.visible() and self.pending is None:
                if not ok:
                    self.failed()
                elif value is not None:
                    self.request()
                else:
                    match = re.search(r"Volume:\s*(\d+(?:[.,]\d+)?)", out or "")
                    if match:
                        self.level = round(float(match[1].replace(",", ".")) * 100)
                        self.muted = "[MUTED]" in out
                        self.app.panel.refresh()
                    else:
                        self.failed()
            self.dispatch()

        proc.communicate_utf8_async(None, None, done)

    def failed(self):
        self.level = None
        self.muted = False
        if self.visible():
            self.app.panel.refresh()
        if not self.warned:
            print(
                "Lyra could not access the default output. Check wpctl and WirePlumber.",
                file=sys.stderr,
            )
            self.warned = True


class VolumeControls:
    def reset_volume(self):
        if self.output:
            self.output.hide()
        self.target = self.opts.slider_target
        self.compact = False

    def slider(self):
        if self.target == "system":
            return (self.output.level, self.output.muted) if self.output else (None, False)
        p = self.players.get(self.active)
        if not p or not permitted(p, "dial") or p.get("_readonly"):
            return None, False
        n = volume(p)
        return n, n == 0

    def write_slider(self, n):
        if self.target == "app":
            self.set_volume(n)
        elif self.output:
            self.output.write(n)

    def volume_key(self, kind, name):
        modified = kind == "app"
        if not (self.opts.app_volume_shortcuts if modified else self.opts.show_on_volume_keys):
            return
        if self.active not in self.players:
            self.select_remaining()
        p = self.players.get(self.active)
        target = "app" if modified else self.opts.slider_target
        if modified:
            if not p or not permitted(p, "dial") or p.get("_readonly"):
                return
            n = volume(p)
            if n is None:
                return
            if name == "mute":
                if n:
                    p["_unmute"] = n
                    n = 0
                else:
                    n = p.get("_unmute", self.opts.app_volume_step)
            else:
                n += self.opts.app_volume_step * (1 if name == "increase_volume" else -1)
            self.set_volume(n)
        # Suppression hides the card. It must not disable an explicit shortcut.
        if self.blocked():
            return
        if not p and not (target == "system" and self.opts.show_without_media):
            return
        cancel(self.timer)
        self.timer = 0
        if p:
            self.load_cover(p.get("Metadata", {}))
        self.open_panel(target, compact=not p)
