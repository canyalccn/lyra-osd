#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
root=$PWD
export PYTHONPATH="$root/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE LYRA_PRIORITY LYRA_IDLE_RESTART NOTIFY_SOCKET
bash -n install.sh
cd src
for test in "$root"/tests/*_test.py; do
    echo "Running $(basename "$test")"
    timeout 60 dbus-run-session -- /usr/bin/python3 "$test"
done
