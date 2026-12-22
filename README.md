# Lyra

A compact music overlay for **KDE Plasma 6 on Wayland**. Pause a song, resume it or change tracks to bring up the cover, playback controls and a volume slider. The card stays visible for three seconds by default. Hover to keep it open or right-click to dismiss it.

![Lyra showing Afterglow by Sunset Radio, with playback controls and a blue volume slider](docs/preview.png)

Lyra listens for MPRIS events on the session bus. It loads the interface on demand and releases it after an hour of inactivity. No browser extension is required.

## Install or upgrade

Lyra requires Python 3.11 or newer, a systemd user session and a player that publishes MPRIS metadata. On Arch Linux, install the dependencies with:

```bash
sudo pacman -S --needed python python-gobject python-cairo python-pillow gtk3 gtk-layer-shell
```

Extract the source archive or clone the repository. From its root, run the installer **as your desktop user** in a Plasma Wayland terminal.

```bash
bash install.sh
```

The installer places the application in `~/.local/share/lyra-osd`, enables the user service and starts it. Run the same command to upgrade. Existing settings are preserved. The installer backs up legacy settings before migration.

Start a song, switch to another application and pause or resume playback to try it.

## Customize

Edit `~/.config/lyra-osd/config.toml` or the equivalent under `$XDG_CONFIG_HOME`. Change existing keys in place. The [default configuration](src/config.toml) and [settings guide](docs/configuration.md) cover positioning, colors, timing, filters and keyboard shortcuts.

| To change | Setting |
| --- | --- |
| Move the card | `position = "bottom-right"` |
| Respect Do Not Disturb and use the normal top layer | `allow_fullscreen = false` |
| Disable remote cover requests | `remote_covers = false` |
| Include video and other media | `music_only = false` under `[filter]` |
| Exclude an application | `blacklist = ["firefox"]` under `[filter]` |

Validate your changes before restarting.

```bash
/usr/bin/python3 ~/.local/share/lyra-osd/lyra.py --check-config && systemctl --user restart lyra-osd.service
```

## Playback behavior

- **When it appears.** Lyra briefly shows the current track when you start, pause or resume playback, skip a song or return to the beginning of a track.
- **Media selection.** Lyra focuses on music by default. You can include other media or exclude specific apps.
- **Player focus.** Lyra usually hides the overlay while you’re using the player. You can make exceptions for music in browsers and other apps.
- **Multiple players.** Lyra follows the player you most recently started or resumed. If you pause it, the controls stay with it until the overlay closes, then switch to another player that’s still playing.
- **Playback controls.** Skip tracks, pause or resume playback, and adjust the player’s volume directly from the overlay.
- **Fullscreen.** The overlay can appear over fullscreen apps and games. You can turn this off in settings.

## Artwork and privacy

Lyra loads local covers and can fetch player-supplied artwork URLs over HTTPS. The host receives your IP address and the requested URL. Lyra never searches by song title. See [security and reporting](SECURITY.md).

## Troubleshooting and removal

If a popup is missing, try another track with the player in the background. Check the filter settings, then inspect the service.

```bash
systemctl --user status lyra-osd.service
journalctl --user -u lyra-osd.service -b -n 50 --no-pager
```

To remove Lyra from the same source directory and keep your settings, run `bash install.sh remove`.

[Contributing and tests](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [GPL-3.0-only](LICENSE)
