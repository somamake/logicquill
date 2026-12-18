#!/bin/sh
# Starts LogicQuill and opens it in the browser. Stop it with Ctrl+C.
# Options go to server.py, e.g. ./start.sh --port 9000 --projects ~/work/rtl (--no-open: no browser).
here=$(cd "$(dirname "$0")" && pwd) || exit 1
if ! command -v python3 >/dev/null 2>&1 || { [ ! -f "$here/drawio/index.html" ] && [ -z "$RTL_DRAWIO_DIR" ]; }; then
  echo "LogicQuill is not prepared yet: run ./install.sh first." >&2
  exit 1
fi
exec python3 "$here/server.py" --open "$@"
