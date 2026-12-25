# SPDX-License-Identifier: GPL-3.0-only
"""Debounced single-use cover workers and bounded thumbnail caches."""

import hashlib
import json
import os
import sys
import time

from gi.repository import Gio, GLib

from players import cancel

MAX_COVERS = 8
MAX_MISSES = 16
MISS_SECONDS = 30


class Artwork:
    def _store_thumbnail(self, meta, key):
        # Retain a small decoded image in place of a large base64 string.
        if (
            meta.get("mpris:artUrl", "").startswith("data:image/")
            and len(meta["mpris:artUrl"]) > 65536
        ):
            del meta["mpris:artUrl"]
            meta["_thumbnail"] = (key, self.cover)

    def _refresh_cover(self):
        if self.panel and self.panel.shown:
            self.panel.refresh()

    def stop_art(self):
        self.serial += 1
        cancel(self.waiting)
        self.waiting = 0
        cancel(self.deadline)
        self.deadline = 0
        if self.child:
            self.child.force_exit()
        self.child = self.job = self.cover_key = self.cover = None

    def load_cover(self, meta):
        art = meta.get("mpris:artUrl", "")
        track = meta.get("xesam:url", "")
        if not track.startswith(("/", "file:")):
            track = ""
        if not self.opts.remote and art[:8].lower().startswith(("http:", "https:")):
            art = ""
        if not art and not track and not meta.get("_thumbnail"):
            if self.cover_key is not None:
                previous = self.cover
                self.stop_art()
                if previous:
                    self._refresh_cover()
            return
        # The decoder falls back to cover files in the track's directory.
        # Keep that directory in the key, never the title or individual song.
        embedded = meta.get("_thumbnail") if not art else None
        directory = os.path.dirname(track)
        key = (
            embedded[0]
            if embedded
            else hashlib.sha256((art + chr(0) + directory).encode()).digest()
        )
        now = time.monotonic()
        lifetime = 30 if art.startswith(("/", "file:")) else 600
        if key == self.cover_key:
            if self.job:
                return
            if self.cover and (
                embedded or (key in self.cache and now - self.cache[key][0] < lifetime)
            ):
                self._store_thumbnail(meta, key)
                return
        previous = self.cover
        self.stop_art()
        if previous:
            self._refresh_cover()
        self.cover_key = key
        serial = self.serial
        if embedded:
            self.cover = embedded[1]
            self._refresh_cover()
            return
        hit = self.cache.pop(key, None)
        if hit and now - hit[0] < lifetime:
            self.cache[key] = hit
            self.cover = hit[1]
            self._store_thumbnail(meta, key)
            self._refresh_cover()
            return
        if self.misses.get(key, 0) > now:
            return
        self.misses.pop(key, None)
        self.job = True

        def begin():
            self.waiting = 0
            if serial != self.serial:
                return False
            args = [art, track, self.opts.remote, self.opts.allow_http]
            payload = GLib.Bytes.new(json.dumps(args, ensure_ascii=False).encode())
            flags = Gio.SubprocessFlags
            try:
                proc = Gio.Subprocess.new(
                    [
                        sys.executable,
                        "-I",
                        "-B",
                        os.path.join(os.path.dirname(os.path.abspath(__file__)), "covers.py"),
                    ],
                    flags.STDIN_PIPE | flags.STDOUT_PIPE | flags.STDERR_SILENCE,
                )
            except GLib.Error:
                self.job = self.cover_key = None
                return False
            self.child = proc

            def timeout():
                self.deadline = 0
                if self.child is proc:
                    proc.force_exit()
                return False

            def complete(child, task):
                try:
                    _, out, _ = child.communicate_finish(task)
                    data = out.get_data() if out else None
                except GLib.Error:
                    data = None
                if serial != self.serial:
                    return
                cancel(self.deadline)
                self.deadline = 0
                self.child = self.job = None
                if data and len(data) == 62211:
                    self.cover = (data[3:], tuple(data[:3]))
                    self.cache[key] = (time.monotonic(), self.cover)
                    self._store_thumbnail(meta, key)
                    while len(self.cache) > MAX_COVERS:
                        self.cache.popitem(last=False)
                else:
                    self.misses[key] = time.monotonic() + MISS_SECONDS
                    while len(self.misses) > MAX_MISSES:
                        self.misses.popitem(last=False)
                    if self.opts.debug:
                        print("No supported artwork", file=sys.stderr)
                self._refresh_cover()
                if self.notify_wait:
                    cancel(self.notify_wait)
                    self.notify_now()
                elif self.note and not self.opts.overlay and self.cover:
                    self.notify()

            self.deadline = GLib.timeout_add(4500, timeout)
            proc.communicate_async(payload, None, complete)
            return False

        self.waiting = GLib.timeout_add(110, begin)
