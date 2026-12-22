# SPDX-License-Identifier: GPL-3.0-only
"""Exercise deployment without touching the host service or home directory."""

import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from lyra import ready

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("installer", root / "packaging/install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

with (
    tempfile.TemporaryDirectory() as tmp,
    patch.object(installer, "preflight"),
    patch.object(installer, "ctl") as ctl,
):
    target = Path(tmp) / "app"
    config = Path(tmp) / "user/config.toml"
    unit = Path(tmp) / installer.UNIT
    ctl.return_value = False
    installer.install(target, unit, config)
    assert config.read_bytes() == (root / "src/config.toml").read_bytes()
    assert unit.read_text().count("Type=notify") == 1
    assert all((target / name).is_file() for name in installer.FILES)
    env = dict(os.environ, XDG_CONFIG_HOME=str(Path(tmp) / "conf"))
    settings = Path(env["XDG_CONFIG_HOME"]) / "lyra-osd/config.toml"
    settings.parent.mkdir(parents=True)

    def cli(arg):
        return subprocess.run(
            [sys.executable, "-B", str(target / "lyra.py"), arg],
            env=env,
            capture_output=True,
            text=True,
        )

    assert (root / "src/VERSION").read_text().strip() in cli("--version").stdout
    for invalid in (
        "seconds = nan",
        'remote_covers = "false"',
        "[filter]\nblacklist = [0]",
        "[invalid",
    ):
        settings.write_text(invalid)
        assert cli("--check-config").returncode == 78
        config.write_text(invalid)
        ctl.reset_mock()
        try:
            installer.install(target, unit, config)
        except (TypeError, ValueError):
            pass
        else:
            raise AssertionError("Invalid settings accepted")
        ctl.assert_not_called()
    settings.write_text("seconds=3.0")
    assert cli("--check-config").returncode == 0
    custom = b"# custom profile\nmargin_x = 75\n"
    config.write_bytes(custom)
    (target / "lyra.py").write_text("previous version")
    unit.write_text("previous service")

    def fail(action, *args, **kwargs):
        if action == "restart":
            raise subprocess.CalledProcessError(1, action)
        return True

    ctl.side_effect = fail
    try:
        installer.install(target, unit, config)
    except subprocess.CalledProcessError:
        pass
    else:
        raise AssertionError("Expected simulated failure")
    assert (target / "lyra.py").read_text() == "previous version"
    assert unit.read_text() == "previous service"
    assert ctl.call_args.args[0] == "start"
    ctl.side_effect = None
    installer.install(target, unit, config)
    installer.install(target, unit, config)
    assert config.read_bytes() == custom
    installer.remove(target, unit)
    assert not target.exists() and not unit.exists() and config.read_bytes() == custom
    with patch.dict(os.environ, {"NOTIFY_SOCKET": "@lyra-test"}), patch("socket.socket") as sock:
        ready()
        sock.return_value.__enter__.return_value.sendto.assert_called_once_with(
            b"READY=1", "\0lyra-test"
        )
        assert "NOTIFY_SOCKET" not in os.environ
print("Validation, upgrade, rollback, readiness and removal passed")
