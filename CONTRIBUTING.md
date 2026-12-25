# Contributing to Lyra

Use a short branch and include a regression test for behavioral changes. Describe how you tested the change and which player and Plasma versions you used. Do not include personal media URLs or paths. Contributions are licensed under GPL-3.0-only.

## Local checks

Install the runtime dependencies in the README, D-Bus tools, DejaVu fonts and Ruff 0.17.8 for development. From the repository root, run:

```bash
ruff check src packaging scripts tests
ruff format --check src packaging scripts tests
systemd-analyze verify packaging/lyra-osd.service
bash scripts/test.sh
```

The runner uses a separate D-Bus session per test. The network transport and systemd installer calls are simulated. Run tests through the runner to keep them off your real session bus. A successful test run does not verify compositor stacking or physical media keys.

## Source map

- `src/lyra.py` coordinates the service, controls and native notifications.
- `src/media.py`, `src/players.py` and `src/config.py` handle classification, MPRIS state and settings.
- `src/focus.py` and `src/focus.js` implement the KWin focus bridge.
- `src/shortcuts.py` connects to KGlobalAccel. `src/sound.py` routes volume controls and handles optional WirePlumber commands.
- `src/panel.py` renders the card. GTK loads lazily.
- `src/artwork.py` schedules workers. Only `src/covers.py` should decode externally supplied images.
- `packaging/` contains the user service and installer.

## Release checklist

1. Update `src/VERSION` and `CHANGELOG.md`. Run the checks above.
2. In a Plasma 6 Wayland session, test fresh installation, an upgrade with customized settings, logout/login and removal.
3. Check fullscreen, multiple monitors, hover, direct keys and Do Not Disturb. Check normal and modified volume keys, silent mixer changes and conflicts with existing shortcuts. Verify two players, a focused browser with music and video, local and remote covers, and idle reload.
4. Build the archive with `/usr/bin/python3 scripts/release.py`. Check it with `(cd dist && sha256sum -c *.sha256)`.
5. Test the extracted archive before tagging the corresponding commit. Attach the ZIP and SHA-256 file to the GitHub release.

The workflow runs checks with read-only repository permissions. It does not create tags or publish releases.
