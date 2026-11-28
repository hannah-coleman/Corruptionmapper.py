#!/bin/sh
cd "$(dirname "$0")" || exit 1
echo "================================================================"
echo "  Signal Ledger v0.1.0-beta (Local-First Public Records Tool)"
echo "================================================================"
if ! command -v python3 >/dev/null 2>&1; then
  echo ""
  echo "Python 3 is required to run Signal Ledger."
  echo "Download Python 3 for Mac at: https://www.python.org/downloads/"
  echo "After installing, double-click Start_Mac.command again."
  read -r -p "Press Enter to close..." _
  exit 1
fi
if ! python3 -c "import pypdf" >/dev/null 2>&1; then
  echo "Installing PDF reader dependency (pypdf) for first-time setup..."
  python3 -m pip install --user --quiet "pypdf>=4" || python3 -m pip install --quiet "pypdf>=4"
fi
echo "Starting local server on http://127.0.0.1:8000/start.html ..."
echo "Everything stays on your computer. Press Ctrl-C here to stop."
python3 run_local.py --open
