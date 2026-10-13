#!/usr/bin/env bash
# CutForge -- start the local server on 127.0.0.1:7434
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  ./.venv/bin/pip install -q --upgrade pip
  ./.venv/bin/pip install -q -r requirements.txt
fi

export CUTFORGE_PORT="${CUTFORGE_PORT:-7434}"
exec ./.venv/bin/python server/app.py
