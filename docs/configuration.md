# Lyra settings

Edit `~/.config/lyra-osd/config.toml`. If you use `XDG_CONFIG_HOME`, look in `$XDG_CONFIG_HOME/lyra-osd/` instead.

Change existing keys in place. Keep general settings above the first section heading, such as `[style]`. After saving, check the file and restart Lyra:

```bash
/usr/bin/python3 ~/.local/share/lyra-osd/lyra.py --check-config && systemctl --user restart lyra-osd
```

## Position and size

| Setting | Default | What it changes |
| --- | --- | --- |
| `position` | `"top-left"` | Combine `top`, `middle` or `bottom` with `left`, `center` or `right`, as in `"bottom-center"`. |
| `margin_x`, `margin_y` | `48`, `44` | Distance from the screen edges in logical pixels. Centered axes ignore margins. |
| `monitor` | `-1` | Let KWin choose, or select a display starting at `0`. |
| `scale` | `1.04` | Resize the entire overlay, from `0.7` to `2.5`. |
| `extra_width` | `0` | Add up to 400 pixels for titles and the slider. |
| `padding`, `radius` | `16`, `19` | Adjust inner spacing and corner roundness. |

## When the overlay appears

| Setting | Default | What it changes |
| --- | --- | --- |
| `seconds` | `3.0` | How long the overlay stays visible, including fade-out. |
| `pause_on_hover` | `true` | Hold the overlay open while the pointer is over it. |
| `fade_in_ms`, `fade_out_ms` | `0`, `150` | Fade durations in milliseconds. Set both to `0` to disable fades. |
| `show_on_track_change` | `true` | Show on skips and automatic track changes. |
| `show_on_track_reset` | `true` | Show when the current track jumps back to the beginning. |
| `show_when_player_focused` | `false` | Set to `true` to show music even when the player has focus. |
| `allow_fullscreen` | `true` | Show over fullscreen apps and bypass Do Not Disturb. Set to `false` to respect it. |
| `native_notifications` | `false` | Use Plasma notifications. Plasma controls their appearance and timing. |
| `idle_unload_minutes` | `60` | Unload the interface after inactivity. Set to `0` to keep it loaded. |

## Media filters

Under `[filter]`, Lyra defaults to music only. It recognizes trusted players, audio files, audio MIME types, or tracks with both artist and album tags. An explicit video MIME type overrides these clues.

- Set `music_only = false` to include videos, podcasts and other media.
- Set `blacklist = ["firefox", "vlc"]` to ignore those apps in either mode. The default is `[]`.
- Edit `trusted_players` to change which apps count as music players. Use `[]` to rely on metadata alone.

Run `playerctl -l` to find player names if you have playerctl installed. Use app names, not website addresses. For example, `firefox` matches all Firefox instances.

## Browser focus

Under `[foreground]`, `suppression_exceptions` lists apps that can show music while focused. Common browsers are included by default. Lyra checks the application, so the same rule applies across tabs.

To hide music popups in all focused players, keep `show_when_player_focused = false` and set `suppression_exceptions = []`. Non-music popups stay hidden when Lyra detects that the player has focus.

## Colors and artwork

Under `[style]`, use quoted hex colors. For a black background, blue slider and no album tint, edit these entries:

```toml
background = "#000000"
volume_bar = "#338CFF"
album_fade = 0.0
```

Raise `album_fade` for a stronger tint and `fade_width` to extend it across the card. Both range from `0` to `1`. Set `border_opacity = 0.0` to hide the outline.

Artwork settings belong **above** `[style]`. Lyra uses cover URLs supplied by the player and never searches by song title. Set `remote_covers = false` for local artwork only. Leave `allow_http_fallback = false` to require HTTPS for remote covers.
