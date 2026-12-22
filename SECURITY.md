# Security

Use GitHub private vulnerability reporting if the repository has it enabled. Otherwise ask the maintainer for a private contact in an issue. Keep sensitive details out of public reports. Include the Lyra version, distribution, Plasma version, impact and a minimal reproduction using synthetic metadata.

## Trust boundaries

- Lyra runs as the desktop user. It listens to MPRIS on the user's session bus. Other applications on that bus can publish metadata and invoke playback shortcuts.
- The KWin script reports foreground identifiers and process IDs locally. Lyra checks the sender of window events against the current KWin owner.
- Artwork URLs come from player metadata. Remote artwork is enabled by default. Requests can disclose your IP address and the URL, including any query string, to the artwork host. Set `remote_covers = false` for local artwork only.
- Image decoding runs in a short-lived worker with resource limits. It has the user's permissions and is not a security sandbox. Keep Python and Pillow up to date.
- Remove signed URLs, track names, usernames and local paths from logs before sharing them.
