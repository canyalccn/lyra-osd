# SPDX-License-Identifier: GPL-3.0-only
"""One reusable layer surface. Repaint only on input or player changes."""

import math
import sys
from math import pi

import cairo

from config import STYLE_DEFAULTS
from media import details, permitted, volume
from players import GLib, cancel


def surface(rgb):
    buf = bytearray(144 * 144 * 4)
    colors = (2, 1, 0) if sys.byteorder == "little" else (1, 2, 3)
    for channel, offset in enumerate(colors):
        buf[offset::4] = rgb[channel::3]
    return cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_RGB24, 144, 144)


W, H = 340, 90
KEYS = {"Previous": 105, "PlayPause": 142, "Next": 179}
SX, EX = 209, 295
SMALL_W, SMALL_H = 182, 42
SMALL_START, SMALL_END = 42, 137


def hit(x, y):
    if SX - 8 <= x <= W - 7 and 49 <= y <= 83:
        return "slider"
    for k, cx in KEYS.items():
        if math.hypot(x - cx, y - 65) < 17:
            return k
    return None


def draw(
    c,
    p,
    hover=None,
    preview=False,
    cover=None,
    pad=6,
    radius=19,
    style=STYLE_DEFAULTS,
    layouts=None,
    compact=False,
    slider=None,
):
    def rgb(h):
        return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))

    def ink(h, a=1):
        c.set_source_rgba(*rgb(h), a)

    def disk(x, y, r, h, a=1):
        ink(h, a)
        c.arc(x, y, r, 0, 2 * pi)
        c.fill()

    def rect(x, y, w, h, r):
        c.new_sub_path()
        for j, (u, v) in enumerate(
            ((x + w - r, y + r), (x + w - r, y + h - r), (x + r, y + h - r), (x + r, y + r))
        ):
            c.arc(u, v, r, (j - 1) * pi / 2, j * pi / 2)
        c.close_path()

    def gradient(x, y, u, v, *stops):
        g = cairo.LinearGradient(x, y, u, v)
        for j, h in enumerate(stops):
            g.add_color_stop_rgb(j / (len(stops) - 1), *rgb(h))
        c.set_source(g)

    def text(s, x, y, size, h, width, bold=False, center=False):
        ink(h)
        if preview:
            c.select_font_face("DejaVu Sans", 0, int(bold))
            c.set_font_size(size)
            c.move_to(x - (c.text_extents(s).x_advance / 2 if center else 0), y + size * 0.36)
            c.show_text(s)
        else:
            from gi.repository import Pango, PangoCairo

            # Only three text slots per panel. Keep layouts across fades and slider redraws.
            slot = (size, bold, width, center)
            layout = layouts.get(slot) if layouts is not None else None
            if layout is None:
                layout = PangoCairo.create_layout(c)
                f = Pango.FontDescription("Sans Bold" if bold else "Sans")
                f.set_absolute_size(size * Pango.SCALE)
                layout.set_font_description(f)
                layout.set_width(width * Pango.SCALE)
                layout.set_ellipsize(Pango.EllipsizeMode.END)
                layout.set_single_paragraph_mode(True)
                if center:
                    layout.set_alignment(Pango.Alignment.CENTER)
                if layouts is not None:
                    layouts[slot] = layout
            else:
                PangoCairo.update_layout(c, layout)
            if layout.get_text() != s:
                layout.set_text(s, -1)
            c.move_to(x - width / 2 if center else x, y - layout.get_pixel_size()[1] / 2)
            PangoCairo.show_layout(c, layout)

    c.save()
    c.set_operator(cairo.OPERATOR_SOURCE)
    ink("000000", 0)
    c.paint()
    c.set_operator(cairo.OPERATOR_OVER)
    base = style["background"]
    c.translate(pad, pad)
    width, height = (SMALL_W, SMALL_H) if compact else (W, H)
    rect(
        1 - pad,
        1 - pad,
        width + 2 * pad - 2,
        height + 2 * pad - 2,
        min(radius, height / 2 + pad - 1),
    )
    if not compact and cover and style["album_fade"] and style["fade_width"]:
        # Interpolate back to the exact base color before the right-hand controls.
        f = style["album_fade"]
        color = "".join(
            f"{round((1 - f) * v * 255 + f * t):02x}" for v, t in zip(rgb(base), cover[1])
        )
        gradient(-pad, 0, -pad + (W + 2 * pad) * style["fade_width"], 0, color, base)
    else:
        ink(base)
    c.fill_preserve()
    ink(style["border"], style["border_opacity"])
    c.set_line_width(1)
    c.stroke()

    def speaker(x, y, muted, size):
        c.save()
        c.translate(x, y)
        c.scale(size, size)
        ink(style["controls"])
        c.move_to(-9, -3)
        for dx, dy in ((-5, -3), (0, -7), (0, 7), (-5, 3), (-9, 3)):
            c.line_to(dx, dy)
        c.close_path()
        c.fill()
        c.set_line_width(1.6)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        if muted:
            c.move_to(4, -3)
            c.line_to(10, 3)
            c.move_to(4, 3)
            c.line_to(10, -3)
        else:
            for r in (5, 9):
                c.new_sub_path()
                c.arc(0, 0, r, -0.75, 0.75)
        c.stroke()
        c.restore()

    def paint_volume(start, stop, y, width):
        n, muted = (
            slider if slider is not None else (volume(p) if permitted(p, "dial") else None, False)
        )
        rect(start, y - 2, stop - start, 4, 2)
        ink("565656" if n is None else style["volume_track"])
        c.fill()
        if compact:
            speaker(20, y, muted, 0.8)
        if n is None:
            return
        end = start + (stop - start) * min(n, 100) / 100
        if n:
            ink(style["volume_bar"], 0.45 if muted else 1)
            c.rectangle(start, y - 2, end - start, 4)
            c.fill()
        disk(end, y, 5 if hover == "slider" else 4, style["volume_thumb"])
        if muted and not compact:
            speaker(width - 27, y, True, 0.72)
        else:
            text(f"{n}%", width - 23, y, 10, style["controls"], 36, True, True)

    if compact:
        paint_volume(SMALL_START, SMALL_END, SMALL_H / 2, SMALL_W)
        c.restore()
        return
    title, artist, playing = details(p)
    c.save()
    rect(10, 10, 70, 70, 10)
    c.clip()
    if cover:
        c.translate(10, 10)
        c.scale(70 / 144, 70 / 144)
        c.set_source_surface(cover[0])
        c.paint()
    else:
        gradient(10, 10, 80, 80, "414141", "282828", "1c1c1c")
        c.paint()
        disk(45, 45, 30, "111111")
        for r in (17, 20, 23, 26):
            ink("dddddd", 0.16)
            c.set_line_width(0.7)
            c.arc(45, 45, r, 0, pi * 2)
            c.stroke()
        disk(45, 45, 11, style["volume_bar"])
        disk(45, 45, 3, "111111")
    c.restore()
    text(title, 94, 21, 15, style["title"], W - 110, True)
    text(artist, 94, 39, 12, style["artist"], W - 110)
    for key, x in KEYS.items():
        enabled = permitted(p, key)
        if key == "PlayPause":
            disk(x, 65, 14, style["play_button"], 1 if enabled else 0.35)
            if hover == key and enabled:
                disk(x, 65, 16, style["play_button"], 0.22)
            ink(style["play_icon"])
            if playing:
                for a in (-5, 1.5):
                    rect(x + a, 59.5, 3.5, 11, 1)
                    c.fill()
            else:
                c.move_to(x - 3, 59)
                c.line_to(x + 6, 65)
                c.line_to(x - 3, 71)
                c.fill()
        else:
            if hover == key and enabled:
                disk(x, 65, 13, style["controls"], 0.12)
            ink(style["controls"], 1 if enabled else 0.3)
            d = 1 if key == "Next" else -1
            c.move_to(x - d * 5, 60)
            c.line_to(x + d * 3, 65)
            c.line_to(x - d * 5, 70)
            c.fill()
            rect(x + 4 * d - 1, 60, 2, 10, 0.8)
            c.fill()
    paint_volume(SX, EX, 65, W)
    c.restore()


