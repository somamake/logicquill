#!/bin/sh
# Prepares LogicQuill: checks Python, puts draw.io into drawio/, says whether Icarus Verilog is missing.
# Installs nothing outside this folder (except the link of --command) and never uses sudo. Options: ./install.sh --help
here=$(cd "$(dirname "$0")" && pwd) || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3.9 or later is needed. Install it with:" >&2
  if [ "$(uname)" = Darwin ]; then echo "  brew install python   (or from https://www.python.org/downloads/)" >&2
  elif command -v apt >/dev/null 2>&1; then echo "  sudo apt install python3" >&2
  elif command -v dnf >/dev/null 2>&1; then echo "  sudo dnf install python3" >&2
  else echo "  see https://www.python.org/downloads/" >&2; fi
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
  echo "Python 3.9 or later is needed; this is $(python3 --version 2>&1)." >&2
  exit 1
fi
exec python3 "$here/install.py" "$@"
