# SPDX-License-Identifier: GPL-3.0-only
"""Exercise Pango without creating a desktop window."""

import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
gi.require_foreign("cairo")
from panel import cairo, draw  # noqa: E402


def render(index, cache=None):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 390, 150)
    c = cairo.Context(surf)
    meta = {"xesam:title": f"Çeşme — {index}", "xesam:artist": ["Artist"]}
    player = {"Metadata": meta, "Volume": (index % 101) / 100, "PlaybackStatus": "Playing"}
    draw(c, player, layouts=cache)
    surf.flush()
    return bytes(surf.get_data())


layouts = {}
for i in range(100):
    assert render(i, layouts) == render(i)
assert len(layouts) == 3
print("100 cached Pango renders match fresh layouts")