class Panel:
    def __init__(self, app):
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("Pango", "1.0")
        gi.require_version("PangoCairo", "1.0")
        gi.require_version("GtkLayerShell", "0.1")
        gi.require_foreign("cairo")
        from gi.repository import Gdk, Gtk
        from gi.repository import GtkLayerShell as Layer

        if not Layer.is_supported():
            raise RuntimeError("Lyra needs Wayland with layer-shell support.")
        global W, EX
        self.layouts = {}
        self.mode = None
        self.scale = app.opts.scale
        self.pad = app.opts.padding - 10
        W = 340 + app.opts.extra
        EX = W - 45
        self.animation = 0
        self.alpha = 0.0
        self.inside = False
        self.pic = self.raw = None
        self.app = app
        self.hover = None
        self.timer = 0
        self.drag = None
        self.shown = False
        self.write = 0
        self.desired = None
        w = self.win = Gtk.Window()
        w.set_visual(w.get_screen().get_rgba_visual())
        w.set_app_paintable(True)
        w.set_decorated(False)
        w.set_resizable(False)
        w.set_accept_focus(False)
        Layer.init_for_window(w)
        Layer.set_namespace(w, "lyra-music")
        Layer.set_layer(w, Layer.Layer.OVERLAY if app.opts.fullscreen else Layer.Layer.TOP)
        Layer.set_keyboard_mode(w, Layer.KeyboardMode.NONE)
        display = w.get_display()
        if 0 <= app.opts.monitor < display.get_n_monitors():
            Layer.set_monitor(w, display.get_monitor(app.opts.monitor))
        vertical, horizontal = app.opts.position.split("-")
        for edge, amount in ((vertical, app.opts.margin_y), (horizontal, app.opts.margin_x)):
            if edge in ("middle", "center"):
                continue
            side = getattr(Layer.Edge, edge.upper())
            Layer.set_anchor(w, side, True)
            Layer.set_margin(w, side, amount)
        Layer.set_exclusive_zone(w, -1 if app.opts.fullscreen else 0)
        E = Gdk.EventMask
        w.add_events(
            E.BUTTON_PRESS_MASK
            | E.BUTTON_RELEASE_MASK
            | E.POINTER_MOTION_MASK
            | E.ENTER_NOTIFY_MASK
            | E.LEAVE_NOTIFY_MASK
            | E.SCROLL_MASK
            | E.SMOOTH_SCROLL_MASK
        )
        w.connect("draw", self.paint)
        for event in (
            "button-press",
            "button-release",
            "motion-notify",
            "enter-notify",
            "leave-notify",
            "scroll",
        ):
            w.connect(event + "-event", self.event, event)
        self.Gdk = Gdk

    def fade(self, target):
        cancel(self.animation)
        self.animation = 0
        start = GLib.get_monotonic_time()
        initial = self.alpha
        duration = (self.app.opts.fade_in if target else self.app.opts.fade) * 1000

        def tick():
            t = (
                min(1, (GLib.get_monotonic_time() - start) / duration)
                if duration and initial != target
                else 1
            )
            self.alpha = initial + (target - initial) * t
            self.win.set_opacity(self.alpha)
            if t < 1:
                return True
            self.animation = 0
            if target == 0:
                self.hide()
            return False

        if tick():
            self.animation = GLib.timeout_add(16, tick)

    def expire(self):
        self.timer = 0
        self.fade(0)
        return False

    def reset(self):
        cancel(self.timer)
        self.timer = 0
        if not (self.inside and self.app.opts.hover):
            self.timer = GLib.timeout_add(
                round(self.app.opts.seconds * 1000) - self.app.opts.fade, self.expire
            )

    def hide(self):
        cancel(self.timer)
        cancel(self.write)
        cancel(self.animation)
        self.timer = self.write = self.animation = 0
        self.drag = self.hover = self.desired = None
        self.shown = self.inside = False
        self.alpha = 0.0
        self.win.hide()
        self.raw = self.pic = None
        self.app.idle_after_hide()
        return False

    def show(self):
        mode = (self.app.compact, self.app.target, self.app.active)
        if self.mode != mode:
            cancel(self.write)
            self.write = 0
            self.drag = self.desired = self.hover = None
            self.mode = mode
            width, height = (SMALL_W, SMALL_H) if self.app.compact else (W, H)
            size = (
                round((width + 2 * self.pad) * self.scale),
                round((height + 2 * self.pad) * self.scale),
            )
            self.win.set_size_request(*size)
            self.win.resize(*size)
        if not self.shown:
            self.win.set_opacity(0 if self.app.opts.fade_in else 1)
        self.shown = True
        self.win.show_all()
        self.fade(1)
        self.reset()
        self.refresh()

    def refresh(self):
        if self.raw is not self.app.cover:
            self.raw = self.app.cover
            self.pic = (surface(self.raw[0]), self.raw[1]) if self.raw else None
        self.win.queue_draw()

    def paint(self, w, c):
        p = self.app.players.get(self.app.active)
        if p or self.app.compact:
            n, muted = self.app.slider()
            if self.desired is not None:
                n = self.desired
            c.save()
            c.scale(self.scale, self.scale)
            draw(
                c,
                p,
                self.hover,
                cover=self.pic,
                pad=self.pad,
                radius=self.app.opts.radius,
                style=self.app.opts.style,
                layouts=self.layouts,
                compact=self.app.compact,
                slider=(n, muted),
            )
            c.restore()
        return True

    def flush(self):
        self.write = 0
        if self.desired is not None and self.mode == (
            self.app.compact,
            self.app.target,
            self.app.active,
        ):
            self.app.write_slider(self.desired)
        self.desired = None
        return False

    def adjust(self, n):
        self.desired = max(0, min(100, round(n)))
        if not self.write:
            self.write = GLib.timeout_add(40, self.flush)
        self.refresh()

    def event(self, w, e, kind):
        p = self.app.players.get(self.app.active)
        if not self.shown or (not p and not self.app.compact):
            return False
        if kind == "enter-notify":
            self.inside = True
            if self.app.opts.hover:
                self.fade(1)
                self.reset()
            return False
        if kind == "leave-notify":
            self.inside = False
            if self.app.opts.hover:
                self.reset()
        x, y = e.x / self.scale - self.pad, e.y / self.scale - self.pad
        start, stop = (SMALL_START, SMALL_END) if self.app.compact else (SX, EX)
        if self.app.compact:
            key = "slider" if start - 8 <= x <= SMALL_W and 3 <= y <= SMALL_H - 3 else None
        else:
            key = hit(x, y)
        if kind == "leave-notify":
            key = None
        elif key == "slider":
            n = self.desired if self.desired is not None else self.app.slider()[0]
            if n is None:
                key = None
        if self.hover != key:
            self.hover = key
            self.refresh()
            if w.get_window():
                w.get_window().set_cursor(
                    self.Gdk.Cursor.new_from_name(w.get_display(), "pointer") if key else None
                )
        if kind == "button-press":
            if e.button == 3:
                return self.hide()
            if e.button != 1:
                return False
            if key == "slider":
                self.drag = True
                self.adjust((x - start) * 100 / (stop - start))
            elif key:
                self.app.control(key)
        elif kind == "motion-notify" and self.drag:
            self.adjust((x - start) * 100 / (stop - start))
        elif kind == "button-release":
            self.drag = None
        elif kind == "scroll" and key == "slider":
            d = e.direction
            S = self.Gdk.ScrollDirection
            if d == S.SMOOTH:
                dy = e.get_scroll_deltas()[2]
            elif d in (S.UP, S.DOWN):
                dy = 1 if d == S.DOWN else -1
            else:
                return False
            if dy:
                self.adjust(n - (2 if dy > 0 else -2))
        if kind in ("scroll", "button-release", "button-press") or self.drag:
            self.reset()
        return True
