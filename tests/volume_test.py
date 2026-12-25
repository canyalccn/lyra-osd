# SPDX-License-Identifier: GPL-3.0-only
"""No real system volume or player settings are touched."""

import itertools
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from focus import ids
from lyra import PATH, PLAYER, PROP, GLib, Lyra, V, settings


def wait(ms=180):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


def opts(**values):
    return settings({"volume_behaviour": values}, [])


for bad in (
    dict(slider_target="mixer"),
    dict(app_volume_step=0),
    dict(app_volume_step=True),
    dict(app_volume_modifier="bad"),
    dict(show_on_volume_keys="yes"),
):
    try:
        opts(**bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)
app = Lyra(opts())


class Panel:
    shown = False

    def show(self):
        self.shown = True

    def refresh(self):
        pass

    def hide(self):
        self.shown = False
        app.idle_after_hide()


app.panel = Panel()
p = {
    "name": "spotify",
    "Volume": 0.53,
    "PlaybackStatus": "Playing",
    "Metadata": {"xesam:title": "Example"},
}


def key(action="increase_volume", kind="system"):
    app.volume_key(kind, action)


def answer(dest, path, interface, method, args=None, fn=None):
    assert method == "Set" and dest == "test"
    fn(())


app.call = answer

with TemporaryDirectory() as tmp, patch.dict(os.environ, {"PATH": tmp + ":" + os.environ["PATH"]}):
    log = Path(tmp) / "calls"
    wp = Path(tmp) / "wpctl"
    wp.write_text('#!/bin/sh\necho "$*" >> "$(dirname "$0")/calls"\necho "Volume: 0.79 [MUTED]"\n')
    wp.chmod(0o755)

    def calls():
        return log.read_text().splitlines() if log.exists() else []

    for target, enabled, empty in itertools.product(
        ["app", "system"], [False, True], [False, True]
    ):
        app.opts = opts(slider_target=target, show_on_volume_keys=enabled, show_without_media=empty)
        for state in ("Playing", "Paused", "Stopped", "absent", "filtered"):
            app.players.clear()
            app.active = None
            if state == "filtered":
                app.players["test"] = {
                    "name": "firefox",
                    "PlaybackStatus": "Playing",
                    "Metadata": {"xesam:mimeType": "video/mp4"},
                }
            elif state != "absent":
                p["PlaybackStatus"] = state
                app.players["test"] = p
            full = state in ("Playing", "Paused")
            expected = enabled and (full or (empty and target == "system"))
            count = len(calls())
            key()
            assert app.panel.shown == expected, (state, target, enabled, empty)
            if expected:
                assert app.compact != full and app.target == target
                if target == "system":
                    wait(250)
                    assert app.slider() == (79, True)
                else:
                    assert app.slider() == (53, False)
                app.panel.hide()
            assert len(calls()) == count + int(expected and target == "system")
    assert len(calls()) == 7
    app.opts = opts(slider_target="system", show_on_volume_keys=True, app_volume_shortcuts=True)
    app.players.clear()
    key(kind="app")
    assert not app.panel.shown
    app.active = "test"
    app.players["test"] = p
    p["PlaybackStatus"] = "Playing"
    app.focus.active = (0, ids("spotify"))
    key()
    key(kind="app")
    assert p["Volume"] == 0.58 and not app.panel.shown
    app.focus.active = None
    app.inhibited = True
    key()
    app.inhibited = False
    key("mute", "app")
    assert app.slider() == (0, True) and app.target == "app"
    key("mute", "app")
    assert app.slider() == (58, False)
    wait()
    assert len(calls()) == 7
    app.panel.hide()
    for i in range(20):
        key()
    wait(250)
    assert len(calls()) == 8 and app.slider() == (79, True)
    app.write_slider(42)
    wait(250)
    assert calls()[-2:] == [
        "set-volume @DEFAULT_AUDIO_SINK@ 42%",
        "get-volume @DEFAULT_AUDIO_SINK@",
    ]
    key()
    app.panel.hide()
    wait()
    assert len(calls()) == 10
    app.opts = opts(app_volume_shortcuts=True, show_on_volume_keys=False)
    key(kind="app")
    assert app.panel.shown and app.slider() == (63, False)
    app.panel.hide()
    p.pop("Volume")
    key(kind="app")
    assert not app.panel.shown
    app.opts.show_on_volume_keys = True
    key()
    assert app.panel.shown and app.slider() == (None, False)
    app.panel.hide()
    app.changed(
        None,
        "test",
        PATH,
        PROP,
        "PropertiesChanged",
        V("(sa{sv}as)", (PLAYER, {"Volume": V("d", 0.41)}, [])),
    )
    assert not app.panel.shown
    wait()
    assert len(calls()) == 10
print("Volume combinations, suppression, mute, coalescing, unsupported and passive changes passed")
