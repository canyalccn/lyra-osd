# SPDX-License-Identifier: GPL-3.0-only
"""Headless style tests and example with a synthetic cover."""

import io
import tomllib
from pathlib import Path

from PIL import Image

from config import STYLE_DEFAULTS, parse_style, settings
from covers import decode
from panel import H, W, cairo, draw, surface

style = settings(tomllib.loads(Path("config.toml").read_text()), []).style
assert style == STYLE_DEFAULTS
assert parse_style({"album_fade": -2, "volume_bar": "oops"})["volume_bar"] == style["volume_bar"]
album = cairo.ImageSurface(cairo.FORMAT_ARGB32, 144, 144)
ctx = cairo.Context(album)
ctx.set_source_rgb(0.88, 0.34, 0.14)
ctx.paint()
ctx.set_source_rgb(1, 0.82, 0.57)
ctx.arc(82, 58, 37, 0, 6.284)
ctx.fill()
for j in range(9):
    ctx.set_source_rgb(0.52 - j * 0.055, 0.145 - j * 0.011, 0.10)
    ctx.move_to(0, 56 + 8 * j)
    ctx.curve_to(36, 48 + 13 * j, 90, 133 + 2 * j, 144, 65 + 8 * j)
    ctx.line_to(144, 144)
    ctx.line_to(0, 144)
    ctx.fill()
out = io.BytesIO()
album.write_to_png(out)
rgb, tint = decode(out.getvalue())
art = (surface(rgb), tint)


def render(cover, theme):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, (W + 12) * 2, (H + 12) * 2)
    c = cairo.Context(s)
    c.scale(2, 2)
    draw(
        c,
        {
            "Metadata": {"xesam:title": "Afterglow", "xesam:artist": ["Sunset Radio"]},
            "Volume": 0.68,
            "PlaybackStatus": "Playing",
        },
        preview=True,
        cover=cover,
        style=theme,
    )
    buf = io.BytesIO()
    s.write_to_png(buf)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB"), buf.getvalue()


pic, preview = render(art, style)
assert pic.getpixel((450, 142)) == (51, 140, 255)
assert pic.getpixel((641, 40)) == (16, 16, 16)
r, g, b = pic.getpixel((14, 70))
assert r > g > b
for cover in (art, None):
    flat, _ = render(cover, parse_style({"album_fade": 0, "volume_bar": "#FF0000"}))
    assert flat.getpixel((14, 70)) == (16, 16, 16)
    assert flat.getpixel((450, 142)) == (255, 0, 0)

print("Style checks passed")
