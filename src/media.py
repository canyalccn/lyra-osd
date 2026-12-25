# SPDX-License-Identifier: GPL-3.0-only
"""Bounded MPRIS metadata and pure music classification helpers."""

import math
import re
from urllib.parse import unquote, urlsplit

PREFIX = "org.mpris.MediaPlayer2."
PLAYER = PREFIX + "Player"
PATH = "/org/mpris/MediaPlayer2"
PROP = "org.freedesktop.DBus.Properties"
DB = "org.freedesktop.DBus"
NOTE = "org.freedesktop.Notifications"
NP = "/org/freedesktop/Notifications"
TRACK = re.compile(
    r"\.(mp3|opus|flac|m4a|ogg|oga|wav|aiff?|aac|alac|wma|ape|wv|dsf|mka|weba|aifc|mp2|caf|dff|aax|m4b|ac3|dts)$",
    re.IGNORECASE,
)


def clean_props(raw):
    """Only retain bounded fields used by the UI."""
    if not isinstance(raw, dict):
        return {}
    props = {}
    for k in ("CanControl", "CanPlay", "CanPause", "CanGoNext", "CanGoPrevious"):
        if type(raw.get(k)) is bool:
            props[k] = raw[k]
    n = raw.get("Volume")
    if type(n) in (float, int) and math.isfinite(n) and 0 <= n <= 100:
        props["Volume"] = n
    if raw.get("PlaybackStatus") in ("Playing", "Paused", "Stopped"):
        props["PlaybackStatus"] = raw["PlaybackStatus"]
    if "Metadata" in raw:
        src = raw["Metadata"]
        m = props["Metadata"] = {}
        if isinstance(src, dict):
            for k in (
                "xesam:title",
                "xesam:album",
                "xesam:mimeType",
                "xesam:mimetype",
                "mpris:trackid",
                "xesam:url",
                "mpris:artUrl",
            ):
                value = src.get(k)
                if not isinstance(value, str):
                    continue
                limit = 8192 if k in ("xesam:url", "mpris:artUrl") else 512
                if k == "mpris:artUrl" and value.startswith("data:image/"):
                    limit = 6 * 1024 * 1024
                if len(value) <= limit:
                    m[k] = value
            artists = src.get("xesam:artist", [])
            if isinstance(artists, str):
                artists = [artists]
            if isinstance(artists, list):
                m["xesam:artist"] = [a[:256] for a in artists[:12] if isinstance(a, str)]
    return props


def player_id(value):
    return value.strip().casefold().removeprefix(PREFIX.casefold())


def listed(name, entries):
    key = player_id(name)
    return any(key == item or key.startswith(item + ".") for item in entries)


def artist_text(meta):
    value = meta.get("xesam:artist", [])
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return ""
    return ", ".join(v.strip() for v in value if isinstance(v, str) and v.strip())


def eligible(name, meta, policy):
    only, blocked, trusted = policy
    if listed(name, blocked):
        return False
    return not only or is_music(name, meta, trusted)


def is_music(name, meta, trusted):
    types = [
        meta[k].partition(";")[0].strip().casefold()
        for k in ("xesam:mimeType", "xesam:mimetype")
        if isinstance(meta.get(k), str)
    ]
    if any(t.startswith("video/") for t in types):
        return False
    if listed(name, trusted) or any(t.startswith("audio/") for t in types):
        return True
    try:
        path = unquote(urlsplit(str(meta.get("xesam:url", ""))).path)
    except ValueError:
        path = ""
    if TRACK.search(path):
        return True
    album = meta.get("xesam:album")
    return bool(isinstance(album, str) and album.strip() and artist_text(meta))


def details(p):
    m = p.get("Metadata") or {}

    def clean(t):
        return " ".join(t.split())[:256]

    return (
        clean(m.get("xesam:title", "")) or "Unknown Title",
        clean(artist_text(m)) or "Unknown Artist",
        p.get("PlaybackStatus") == "Playing",
    )


def volume(p):
    n = p.get("Volume")
    return (
        max(0, min(100, round(n * 100)))
        if isinstance(n, (float, int)) and math.isfinite(n)
        else None
    )


def permitted(p, key):
    if not p.get("CanControl", True):
        return False
    if key == "PlayPause":
        return p.get("CanPause" if p.get("PlaybackStatus") == "Playing" else "CanPlay", True)
    if key in ("Previous", "Next"):
        return p.get("CanGo" + key, True)
    return True
