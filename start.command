#!/usr/bin/env bash
# PDF Studio launcher for macOS and Linux: sets up a private Python environment on first run, then starts the app.
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python)
if [ -z "$PY" ]; then
  echo "Python 3.10+ is required. Install it from https://www.python.org/downloads/" >&2
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo "First run: installing PDF Studio (this takes a minute)..."
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python -m pdfstudio "$@"
