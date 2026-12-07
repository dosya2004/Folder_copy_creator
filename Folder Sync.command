#!/bin/zsh
# First-time setup + launcher. Double-click in Finder.
# Creates .venv and installs Qt (PySide6) once, then opens the Folder Sync window.

cd "$(dirname "$0")" || exit 1

if ! .venv/bin/python -c "from PySide6 import QtWidgets" 2>/dev/null; then
    echo "First run: installing Qt (PySide6), please wait…"
    [ -x .venv/bin/python ] || python3 -m venv .venv || { echo "Cannot create .venv"; read -k1; exit 1; }
    .venv/bin/pip install -r requirements.txt || { echo "Install failed. Press any key."; read -k1; exit 1; }
    echo "Done. From now on you can open 'Folder Sync.app' directly."
fi

nohup .venv/bin/python gui.py >/dev/null 2>&1 &!
exit 0
