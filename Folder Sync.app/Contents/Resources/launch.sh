#!/bin/zsh
# The project folder is the one that contains Folder Sync.app
PROJECT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$PROJECT" || exit 1
if ! .venv/bin/python -c "from PySide6 import QtWidgets" 2>/dev/null; then
    # Not set up yet: run the first-time installer in Terminal.
    open -a Terminal "$PROJECT/Folder Sync.command"
    exit 0
fi
exec .venv/bin/python gui.py
