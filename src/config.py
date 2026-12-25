# SPDX-License-Identifier: GPL-3.0-only
"""Lyra music controls for Plasma."""

import argparse
import math
import os
import re
import tomllib
from functools import cache

from media import player_id


@cache
def template():
    with open(os.path.join(os.path.dirname(__file__), "config.toml"), "rb") as f:
        return tomllib.load(f)


def filter_settings(cfg):
    defaults = template()["filter"]
    fields = cfg.get("filter", {})
    if not isinstance(fields, dict):
        raise TypeError("Expected a [filter] table")

    def names(key):
        values = fields.get(key, defaults[key])
        if not isinstance(values, list) or not all(
            isinstance(v, str) and player_id(v) for v in values
        ):
            raise ValueError("filter." + key + " must be an array of nonempty player IDs")
        return tuple(dict.fromkeys(player_id(v) for v in values))

    only = fields.get("music_only", True)
    if type(only) is not bool:
        raise ValueError("filter.music_only must be true or false")
    return only, names("blacklist"), names("trusted_players")


STYLE_DEFAULTS = {
    "background": "101010",
    "album_fade": 0.28,
    "fade_width": 0.68,
    "title": "FAFAFA",
    "artist": "B8B8B8",
    "controls": "F5F5F5",
    "play_button": "F5F5F5",
    "play_icon": "101010",
    "volume_bar": "338CFF",
    "volume_track": "383838",
    "volume_thumb": "FFFFFF",
    "border": "FFFFFF",
    "border_opacity": 0.14,
}


def parse_style(raw):
    result = STYLE_DEFAULTS.copy()
    if not isinstance(raw, dict):
        return result
    for key, default in STYLE_DEFAULTS.items():
        value = raw.get(key, default)
        if isinstance(default, str):
            if isinstance(value, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
                result[key] = value.lstrip("#")
        elif isinstance(value, (int, float)) and math.isfinite(value):
            result[key] = min(1.0, max(0.0, float(value)))
    return result


def settings(cfg, argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--debug", action="store_true")
    a.add_argument("--check-config", action="store_true", help="validate settings and exit")
    opts = a.parse_args(argv)
    for key, default in template().items():
        if isinstance(default, bool) and type(cfg.get(key, default)) is not bool:
            raise ValueError(f"{key} must be true or false")
    if not isinstance(cfg.get("style", {}), dict):
        raise ValueError("Expected a [style] table")
    for key, value in cfg.get("style", {}).items():
        default = STYLE_DEFAULTS.get(key)
        if isinstance(default, str) and (
            not isinstance(value, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", value)
        ):
            raise ValueError(f"style.{key} must be a six-digit hex color")
        if isinstance(default, float) and (type(value) not in (int, float) or not 0 <= value <= 1):
            raise ValueError(f"style.{key} must be between 0 and 1")
    opts.policy = filter_settings(cfg)
    foreground = cfg.get("foreground", {})
    if not isinstance(foreground, dict):
        raise TypeError("Expected a [foreground] table")
    if "suppression_exceptions" not in foreground:
        foreground = template()["foreground"]
    items = foreground["suppression_exceptions"]
    if not isinstance(items, list) or not all(isinstance(v, str) and player_id(v) for v in items):
        raise ValueError(
            "foreground.suppression_exceptions must be an array of nonempty player IDs"
        )
    opts.exceptions = tuple(player_id(v) for v in items)

    def number(name, default, low, high, kind=int):
        value = cfg.get(name, default)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number")
        return max(low, min(high, kind(value)))

    opts.overlay = not cfg.get("native_notifications", False)
    opts.fullscreen = opts.overlay and cfg.get("allow_fullscreen", True)
    opts.remote = cfg.get("remote_covers", True)
    opts.show_focused = cfg.get("show_when_player_focused", False)
    opts.reset_popup = cfg.get("show_on_track_reset", True)
    opts.resumed = False
    opts.allow_http = cfg.get("allow_http_fallback", False) is True
    opts.track_popup = cfg.get("show_on_track_change", True)
    opts.idle_minutes = number("idle_unload_minutes", 60, 0, 1440, float)
    opts.position = cfg.get("position", "top-left")
    if not isinstance(opts.position, str) or not re.fullmatch(
        "(top|middle|bottom)-(left|center|right)", opts.position
    ):
        raise ValueError("Invalid position in config.toml")
    opts.monitor = number("monitor", -1, -1, 99)
    opts.scale = number("scale", 1.04, 0.7, 2.5, float)
    opts.margin_x = number("margin_x", 48, 0, 4096)
    opts.margin_y = number("margin_y", 44, 0, 4096)
    opts.extra = number("extra_width", 0, 0, 400)
    opts.padding = number("padding", 16, 6, 48)
    opts.style = parse_style(cfg.get("style", {}))
    opts.radius = number("radius", 19, 0, 40)
    opts.seconds = number("seconds", 3, 0.5, 30, float)
    opts.fade = number("fade_out_ms", 150, 0, min(500, int(opts.seconds * 500)))
    opts.fade_in = number("fade_in_ms", 0, 0, 500)
    opts.hover = cfg.get("pause_on_hover", True)
    volume_settings(opts, cfg)
    return opts


def volume_settings(opts, cfg):
    group = cfg.get("volume_behaviour", {})
    if not isinstance(group, dict):
        raise ValueError("Expected a [volume_behaviour] table")
    for key, default in template()["volume_behaviour"].items():
        value = group.get(key, default)
        if type(value) is not type(default):
            raise ValueError(f"volume_behaviour.{key} must be {type(default).__name__}")
        setattr(opts, key, value)
    if opts.slider_target not in ("app", "system"):
        raise ValueError('slider_target must be "app" or "system"')
    if opts.app_volume_modifier not in ("Ctrl", "Shift", "Alt", "Meta"):
        raise ValueError("app_volume_modifier must be Ctrl, Shift, Alt or Meta")
    if not 1 <= opts.app_volume_step <= 100:
        raise ValueError("app_volume_step must be 1 to 100")
