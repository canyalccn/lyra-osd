# SPDX-License-Identifier: GPL-3.0-only
"""Run with dbus-run-session -- python3 filter_test.py."""

from fixtures import bus, notes, props, request

from focus import ids, matches
from lyra import NOTE, PATH, PLAYER, PREFIX, PROP, GLib, Lyra, V, details, settings
from media import eligible


def rules(**kw):
    return settings({"filter": kw}, []).policy


music = rules()
all_media = rules(music_only=False)
empty = rules(trusted_players=[])
tags = {"xesam:artist": ["Artist"], "xesam:album": "Album"}
video = {**tags, "xesam:mimeType": " ViDeO/mp4; codec=h264", "xesam:url": "file:///song.mp3"}
for source in [
    "firefox.instance_17",
    "chromium.instance205",
    "vlc",
    "mpv",
    "unknown",
    "playerctld",
]:
    for meta in [
        tags,
        {"xesam:mimeType": "Audio/MPEG; charset=UTF-8"},
        {"xesam:url": "https://example.org/music%2EFLAC?x=1"},
        {"xesam:mimetype": "audio/webm", "xesam:url": "track.webm"},
    ]:
        assert eligible(source, meta, music)
    assert not eligible(source, video, music)
    assert eligible(source, video, all_media) and eligible(source, {}, all_media)
    assert not eligible(source, {"xesam:artist": ["  "], "xesam:album": "abc"}, music)
    assert not eligible(source, {"xesam:url": "stream?file=song.mp3"}, music)
    assert not eligible(source, {"xesam:title": "Title", "xesam:artist": ["Name"]}, music)
assert eligible("spotify", {}, music) and not eligible("spotify", {}, empty)
assert not eligible("spotify", video, music)
assert eligible("vlc", dict(tags, **{"xesam:url": "film.mp4"}), music)
assert eligible("foo.instance4", {}, rules(trusted_players=["Foo"]))
for mode in (True, False):
    opts = rules(
        music_only=mode, blacklist=["org.mpris.MediaPlayer2.Firefox"], trusted_players=["firefox"]
    )
    assert not eligible("firefox.instance322", tags, opts)
    assert eligible("firefox-other", tags, opts)
assert details({"Metadata": {"xesam:album": "Album"}})[:2] == ("Unknown Title", "Unknown Artist")
assert details({"Metadata": {"xesam:artist": [" ", "Real"]}})[:2] == ("Unknown Title", "Real")
assert matches((0, ids("org.mozilla.firefox.desktop")), {"name": "firefox.instance_12"})
assert matches((0, ids("example")), {"name": "example.instance_AB12"})
print("Music rules, explicit MIME override, placeholders, all-media and blacklist checks passed")

# Bring up a fake browser on the isolated session bus, using the same fixtures as integration_test.py.

props["Metadata"] = V("a{sv}", {"xesam:url": V("s", "https://example.org/a.flac")})
request(NOTE)
request(PREFIX + "firefox.instance_21")
app = Lyra(settings({"native_notifications": True, "filter": {"blacklist": ["ignoreme"]}}, []))


def wait():
    loop = GLib.MainLoop()
    GLib.timeout_add(260, loop.quit)
    loop.run()


def publish(**meta):
    data = V("a{sv}", {"xesam:" + k: V("s", v) for k, v in meta.items()})
    bus.emit_signal(
        None, PATH, PROP, "PropertiesChanged", V("(sa{sv}as)", (PLAYER, {"Metadata": data}, []))
    )
    wait()


wait()
assert notes[-1][3:5] == ("Unknown Title", "Unknown Artist")
publish(url="https://example.org/b.flac")
assert len(notes) == 2
publish(mimeType="video/mp4", url="https://example.org/b.flac")
assert app.active is None and not app.note and not app.job
app.opts.policy = all_media
publish(title="News", mimeType="video/mp4")
assert notes[-1][3:5] == ("News", "Unknown Artist")
app.opts.policy = music


class MockPanel:
    shown = False

    def show(self):
        self.shown = True

    def hide(self):
        self.shown = False

    def refresh(self):
        pass


app.panel = MockPanel()
app.opts.overlay = True
app.focus.active = (0, ids("org.mozilla.firefox.desktop"))
publish(mimeType="audio/mpeg", title="In foreground")
assert not app.blocked() and app.panel.shown
app.opts.policy = all_media
publish(mimeType="video/mp4", title="In foreground")
assert app.blocked() and not app.panel.shown and app.active
publish(title="Unknown stream")
assert app.blocked() and not app.panel.shown
app.opts.show_focused = True
assert app.focus.required()
publish(title="Film", mimeType="video/webm")
assert app.blocked() and not app.panel.shown
app.focus.active = (0, ids("konsole"))
publish(title="Film 2", mimeType="video/webm")
assert not app.blocked() and app.panel.shown
app.focus.active = (0, ids("org.mozilla.firefox.desktop"))
app.focus.check()
assert app.blocked() and not app.panel.shown
app.opts.show_focused = False
publish(title="Song", mimeType="audio/mpeg")
assert app.panel.shown and not app.blocked()
app.opts.exceptions = ()
app.focus.check()
assert app.blocked() and not app.note and not app.panel.shown
app.opts.policy = rules(music_only=False, blacklist=["ignoreme"])
app.add(PREFIX + "ignoreme.instance5", ":9.99")
assert ":9.99" not in app.players
print("Simulated browser transitions, unknown tracks, focus and notification tests passed")
