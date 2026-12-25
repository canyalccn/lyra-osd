# SPDX-License-Identifier: GPL-3.0-only
"""Private bus test with a stub panel and an accelerated idle interval."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from gi.repository import GLib

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for name in (
        "lyra.py",
        "players.py",
        "shortcuts.py",
        "sound.py",
        "config.py",
        "media.py",
        "artwork.py",
        "config.toml",
        "covers.py",
        "focus.py",
        "focus.js",
    ):
        shutil.copy(name, root)
    cfg = root / "lyra-osd"
    cfg.mkdir(parents=True)
    (cfg / "config.toml").write_text("idle_unload_minutes=0.01\n")
    (root / "panel.py").write_text("""
from gi.repository import GLib
from pathlib import Path
import os
class Panel:
    shown=False
    def __init__(self,app):
        self.app=app
        self.arena=bytearray(12*1024*1024)
    def show(self):
        self.shown=True
        with open('seen','a') as f:f.write('shown\\n')
        GLib.timeout_add(200,self.hide)
    def hide(self):
        self.shown=False
        self.app.idle_after_hide()
    def refresh(self):pass
""")
    proc = subprocess.Popen(
        [sys.executable, "-B", "lyra.py"], env=dict(os.environ, XDG_CONFIG_HOME=tmp), cwd=tmp
    )
    try:

        def pump(t):
            loop = GLib.MainLoop()
            GLib.timeout_add(t, loop.quit)
            loop.run()

        def mem():
            return next(
                line.strip()
                for line in Path(f"/proc/{proc.pid}/smaps_rollup").read_text().splitlines()
                if line.startswith("Pss:")
            )

        pump(400)
        print("Idle", mem())
        assert "libgtk" not in Path(f"/proc/{proc.pid}/maps").read_text()
        from fixtures import bus, register

        from lyra import PATH, PLAYER, PROP, V

        register()
        pump(480)
        print("With simulated panel", mem())
        assert (root / "seen").read_text() == "shown\n"
        pump(950)
        assert proc.poll() is None and (root / "seen").read_text() == "shown\n"
        print("After re-exec", mem())
        bus.emit_signal(
            None,
            PATH,
            PROP,
            "PropertiesChanged",
            V("(sa{sv}as)", (PLAYER, {"PlaybackStatus": V("s", "Paused")}, [])),
        )
        pump(350)
        assert (root / "seen").read_text() == "shown\nshown\n"
        print("Idle recycle, silent reconnect, and on-demand reload passed")
    finally:
        proc.terminate()
        proc.wait()
