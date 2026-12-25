# SPDX-License-Identifier: GPL-3.0-only
"""MPRIS discovery, priority, position and per-player commands."""

import time

from gi.repository import GLib

from focus import KWIN, matches
from media import (
    DB,
    NOTE,
    PATH,
    PLAYER,
    PREFIX,
    PROP,
    clean_props,
    details,
    eligible,
    is_music,
    listed,
    permitted,
    volume,
)

V = GLib.Variant


def cancel(t):
    if t:
        GLib.source_remove(t)


class Players:
    def priority_snapshot(self):
        # Only connection IDs and event order survive the idle exec, never media data.
        ordered = sorted(
            self.players, key=lambda s: self.players[s].get("_recent", 0), reverse=True
        )
        return [self.active, ordered[:128]]

    def select_remaining(self):
        choices = [
            s
            for s, p in self.players.items()
            if p.get("PlaybackStatus") in ("Playing", "Paused")
            and eligible(p["name"], p.get("Metadata", {}), self.opts.policy)
        ]
        self.active = max(
            choices,
            key=lambda s: (
                self.players[s]["PlaybackStatus"] == "Playing",
                self.players[s].get("_recent", 0),
            ),
            default=None,
        )

    def release_if_empty(self):
        self.empty_timer = 0
        if not self.players and self.panel and not self.panel.shown and self.evict:
            cancel(self.idle)
            self.idle = 0
            self.unload()
        return False

    def owner(self, b, s, o, i, m, v):
        name, old, new = v.unpack()
        if name == KWIN:
            self.focus.changed(new)
        if name == NOTE:
            self.note = 0
            self.epoch += 1
            self.inhibited = False
            if new:
                self.query_dnd()
        if not name.startswith(PREFIX):
            return
        self.owners.pop(name, None)
        if old and old in self.players and old not in self.owners.values():
            self.players.pop(old)
            if old == self.active:
                self.clear()
                self.select_remaining()
            if not self.players:
                self.cache.clear()
                self.misses.clear()
                cancel(self.empty_timer)
                self.empty_timer = GLib.timeout_add(5000, self.release_if_empty)
        if new:
            self.add(name, new)

    def add(self, n, s, startup=False):
        short = n[len(PREFIX) :]
        if listed(short, self.opts.policy[1]):
            return
        self.owners[n] = s
        if s in self.players:
            return
        cancel(self.empty_timer)
        self.empty_timer = 0
        p = self.players[s] = {"name": short}
        if startup and s in self.resume_levels:
            p["_unmute"] = self.resume_levels.pop(s)
        if self.focus.required():

            def identify(field, kind):
                def got(r):
                    if self.players.get(s) is p and r and isinstance(r[0], kind):
                        p[field] = r[0][:180] if kind is str else r[0]
                        if s == self.active:
                            self.focus.check()

                return got

            self.call(
                DB,
                "/org/freedesktop/DBus",
                DB,
                "GetConnectionUnixProcessID",
                V("(s)", (s,)),
                identify("_pid", int),
            )
            self.call(
                s,
                PATH,
                PROP,
                "Get",
                V("(ss)", ("org.mpris.MediaPlayer2", "DesktopEntry")),
                identify("_desktop", str),
            )

        def ready(reply):
            if reply and isinstance(reply[0], dict) and self.players.get(s) is p:
                for k, val in clean_props(reply[0]).items():
                    p.setdefault(k, val)
                pos = reply[0].get("Position")
                if type(pos) is int and "_clock" not in p:
                    p["_clock"] = (pos, time.monotonic(), p.get("PlaybackStatus") == "Playing")
                if startup and s in self.resume_order:
                    p["_recent"] = self.resume_order[s]
                if (
                    startup
                    and self.resume_target == s
                    and p.get("PlaybackStatus") == "Paused"
                    and self.active is None
                    and eligible(short, p.get("Metadata", {}), self.opts.policy)
                ):
                    self.active = s
                if p.get("PlaybackStatus") == "Playing" and "last" not in p:
                    self.update(s, initial=True, startup=startup)

        self.call(s, PATH, PROP, "GetAll", V("(s)", (PLAYER,)), ready)

    def position(self, p):
        pos, stamp, playing = p.get("_clock", (0, 0, False))
        return pos + (time.monotonic() - stamp) * 1_000_000 if playing else pos

    def seeked(self, b, s, o, i, m, v):
        if s in self.players and v.get_type_string() == "(x)":
            self.note_position(s, v.unpack()[0])

    def note_position(self, s, pos):
        if type(pos) is not int or pos < 0:
            return
        p = self.players[s]
        old = self.position(p)
        p["_clock"] = (pos, time.monotonic(), p.get("PlaybackStatus") == "Playing")
        if (
            not self.opts.reset_popup
            or self.active != s
            or pos > 1_000_000
            or old < 2_000_000
            or not p.get("last")
            or self.blocked()
            or time.monotonic() - p.get("_direct_previous", -10) < 0.5
        ):
            return
        marker = p["last"]

        def confirm():
            self.reset_timer = 0
            if (
                self.active == s
                and self.players.get(s) is p
                and marker == p.get("last")
                and not self.blocked()
                and self.position(p) < 1_500_000
            ):
                cancel(self.timer)
                self.timer = 0
                self.load_cover(p.get("Metadata", {}))
                self.show()
            return False

        cancel(self.reset_timer)
        self.reset_timer = GLib.timeout_add(80, confirm)

    def changed(self, b, s, o, i, m, v):
        if s not in self.players:
            return
        if v.get_type_string() != "(sa{sv}as)" or v.get_size() > 7 * 1024 * 1024:
            return
        _, delta, invalid = v.unpack()
        if "Position" in delta:
            self.note_position(s, delta["Position"])
        if not invalid and delta.keys() == {"Position"}:
            return
        delta = clean_props(delta)
        p = self.players[s]
        invalid = [
            k for k in invalid if k in p and not k.startswith("_") and k not in ("name", "last")
        ]
        if p.get("_writing") and "Volume" in delta:
            p["_confirmed"] = delta.pop("Volume")
        delta = {k: v for k, v in delta.items() if p.get(k) != v}
        if not invalid and not delta:
            return
        for k in invalid:
            p.pop(k, None)
        if "Volume" in invalid:
            # A late Set reply must not resurrect an unavailable slider.
            for field in ("_writing", "_queued_volume", "_confirmed"):
                p.pop(field, None)
        p.update(delta)
        if any(k in delta or k in invalid for k in ("Metadata", "PlaybackStatus")):
            self.update(s)
        elif self.panel and s == self.active and self.panel.shown:
            self.panel.refresh()

    def update(self, s, initial=False, startup=False):
        p = self.players[s]
        meta = p.get("Metadata") or {}
        only, blocked, trusted = self.opts.policy
        was_music = p.get("_music", False)
        p["_music"] = is_music(p["name"], meta, trusted)
        valid = not listed(p["name"], blocked) and (not only or p["_music"])
        # Preserve playback continuity across incomplete metadata packets.
        status = p.get("PlaybackStatus")
        transition = status != p.get("_status")
        if transition and status is not None:
            p["_status"] = status
            p["_pending_start"] = status == "Playing"
            if not startup or s not in self.resume_order:
                p["_recent"] = time.monotonic()
            if not startup and status == "Playing":
                self.resume_target = None
        title, artist, playing = details(p)
        key = (title, artist, playing, meta.get("mpris:trackid") or meta.get("xesam:url"))
        if not valid or p.get("PlaybackStatus") not in ("Playing", "Paused"):
            p.pop("last", None)
            p.pop("_clock", None)
            if self.active == s:
                self.clear()
                self.select_remaining()
            return
        previous = p.get("last")
        # A late audio tag can make this same track visible in a focused browser.
        newly_visible = (
            not was_music and p["_music"] and self.excepted(p) and matches(self.focus.active, p)
        )
        if key == previous and not newly_visible:
            if s != self.active:
                return
            if self.blocked():
                self.clear()
            elif self.note or self.timer or self.job or (self.panel and self.panel.shown):
                old = self.cover
                self.load_cover(meta)
                if self.note and not self.job and old is not self.cover:
                    self.notify()
            return
        if s == self.active:
            cancel(self.reset_timer)
            self.reset_timer = 0
        same = not previous or previous[:2] + previous[3:] == key[:2] + key[3:]
        p["_clock"] = (self.position(p) if same else 0, time.monotonic(), playing)
        started = p.pop("_pending_start", False)
        p["last"] = key
        if s != self.active and (not playing or (not started and self.active is not None)):
            return
        # A fresh launch accepts the first playing reply. An idle exec restores
        # the previous connection unless a live start superseded it.
        if (
            startup
            and s != self.resume_target
            and self.players.get(self.active, {}).get("PlaybackStatus") == "Playing"
        ):
            return
        if s != self.active:
            self.clear()
            self.active = s
        self.present_update(p, initial, startup, playing and previous and previous[2])

    def present_update(self, p, initial, startup, track_change):
        meta = p.get("Metadata") or {}
        if self.blocked():
            self.clear()
            return
        if startup and self.opts.resumed:
            return
        if (
            initial
            and self.focus.running
            and self.kwin_present
            and self.focus.required()
            and not self.excepted(p)
            and self.focus.active is None
        ):
            # Wait only for the initial focus snapshot when starting during playback.
            self.first_focus = GLib.timeout_add(400, self.focus_ready)
            return
        cancel(self.first_focus)
        self.first_focus = 0
        if track_change and not self.opts.track_popup:
            if self.panel and self.panel.shown:
                self.load_cover(meta)
                self.panel.refresh()
            elif not self.opts.overlay:
                self.clear()
            return
        cancel(self.timer)
        self.timer = 0
        self.load_cover(meta)
        if self.opts.overlay:
            self.show()
        else:
            cancel(self.notify_wait)
            self.notify_wait = 0
            self.timer = GLib.timeout_add(95, self.show)

    def finish_pause(self):
        if self.players.get(self.active, {}).get("PlaybackStatus") == "Paused":
            self.select_remaining()

    def control(self, key):
        p = self.players.get(self.active)
        if p and key in ("Previous", "Next", "PlayPause") and permitted(p, key):
            self.call(self.active, PATH, PLAYER, key)

    def set_volume(self, n):
        sender = self.active
        p = self.players.get(sender)
        if not p or p.get("_readonly") or volume(p) is None or not permitted(p, "dial"):
            return
        level = max(0, min(100, n)) / 100
        p.setdefault("_confirmed", p["Volume"])
        p["Volume"] = level
        if p.get("_writing"):
            p["_queued_volume"] = level
            return
        self._write_volume(sender, p, level)

    def _write_volume(self, sender, p, level):
        token = p["_writing"] = object()

        def confirm(result):
            if self.players.get(sender) is not p or p.get("_writing") is not token:
                return
            p.pop("_writing", None)
            if result is not None:
                p["_confirmed"] = level
            pending = p.pop("_queued_volume", None)
            if (
                pending is not None
                and self.active == sender
                and pending != p["_confirmed"]
                and not p.get("_readonly")
            ):
                p["Volume"] = pending
                self._write_volume(sender, p, pending)
                return
            p["Volume"] = p.pop("_confirmed")
            if self.panel and self.panel.shown and self.active == sender:
                self.panel.refresh()

        self.call(sender, PATH, PROP, "Set", V("(ssv)", (PLAYER, "Volume", V("d", level))), confirm)
