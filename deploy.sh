#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
command -v python3 >/dev/null || { echo 'Python 3 is required.' >&2; exit 1; }
python3 fetch_release.py
exec sudo python3 install_here.py
