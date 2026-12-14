#!/bin/sh
# Starts the Python version of the Roku display web UI on Linux / macOS / a NAS.
#   ./start-roku-ui.sh                 http://localhost:8090/, and from other devices on your network (it always adds --lan)
#   ./start-roku-ui.sh --port 9000     any other option of roku_ui.py can follow
# The first time it installs the packages the app needs (Pillow, tzdata, mutagen) with pip. If the system Python refuses
# (Raspberry Pi OS does), it makes a virtual environment in the project folder (.venv) and installs them there; later runs use it.
# AAC radio streams also need ffmpeg:  sudo apt install ffmpeg
cd "$(dirname "$0")" || exit 1
ROOT="$(cd ../.. && pwd)"
PYX=python3
[ -x "$ROOT/.venv/bin/python" ] && PYX="$ROOT/.venv/bin/python"
if ! "$PYX" -c "import PIL, tzdata, mutagen" >/dev/null 2>&1; then
  echo "Installing the packages the app needs. This is only done the first time..."
  if ! "$PYX" -m pip install -r requirements.txt; then
    echo "Making a virtual environment in $ROOT/.venv ..."
    if python3 -m venv "$ROOT/.venv" && "$ROOT/.venv/bin/python" -m pip install -r requirements.txt; then
      PYX="$ROOT/.venv/bin/python"
    else
      echo "Could not install the packages. Check that Python 3.9+ (with pip and venv) is installed and that this computer is online,"
      echo "then run:  python3 -m pip install -r $ROOT/bin/py/requirements.txt"
      exit 1
    fi
  fi
fi
exec "$PYX" roku_ui.py --no-browser --lan "$@"
