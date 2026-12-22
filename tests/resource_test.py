# SPDX-License-Identifier: GPL-3.0-only
"""Run from the program directory in a private D-Bus session."""

import gc
import os
import tempfile
import time
from pathlib import Path

from lyra import GLib, Lyra, settings

app = Lyra(settings({}, []))


def stats():
    gc.collect()
    pss = next(
        line.split()[1]
        for line in Path("/proc/self/smaps_rollup").read_text().splitlines()
        if line.startswith("Pss:")
    )
    print("PSS KiB", pss, "FDs", len(os.listdir("/proc/self/fd")), flush=True)


def request(meta):
    app.load_cover(meta)
    launched = bool(app.job)
    limit = time.monotonic() + 5
    while app.job:
        assert time.monotonic() < limit
        GLib.MainContext.default().iteration(True)
    success = bool(app.cover)
    app.idle_after_hide()
    return launched, success


with tempfile.TemporaryDirectory() as d:
    track = (Path(d) / "test.mp3").as_uri()
    image = Path("lyra.png").resolve().as_uri()
    stats()
    miss = [request({"xesam:url": track}) for _ in range(4)]
    assert not any(ok for _, ok in miss)
    assert sum(start for start, _ in miss) == 1
    print("Missing workers", sum(start for start, _ in miss))
    hits = [request({"mpris:artUrl": image, "xesam:title": str(i)}) for i in range(41)]
    assert all(ok for _, ok in hits)
    assert sum(start for start, _ in hits) == 1 and len(app.cache) == 1
    print("Shared workers", sum(start for start, _ in hits), "cached", len(app.cache))
    stats()
