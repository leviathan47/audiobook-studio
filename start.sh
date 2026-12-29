#!/bin/sh
# Sets up Sonora on first use, then starts it. For macOS and Linux.
set -e
cd "$(dirname "$0")"

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Sonora needs Python 3.10 or newer."; exit 1; }
[ -x venv/bin/python ] || python3 -m venv venv
if ! cmp -s requirements.txt venv/installed.txt; then
  venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
  cp requirements.txt venv/installed.txt
fi

cd frontend
if ! cmp -s package-lock.json node_modules/installed.txt; then
  npm ci --no-fund --no-audit
  cp package-lock.json node_modules/installed.txt
fi
npm run build --silent
cd ..

command -v ffmpeg >/dev/null || echo "Note: Sonora needs FFmpeg. On a Mac: brew install ffmpeg"
exec venv/bin/python -m sonora "$@"
