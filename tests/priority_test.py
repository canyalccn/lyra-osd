# SPDX-License-Identifier: GPL-3.0-only
"""Run in a private D-Bus session with simulated player replies."""

from lyra import PREFIX, Lyra, V, cancel, settings

app = Lyra(settings({}, []))
seen = []


class Panel:
    shown = False

    def show(self):
        self.shown = True
        seen.append(app.active)

    def hide(self):
        self.shown = False
        app.idle_after_hide()

    def refresh(self):
        pass


app.panel = Panel()


def register(name, status="Playing", startup=True, mime="audio/mpeg"):
    def reply(dest, path, iface, method, args=None, fn=None):
        if method == "GetAll":
            fn(
                (
                    {
                        "PlaybackStatus": status,
                        "Metadata": {"xesam:mimeType": mime, "xesam:title": name},
                    },
                )
            )

    app.call = reply
    app.add(PREFIX + name, name, startup=startup)


def event(name, status, title):
    p = app.players[name]
    p.update(PlaybackStatus=status, Metadata={"xesam:title": title, "xesam:url": title + ".mp3"})
    app.update(name)


def close(name):
    app.owner(None, None, None, None, None, V("(sss)", (PREFIX + name, name, "")))


register("vlc", mime="video/mp4")
register("elisa", "Paused")
register("spotify")
register("firefox")
assert seen == ["spotify"] and app.active == "spotify"
close("spotify")
assert app.active == "firefox" and not app.panel.shown
register("spotify", startup=False)
assert app.active == "spotify" and seen == ["spotify", "spotify"]
print("First eligible startup response, close and later launch passed")
event("firefox", "Playing", "Background change")
assert app.active == "spotify" and len(seen) == 2
event("spotify", "Paused", "spotify")
assert seen[-1] == "spotify" and app.active == "spotify"
event("firefox", "Playing", "Another change")
assert app.active == "spotify"
app.panel.hide()
assert app.active == "firefox"
event("spotify", "Playing", "spotify")
event("spotify", "Paused", "spotify")
event("spotify", "Playing", "spotify")
app.panel.hide()
assert app.active == "spotify"
register("elisa2", startup=False)
event("firefox", "Playing", "Later metadata")
close("elisa2")
assert app.active == "spotify"
event("firefox", "Paused", "Later metadata")
event("firefox", "Playing", "Later metadata")
assert app.active == "firefox"
event("firefox", "Paused", "Later metadata")
app.panel.hide()
event("spotify", "Paused", "spotify")
app.panel.hide()
assert app.active == "spotify"
event("firefox", "Playing", "Resume")
event("spotify", "Playing", "Resume")
app.focus.active = (0, {"spotify"})
event("spotify", "Paused", "Resume")
assert not app.panel.shown and app.active == "firefox"
app.focus.active = None
app.opts.overlay = False
event("spotify", "Playing", "Again")
event("spotify", "Paused", "Again")
cancel(app.timer)
app.timer = 0
app.note = 99
app.note_player = "spotify"
app.action(None, None, None, None, "NotificationClosed", V("(uu)", (99, 1)))
assert app.active == "firefox"
print("Track changes, pause dismissal, resume, fallback order, focus and native closure passed")
