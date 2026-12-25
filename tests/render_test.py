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


def volume_render(compact, level, muted):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 366, 106)
    draw(
        cairo.Context(surface),
        None if compact else {"Metadata": {}},
        compact=compact,
        slider=(level, muted),
    )
    surface.flush()
    return bytes(surface.get_data())


for compact in (True, False):
    assert (
        len(
            {
                volume_render(compact, n, m)
                for n, m in [(None, False), (0, True), (53, False), (53, True), (100, False)]
            }
        )
        == 5
    )
print("Compact and full volume states passed")


def region(frame, left, right, top, bottom):
    return b"".join(frame[(y * 366 + left) * 4 : (y * 366 + right) * 4] for y in range(top, bottom))


normal = volume_render(False, 53, False)
muted = volume_render(False, 53, True)
assert region(normal, 195, 210, 58, 83) == region(muted, 195, 210, 58, 83)
label = region(muted, 306, 343, 58, 83)
assert label != region(normal, 306, 343, 58, 83)
assert label == region(volume_render(False, 100, True), 306, 343, 58, 83)
assert region(volume_render(True, 53, True), 13, 40, 16, 39) != region(
    volume_render(True, 53, False), 13, 40, 16, 39
)
