#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if ! command -v python3.12 >/dev/null 2>&1; then
  printf '%s\n' "Python 3.12 is required." >&2
  exit 1
fi
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
printf '%s\n' "Install complete. Start with: sh scripts/start.sh"
