# SPDX-License-Identifier: GPL-3.0-only
"""User installation. Prepare everything before stopping a running instance."""

import argparse
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
UNIT = "lyra-osd.service"
FILES = (
    "VERSION",
    "lyra.py",
    "config.py",
    "players.py",
    "shortcuts.py",
    "sound.py",
    "media.py",
    "artwork.py",
    "focus.py",
    "focus.js",
    "panel.py",
    "covers.py",
    "config.toml",
    "lyra.png",
)
sys.path.insert(0, str(SRC))


def ctl(*args, check=True):
    return subprocess.run(["systemctl", "--user", *args], check=check).returncode == 0


def preflight():
    if not os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("Install from a Plasma Wayland session.")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    gi.require_version("PangoCairo", "1.0")
    gi.require_foreign("cairo")
    from gi.repository import Gtk, GtkLayerShell, PangoCairo  # noqa: F401

    import covers  # noqa: F401
    import lyra  # noqa: F401
    import panel  # noqa: F401

    if not GtkLayerShell.is_supported():
        raise RuntimeError("Wayland layer shell is unavailable.")


def atomic(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(content)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def install(target, unit, config):
    from config import settings

    preflight()
    changes = {target / name: (SRC / name).read_bytes() for name in FILES}
    changes[unit] = (ROOT / "packaging" / UNIT).read_bytes()
    defaults = changes[target / "config.toml"]
    settings(tomllib.loads(defaults.decode()), [])
    if not config.exists():
        if config.is_symlink():
            raise RuntimeError(f"Dangling settings symlink at {config}")
        changes[config] = defaults
    else:
        raw = config.read_bytes()
        cfg = tomllib.loads(raw.decode())
        if "mode" in cfg and not config.is_symlink():
            with tempfile.NamedTemporaryFile(
                dir=config.parent, prefix="config.toml.v2.", delete=False
            ) as backup:
                backup.write(raw)
                print("Legacy settings backed up at", backup.name)
            changes[config] = defaults
        else:
            # Missing fields already inherit the release defaults. Preserve comments too.
            settings(cfg, [])
    legacy = target / "mixer.py"
    if legacy.exists():
        changes[legacy] = None
    previous = {}
    for path in changes:
        if path.is_symlink():
            raise RuntimeError(f"Refusing to replace managed symlink {path}")
        previous[path] = (path.read_bytes(), path.stat().st_mode & 0o777) if path.exists() else None
    active = ctl("is-active", "--quiet", UNIT, check=False)
    enabled = ctl("is-enabled", "--quiet", UNIT, check=False)
    updated = []
    try:
        if active:
            ctl("stop", UNIT)
        for path, data in changes.items():
            if data is None:
                path.unlink()
            else:
                atomic(path, data)
            updated.append(path)
        ctl("daemon-reload")
        if not enabled:
            ctl("enable", UNIT)
        ctl("restart", UNIT)
        ctl("is-active", "--quiet", UNIT)
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        print("Installation interrupted. Restoring previous files.", file=sys.stderr)
        if updated:
            ctl("stop", UNIT, check=False)
            if not enabled:
                ctl("disable", UNIT, check=False)
        for path in reversed(updated):
            if previous[path] is None:
                path.unlink(missing_ok=True)
            else:
                atomic(path, *previous[path])
        ctl("daemon-reload")
        if active:
            ctl("start", UNIT)
        raise
    print("Lyra", (SRC / "VERSION").read_text().strip(), "is running. Settings at", config)


def remove(target, unit):
    if unit.exists():
        ctl("disable", "--now", UNIT)
    unit.unlink(missing_ok=True)
    for name in (*FILES, "mixer.py"):
        (target / name).unlink(missing_ok=True)
    if target.is_dir() and not any(target.iterdir()):
        target.rmdir()
    ctl("daemon-reload")
    print("Lyra removed. Your personal settings were kept.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "remove"), default="install", nargs="?")
    args = parser.parse_args()
    home = Path.home()
    base = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    target = home / ".local/share/lyra-osd"
    unit = base / "systemd/user" / UNIT
    if target.is_symlink():
        raise RuntimeError(f"Unexpected symlink at {target}")
    if args.action == "remove":
        remove(target, unit)
    else:
        install(target, unit, base / "lyra-osd/config.toml")


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        ImportError,
        subprocess.CalledProcessError,
    ) as error:
        sys.exit(f"Lyra installation error — {error}")
