# SPDX-License-Identifier: GPL-3.0-only
"""Build a reproducible source ZIP from the public repository files."""

import hashlib
import re
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
version = (root / "src/VERSION").read_text().strip()
if not re.fullmatch(r"\d+\.\d+\.\d+", version):
    raise ValueError("Invalid src/VERSION")
prefix = f"lyra-osd-{version}"
out = root / "dist"
out.mkdir(exist_ok=True)
archive = out / (prefix + ".zip")
patterns = [
    "README.md",
    "CHANGELOG.md",
    "LICENSE",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "install.sh",
    ".gitignore",
    ".gitattributes",
    "pyproject.toml",
    ".github/workflows/*.yml",
    "docs/*.md",
    "docs/preview.png",
    "src/*.py",
    "src/lyra.png",
    "src/VERSION",
    "src/config.toml",
    "src/focus.js",
    "packaging/install.py",
    "packaging/lyra-osd.service",
    "scripts/test.sh",
    "scripts/release.py",
    "tests/*.py",
]
files = []
for pattern in patterns:
    found = list(root.glob(pattern))
    if not found:
        raise FileNotFoundError(pattern)
    files.extend(found)
with zipfile.ZipFile(archive, "w") as z:
    for file in sorted(files):
        if file.is_symlink() or not file.is_file():
            raise ValueError(file)
        name = file.relative_to(root).as_posix()
        entry = zipfile.ZipInfo(prefix + "/" + name)
        entry.create_system = 3
        entry.external_attr = (
            0o100755 if name.endswith(".sh") or name == "src/lyra.py" else 0o100644
        ) << 16
        z.writestr(entry, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
with zipfile.ZipFile(archive) as z:
    if z.testzip():
        raise ValueError("Damaged archive")
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n")
print(archive.name, digest)
