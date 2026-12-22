#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
cd -- "$(dirname -- "$0")"
if (( EUID == 0 )); then
    echo "Run as your desktop user without sudo." >&2
    exit 1
fi
exec /usr/bin/python3 -IB packaging/install.py "$@"
