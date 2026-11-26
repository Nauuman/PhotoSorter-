#!/bin/bash
# One-time setup. Installs Pillow into .venv/ from the wheels in vendor/ with NO
# internet access (pip --no-index). Nothing is downloaded; nothing is uploaded.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null; then
  echo "Python 3 is missing. On a Mac run: xcode-select --install   (or install from python.org)"; exit 1
fi
if ! command -v ffmpeg >/dev/null; then
  echo "Note: ffmpeg is not installed, so videos get grey previews."
  echo "      On a Mac with Homebrew: brew install ffmpeg"
fi
python3 -m venv .venv || exit 1
# --no-index: install ONLY from the local vendor/ folder, never from the internet.
if .venv/bin/pip install -q --no-index --find-links vendor -r requirements.txt; then
  echo "Setup done (offline, from vendor/). Next: ./start.sh   (or ./start.sh --demo to see the demo)"
else
  echo ""
  echo "Could not install the vendored Pillow for this computer."
  echo "vendor/ ships wheels for Windows x64, macOS (Intel + Apple Silicon) and Linux (x86_64, arm64)"
  echo "on Python 3.11, 3.12 and 3.13. Check 'python3 --version'. A different platform or Python"
  echo "version is the only case that needs the internet: .venv/bin/pip install -r requirements.txt"
  exit 1
fi
