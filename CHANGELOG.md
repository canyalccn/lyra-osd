# Changelog

## 1.1.3

- Reduce the full card’s mute icon by another 20% and move it two logical pixels left.
- Handle missing metadata during focus checks and track restarts.
- Discard stale volume replies when a player withdraws volume support.
- Ignore horizontal wheel events on the slider and cancel obsolete focus and notification timers.
- Avoid redundant work on position updates, pointer movement and tracks without artwork.

## 1.1.2

- Shrink the full card’s mute icon by 10% and move it two logical pixels toward the slider.
- Restore instant appearance by default (`fade_in_ms = 0`).
- Add examples to the configuration file and explain volume shortcuts in the README.

## 1.1.1

- Show a muted speaker in place of the percentage on the full card and shrink the compact speaker by 20%.
- Enable KDE volume popups and Ctrl player shortcuts by default.
- Set the fade-in to 300 ms in the shipped configuration.

## 1.1.0

- Added optional popups for KDE volume shortcuts and separate player volume and mute shortcuts.
- Added an optional system slider and compact no-media card. Player volume remains the default.
- Disabled unsupported volume sliders and added muted speaker indicators.
- Added tests for shortcut registration, conflicts, volume routing, suppression and compact rendering.

## 1.0.0

First public release of Lyra for KDE Plasma 6 on Wayland.

- Control playback and player volume from a compact overlay with album artwork.
- Customize the position, size, colors, timing and fullscreen behavior.
- Choose music-only or all-media mode and exclude individual players.
- Follow the most recently started or resumed player and suppress popups based on window focus.
- Load the interface on demand and release it after inactivity.
- Validate settings before restarting and restore the previous installation if startup fails.

See the [configuration guide](docs/configuration.md) for defaults and examples.
