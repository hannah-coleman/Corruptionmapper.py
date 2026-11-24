#!/bin/sh
cd "$(dirname "$0")" || exit 1
echo "Starting Signal Ledger (Local Public-Records Investigation Workbench)..."
python3 run_local.py --open
