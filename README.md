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

Edit `~/.config/lyra-osd/config.toml` or the equivalent under `$XDG_CONFIG_HOME`. Edit existing keys in place. Keep general settings above the first section heading. The [default configuration](src/config.toml) and [settings guide](docs/configuration.md) cover positioning, colors, timing, filters and keyboard shortcuts.

| To change | Setting |
| --- | --- |
| Show instantly or fade in over 0.3 seconds | `fade_in_ms = 0` (default) or `fade_in_ms = 300` |
| Hide popups triggered solely by skips or automatic track changes | `show_on_track_change = false` |
| Hide popups when restarting a song | `show_on_track_reset = false` |
| Move the card | `position = "bottom-right"` |
| Respect Do Not Disturb and use the normal top layer | `allow_fullscreen = false` |
| Disable remote cover requests | `remote_covers = false` |
| Include video and other media | `music_only = false` under `[filter]` |
| Exclude an application | `blacklist = ["firefox"]` under `[filter]` |

Validate your changes before restarting.

```bash
/usr/bin/python3 ~/.local/share/lyra-osd/lyra.py --check-config && systemctl --user restart lyra-osd.service
```

## Volume controls

Ordinary **Volume Up, Volume Down and Mute** keys adjust KDE’s system volume. Lyra also opens by default and shows the **player’s** volume. If KDE shows 100% and Lyra shows 53%, those are two independent levels. Moving a mixer slider alone never opens Lyra.

Edit the existing `[volume_behaviour]` section, or append it once if missing. These are the defaults.

```toml
[volume_behaviour]
slider_target = "app"
show_on_volume_keys = true
show_without_media = false
app_volume_shortcuts = true
app_volume_modifier = "Ctrl"
app_volume_step = 5
```

| What you want | What to change from the defaults |
| --- | --- |
| Show the same output volume as KDE | Set `slider_target = "system"`. Requires WirePlumber’s `wpctl`. |
| Show a compact volume card when no eligible track is playing or paused | Set `slider_target = "system"` and `show_without_media = true`. Keep `show_on_volume_keys = true`. |
| See only KDE on ordinary volume keys and keep Ctrl shortcuts | Set `show_on_volume_keys = false`. |
| Adjust the player in smaller steps with Alt + Volume Up/Down | Set `app_volume_modifier = "Alt"` and `app_volume_step = 2`. |
| Leave modified volume keys available to other apps | Set `app_volume_shortcuts = false`. |

**Ctrl + Volume Up/Down** changes the active player by five percentage points per press. **Ctrl + Mute** silences it or restores its previous level. These shortcuts temporarily show player volume even when the slider normally controls the system. Lyra skips shortcuts already in use. Foreground rules still apply.

On the full card, a muted speaker replaces the percentage when the selected target is muted. A grey slider without a number means volume control is unavailable. See the [volume guide](docs/configuration.md#volume-keys) for browser limitations and shortcut conflicts.

## Playback behavior

- **When it appears.** Lyra briefly shows the current track when you start, pause or resume playback, skip a song or return to the beginning of a track.
- **Media selection.** Lyra focuses on music by default. You can include other media or exclude specific apps.
- **Player focus.** Lyra usually hides the overlay while you’re using the player. You can make exceptions for music in browsers and other apps.
- **Multiple players.** Lyra follows the player you most recently started or resumed. If you pause it, the controls stay with it until the overlay closes, then switch to another player that’s still playing.
- **Playback controls.** Skip tracks, pause or resume playback, and adjust the selected volume directly from the overlay.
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
