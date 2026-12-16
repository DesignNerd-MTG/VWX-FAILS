#!/bin/bash
# Run from Finder or Terminal; no sudo, no downloads, no package installs.
set -u
cd -- "$(dirname -- "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
python_bin="$(command -v python3 || true)"
if [ "$python_bin" = "/usr/bin/python3" ] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
    python_bin=""
fi
if [ -z "$python_bin" ] || ! "$python_bin" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
    printf '%s\n' 'Python 3.10+ is required. Install the current universal2 Python from https://www.python.org/downloads/macos/ and reopen this file.'
    exit 1
fi
exec "$python_bin" -I setup.py "$@"
